from __future__ import annotations

import asyncio
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator

from .arxiv_parser import extract_arxiv_id, extract_concept_terms, parse_arxiv_atom
from .b3iq_client import B3IQClient, B3IQError
from .charts import render_benchmark_svg, sanitize_svg
from .config import Settings
from .db import NotebookStore
from .demo_fixtures import find_demo_fixture

BENCHMARK_MARKER = "B3_BENCHMARK_JSON:"

_SYNTHESIS_SYSTEM = """You are a principal ML systems researcher translating an arXiv paper into a clean, self-contained, reproducible Python micro-benchmark.

Return STRICT JSON only (no markdown outside the JSON object) with these exact keys:
{
  "summary_markdown": "Concise 3-section markdown using ### Core contribution, ### Algorithmic mechanism, and ### Benchmark setup (1-2 short sentences each; use clean Unicode math such as ΔW = B · A, r ≪ d, √(d_k), not raw ASCII * or <<).",
  "equations": [
    {"name": "Sentence-case equation title", "formula": "Readable math formula", "description": "One concise sentence"}
  ],
  "param_schema": [
    {"name": "param_key", "label": "Sentence-case label (e.g. Hidden dimension (d))", "type": "int|float|bool", "min": 1, "max": 64, "step": 1, "default": 16, "description": "Short single-line description"}
  ],
  "default_params": {"param_key": 16},
  "algorithm_py": "Self-contained Python module implementing the paper's core algorithm using Python standard library (math, random, statistics, collections). Avoid third-party imports unless strictly guarded with stdlib fallback.",
  "test_algorithm_py": "Python unittest module importing from algorithm and checking mathematical invariants, shapes, edge cases, and quantitative properties.",
  "benchmark_py": "Runnable Python script accepting JSON hyperparameters via --params '{...}' OR PARAMS_JSON env var, running a fast (<2s) empirical sweep calling algorithm.py, printing human rows, and printing one final line starting with B3_BENCHMARK_JSON: followed by valid JSON: {\"chart_title\": \"...\", \"x_label\": \"...\", \"y_label\": \"...\", \"metrics\": {\"metric_a\": 1.23}, \"comparison\": [{\"label\": \"Trainable params\", \"baseline\": 4096, \"method\": 1024, \"unit\": \"params\", \"lower_is_better\": true}], \"series\": [{\"label\": \"Method\", \"points\": [{\"x\": 1, \"y\": 1.23}]}]}."
}

Requirements:
- Keep computation lightweight so unit tests + benchmark finish in under 3 seconds on 1 vCPU.
- Zero network calls, zero file downloads, zero external datasets.
- Ensure every metric in metrics is a finite int or float and scientifically distinct: NEVER duplicate parameter reduction ratio into forward speedup. Measure timing/latency with time.perf_counter() separately from parameter counts and memory footprint.
- Use sentence case for all headings, equation names, and parameter labels.
- Provide 3 to 4 interactive hyperparameters in param_schema that meaningfully affect benchmark output.
"""

_REPAIR_SYSTEM = """You are debugging a Python paper implementation inside an isolated sandbox with no internet access.
Inspect the error traceback and failing code, fix the root cause, and return STRICT JSON only with keys:
{
  "diagnosis": "One-sentence explanation of the bug fixed",
  "algorithm_py": "Full corrected algorithm.py",
  "test_algorithm_py": "Full corrected test_algorithm.py",
  "benchmark_py": "Full corrected benchmark.py"
}
Ensure benchmark.py still reads JSON params from --params or PARAMS_JSON and prints the B3_BENCHMARK_JSON:{...} summary line.
"""


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        raise ValueError("Model returned empty response")

    # Strip ```json ... ``` wrappers if present
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass

    # Balanced-brace scan fallback
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Could not parse JSON object from model output")


def _parse_benchmark_output(stdout: str) -> dict[str, Any]:
    """Extract B3_BENCHMARK_JSON payload from benchmark stdout, with numeric key=val fallback."""
    for line in reversed((stdout or "").splitlines()):
        if BENCHMARK_MARKER in line:
            raw_json = line.split(BENCHMARK_MARKER, 1)[1].strip()
            try:
                parsed = json.loads(raw_json)
                if isinstance(parsed, dict):
                    return parsed
            except ValueError:
                continue

    # Fallback: extract key=number pairs from stdout
    metrics: dict[str, float] = {}
    for match in re.finditer(r"([a-zA-Z][a-zA-Z0-9_]{1,28})\s*[:=]\s*(-?\d+(?:\.\d+)?)", stdout or ""):
        k, v = match.group(1), match.group(2)
        try:
            num = float(v)
            if math.isfinite(num):
                metrics[k] = round(num, 6)
        except ValueError:
            continue
    return {
        "chart_title": "Empirical Benchmark Metrics",
        "x_label": "Run",
        "y_label": "Value",
        "metrics": metrics,
        "series": [],
    }


def _extract_test_summary(stdout: str, stderr: str, exit_code: int) -> str:
    combined = f"{stdout}\n{stderr}".strip()
    lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if ln.startswith("Ran ") or ln.startswith("OK") or ln.startswith("FAILED"):
            return ln[:160]
    if exit_code == 0:
        return "All unit tests passed"
    return (lines[-1] if lines else f"Tests failed with exit code {exit_code}")[:160]


def compute_metric_diff(
    baseline_metrics: dict[str, Any] | None,
    current_metrics: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Compute baseline vs current numeric metric deltas and percent changes."""
    base = baseline_metrics or {}
    curr = current_metrics or {}
    diff: dict[str, dict[str, Any]] = {}
    for key, val in curr.items():
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(float(val)):
            continue
        cur_f = float(val)
        b_raw = base.get(key)
        if isinstance(b_raw, (int, float)) and not isinstance(b_raw, bool) and math.isfinite(float(b_raw)):
            base_f = float(b_raw)
            delta = cur_f - base_f
            pct = None if math.isclose(base_f, 0.0, abs_tol=1e-12) else round((delta / abs(base_f)) * 100.0, 2)
            diff[key] = {
                "baseline": round(base_f, 6),
                "current": round(cur_f, 6),
                "delta": round(delta, 6),
                "pct_change": pct,
            }
        else:
            diff[key] = {
                "baseline": None,
                "current": round(cur_f, 6),
                "delta": None,
                "pct_change": None,
            }
    return diff


def normalize_params(
    raw_params: dict[str, Any] | None,
    default_params: dict[str, Any],
    param_schema: list[dict[str, Any]],
) -> dict[str, Any]:
    merged = dict(default_params or {})
    if isinstance(raw_params, dict):
        merged.update(raw_params)

    schema_by_name = {
        str(item["name"]): item
        for item in (param_schema or [])
        if isinstance(item, dict) and item.get("name")
    }
    cleaned: dict[str, Any] = {}
    for key, val in merged.items():
        spec = schema_by_name.get(key)
        if not spec:
            cleaned[key] = val
            continue
        ptype = str(spec.get("type") or "").lower()
        try:
            if ptype == "bool":
                if isinstance(val, bool):
                    cleaned[key] = val
                elif isinstance(val, str):
                    cleaned[key] = val.strip().lower() in {"1", "true", "yes", "on"}
                else:
                    cleaned[key] = bool(val)
            elif ptype == "int":
                iv = int(round(float(val)))
                if spec.get("min") is not None:
                    iv = max(int(spec["min"]), iv)
                if spec.get("max") is not None:
                    iv = min(int(spec["max"]), iv)
                cleaned[key] = iv
            elif ptype == "float":
                fv = float(val)
                if spec.get("min") is not None:
                    fv = max(float(spec["min"]), fv)
                if spec.get("max") is not None:
                    fv = min(float(spec["max"]), fv)
                cleaned[key] = round(fv, 6)
            else:
                cleaned[key] = val
        except (TypeError, ValueError):
            cleaned[key] = spec.get("default", val)
    return cleaned


@dataclass
class SandboxRunOutcome:
    sandbox_id: str
    tests_passed: bool
    test_summary: str
    test_exit_code: int | None
    bench_exit_code: int | None
    stdout: str
    stderr: str
    benchmark_data: dict[str, Any]
    sandbox_create_ms: float | None
    sandbox_exec_ms: float | None
    sandbox_total_ms: float | None


class PaperLabOrchestrator:
    """Runs paper-to-code pipelines, live SSE fanout, and 50ms sandbox hyperparameter reruns."""

    def __init__(self, settings: Settings, store: NotebookStore, client: B3IQClient) -> None:
        self.settings = settings
        self.store = store
        self.client = client
        self._sem = asyncio.Semaphore(settings.max_concurrent_runs)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any] | None]]] = {}
        self._deleted_ids: set[str] = set()

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
        for queues in list(self._subscribers.values()):
            for q in list(queues):
                q.put_nowait(None)
        self._subscribers.clear()

    def _emit(self, notebook_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        if notebook_id in self._deleted_ids:
            return None
        try:
            ev = self.store.append_event(notebook_id, event_type, payload)
        except sqlite3.IntegrityError:
            return None
        for q in list(self._subscribers.get(notebook_id, ())):
            q.put_nowait(ev)
        return ev

    def _close_stream(self, notebook_id: str) -> None:
        for q in list(self._subscribers.get(notebook_id, ())):
            q.put_nowait(None)

    def start_notebook(
        self,
        *,
        arxiv_id_or_query: str,
        max_repair_attempts: int = 2,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        notebook_id = _new_id("nb")
        max_repairs = max(0, min(5, int(max_repair_attempts)))
        nb = self.store.create_notebook(
            notebook_id=notebook_id,
            query=arxiv_id_or_query.strip(),
            max_repair_attempts=max_repairs,
        )
        self._emit(
            notebook_id,
            "status",
            {"stage": "queued", "message": f"Queued reproduction for '{arxiv_id_or_query.strip()}'"},
        )
        task = asyncio.create_task(
            self._run_notebook_pipeline(
                notebook_id=notebook_id,
                arxiv_id_or_query=arxiv_id_or_query.strip(),
                max_repair_attempts=max_repairs,
                traceparent=traceparent,
            ),
            name=f"notebook-{notebook_id}",
        )
        self._tasks[notebook_id] = task
        task.add_done_callback(lambda _t, nid=notebook_id: self._tasks.pop(nid, None))
        return nb

    async def run_notebook_sync(
        self,
        *,
        arxiv_id_or_query: str,
        max_repair_attempts: int = 2,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        notebook_id = _new_id("nb")
        max_repairs = max(0, min(5, int(max_repair_attempts)))
        self.store.create_notebook(
            notebook_id=notebook_id,
            query=arxiv_id_or_query.strip(),
            max_repair_attempts=max_repairs,
        )
        await self._run_notebook_pipeline(
            notebook_id=notebook_id,
            arxiv_id_or_query=arxiv_id_or_query.strip(),
            max_repair_attempts=max_repairs,
            traceparent=traceparent,
        )
        nb = self.store.get_notebook(notebook_id)
        assert nb is not None
        nb["runs"] = self.store.list_runs(notebook_id)
        return nb

    def cancel_notebook(self, notebook_id: str) -> None:
        self._deleted_ids.add(notebook_id)
        task = self._tasks.pop(notebook_id, None)
        if task and not task.done():
            task.cancel()
        self._close_stream(notebook_id)

    async def cancel_notebook_async(self, notebook_id: str) -> None:
        self._deleted_ids.add(notebook_id)
        task = self._tasks.pop(notebook_id, None)
        if task and not task.done():
            task.cancel()
            try:
                await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), timeout=5.0)
            except asyncio.TimeoutError:
                pass
        self._close_stream(notebook_id)

    def clear_deleted_flag(self, notebook_id: str) -> None:
        self._deleted_ids.discard(notebook_id)

    async def subscribe(self, notebook_id: str, after_seq: int = 0) -> AsyncIterator[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._subscribers.setdefault(notebook_id, set()).add(queue)
        try:
            history = self.store.list_events(notebook_id, after_seq=after_seq)
            last_seq = after_seq
            for ev in history:
                last_seq = max(last_seq, ev["seq"])
                yield ev
                if ev["event_type"] in {"complete", "error"}:
                    return

            nb = self.store.get_notebook(notebook_id)
            if nb and nb["status"] in {"completed", "failed"} and notebook_id not in self._tasks:
                return

            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield {"seq": last_seq, "event_type": "ping", "payload": {"ts": time.time()}}
                    nb_now = self.store.get_notebook(notebook_id)
                    if nb_now and nb_now["status"] in {"completed", "failed"} and notebook_id not in self._tasks:
                        return
                    continue

                if ev is None:
                    return
                if ev["seq"] <= last_seq:
                    continue
                last_seq = ev["seq"]
                yield ev
                if ev["event_type"] in {"complete", "error"}:
                    return
        finally:
            subs = self._subscribers.get(notebook_id)
            if subs:
                subs.discard(queue)
                if not subs:
                    self._subscribers.pop(notebook_id, None)

    async def _fetch_paper(
        self,
        query: str,
        *,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        if self.settings.demo_mode:
            return dict(find_demo_fixture(query)["paper"])

        arxiv_id = extract_arxiv_id(query)
        papers: list[dict[str, Any]] = []
        if arxiv_id:
            res = await self.client.arxiv_get_papers([arxiv_id], traceparent=traceparent)
            papers = parse_arxiv_atom(res.get("output"))

        if not papers:
            res = await self.client.arxiv_search(query, max_results=5, traceparent=traceparent)
            papers = parse_arxiv_atom(res.get("output"))

        if not papers:
            raise B3IQError(
                status=404,
                code="paper_not_found",
                detail=f"No arXiv papers matched '{query}'",
                endpoint="/v1/actions/call",
            )
        return papers[0]

    async def _fetch_background(
        self,
        paper: dict[str, Any],
        *,
        traceparent: str | None = None,
    ) -> list[dict[str, Any]]:
        if self.settings.demo_mode:
            return list(find_demo_fixture(paper.get("arxiv_id") or paper.get("title", ""))["background"])

        terms = extract_concept_terms(paper.get("title", ""), paper.get("summary", ""), limit=3)
        concepts: list[dict[str, Any]] = []
        seen_titles: set[str] = set()

        for term in terms:
            try:
                search_res = await self.client.wikipedia_search(term, limit=2, traceparent=traceparent)
                hits = (search_res.get("output") or {}).get("results") or []
                if not hits:
                    continue
                top_title = str(hits[0].get("title") or "").strip()
                if not top_title or top_title.lower() in seen_titles:
                    continue
                seen_titles.add(top_title.lower())
                summary_res = await self.client.wikipedia_get_summary(top_title, traceparent=traceparent)
                out = summary_res.get("output") or {}
                extract = str(out.get("extract") or "").strip()
                if extract:
                    concepts.append(
                        {
                            "title": str(out.get("title") or top_title),
                            "description": str(out.get("description") or ""),
                            "extract": extract[:600],
                            "url": str(out.get("url") or hits[0].get("url") or ""),
                        }
                    )
            except B3IQError:
                continue
            if len(concepts) >= 2:
                break

        return concepts

    async def _synthesize_code(
        self,
        paper: dict[str, Any],
        background: list[dict[str, Any]],
        *,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        if self.settings.demo_mode:
            fx = find_demo_fixture(paper.get("arxiv_id") or paper.get("title", ""))
            return {
                "summary_markdown": fx["summary_markdown"],
                "equations": fx["equations"],
                "param_schema": fx["param_schema"],
                "default_params": fx["default_params"],
                "algorithm_py": fx["algorithm_py"],
                "test_algorithm_py": fx["test_algorithm_py"],
                "benchmark_py": fx["benchmark_py"],
            }

        bg_text = "\n".join(
            f"- {c['title']}: {c['extract']}" for c in background
        ) or "(No extra Wikipedia definitions retrieved.)"

        user_prompt = (
            f"Paper arXiv ID: {paper.get('arxiv_id', '')}\n"
            f"Title: {paper.get('title', '')}\n"
            f"Authors: {', '.join(paper.get('authors', [])[:8])}\n"
            f"Published: {paper.get('published', '')}\n"
            f"Categories: {', '.join(paper.get('categories', []))}\n\n"
            f"Abstract:\n{paper.get('summary', '')}\n\n"
            f"Background Context (Wikipedia):\n{bg_text}\n\n"
            "Produce the JSON implementation bundle now."
        )

        resp = await self.client.chat_completion(
            [
                {"role": "system", "content": _SYNTHESIS_SYSTEM},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.15,
            max_tokens=8192,
            traceparent=traceparent,
        )
        try:
            data = _extract_json_object(resp["content"])
        except ValueError:
            retry = await self.client.chat_completion(
                [
                    {"role": "system", "content": _SYNTHESIS_SYSTEM},
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": resp["content"][:3000]},
                    {
                        "role": "user",
                        "content": "Return ONLY a single valid, compact JSON object matching the schema with properly escaped strings.",
                    },
                ],
                temperature=0.0,
                max_tokens=8192,
                traceparent=traceparent,
            )
            data = _extract_json_object(retry["content"])

        param_schema = data.get("param_schema") if isinstance(data.get("param_schema"), list) else []
        default_params = data.get("default_params") if isinstance(data.get("default_params"), dict) else {}
        if not default_params and param_schema:
            default_params = {
                str(p["name"]): p.get("default")
                for p in param_schema
                if isinstance(p, dict) and p.get("name")
            }

        equations = data.get("equations") if isinstance(data.get("equations"), list) else []
        return {
            "summary_markdown": str(data.get("summary_markdown") or paper.get("summary") or ""),
            "equations": equations,
            "param_schema": param_schema,
            "default_params": default_params,
            "algorithm_py": str(data.get("algorithm_py") or ""),
            "test_algorithm_py": str(data.get("test_algorithm_py") or ""),
            "benchmark_py": str(data.get("benchmark_py") or ""),
        }

    async def _repair_code(
        self,
        *,
        paper: dict[str, Any],
        algorithm_py: str,
        test_algorithm_py: str,
        benchmark_py: str,
        failure_stage: str,
        stdout: str,
        stderr: str,
        traceparent: str | None = None,
    ) -> dict[str, str]:
        user_prompt = (
            f"Paper: {paper.get('title', '')} ({paper.get('arxiv_id', '')})\n"
            f"Failed stage: {failure_stage}\n\n"
            f"=== STDOUT ===\n{stdout[-2500:]}\n\n"
            f"=== STDERR ===\n{stderr[-3000:]}\n\n"
            f"=== algorithm.py ===\n{algorithm_py}\n\n"
            f"=== test_algorithm.py ===\n{test_algorithm_py}\n\n"
            f"=== benchmark.py ===\n{benchmark_py}\n\n"
            "Fix the bug and return a compact JSON object with 'diagnosis' and ONLY the modified file key(s) among 'algorithm_py', 'test_algorithm_py', 'benchmark_py' (omit unchanged files)."
        )
        resp = await self.client.chat_completion(
            [
                {"role": "system", "content": _REPAIR_SYSTEM},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=8192,
            traceparent=traceparent,
        )
        try:
            data = _extract_json_object(resp["content"])
        except ValueError:
            retry = await self.client.chat_completion(
                [
                    {"role": "system", "content": _REPAIR_SYSTEM},
                    {"role": "user", "content": user_prompt},
                    {
                        "role": "user",
                        "content": "Return ONLY a single valid, minimal JSON object containing 'diagnosis' and the single fixed file key.",
                    },
                ],
                temperature=0.0,
                max_tokens=8192,
                traceparent=traceparent,
            )
            data = _extract_json_object(retry["content"])
        return {
            "diagnosis": str(data.get("diagnosis") or "Patched failing implementation"),
            "algorithm_py": str(data.get("algorithm_py") or algorithm_py),
            "test_algorithm_py": str(data.get("test_algorithm_py") or test_algorithm_py),
            "benchmark_py": str(data.get("benchmark_py") or benchmark_py),
        }

    async def _execute_in_sandbox(
        self,
        *,
        notebook_id: str,
        algorithm_py: str,
        test_algorithm_py: str,
        benchmark_py: str,
        params: dict[str, Any],
        run_tests: bool = True,
        run_benchmark: bool = True,
        traceparent: str | None = None,
    ) -> SandboxRunOutcome:
        if self.settings.demo_mode:
            return await self._execute_demo_subprocess(
                algorithm_py=algorithm_py,
                test_algorithm_py=test_algorithm_py,
                benchmark_py=benchmark_py,
                params=params,
                run_tests=run_tests,
                run_benchmark=run_benchmark,
            )

        t_total_start = time.perf_counter()
        sbx = await self.client.create_runner_sandbox(
            vcpu=1,
            memory_mib=1024,
            timeout_s=120,
            metadata={"notebook": notebook_id},
            traceparent=traceparent,
        )
        sandbox_id = str(sbx.get("id") or "")
        timing = sbx.get("timing") if isinstance(sbx.get("timing"), dict) else {}
        create_ms = float(timing.get("start_ms") or timing.get("total_ms") or sbx.get("_wall_ms") or 0.0)

        try:
            await self.client.write_sandbox_file(
                sandbox_id, "/workspace/algorithm.py", algorithm_py, traceparent=traceparent
            )
            if test_algorithm_py:
                await self.client.write_sandbox_file(
                    sandbox_id, "/workspace/test_algorithm.py", test_algorithm_py, traceparent=traceparent
                )
            if benchmark_py:
                await self.client.write_sandbox_file(
                    sandbox_id, "/workspace/benchmark.py", benchmark_py, traceparent=traceparent
                )

            test_passed = not run_tests
            test_summary = "Skipped unit tests (parameter sweep)" if not run_tests else ""
            test_exit_code: int | None = None
            bench_exit_code: int | None = None
            stdout_chunks: list[str] = []
            stderr_chunks: list[str] = []
            exec_ms_total = 0.0
            bench_data: dict[str, Any] = {}

            if run_tests and test_algorithm_py:
                t_res = await self.client.exec_sandbox(
                    sandbox_id,
                    ["python3", "-m", "unittest", "discover", "-s", "/workspace", "-p", "test_*.py", "-v"],
                    cwd="/workspace",
                    timeout_ms=30000,
                    traceparent=traceparent,
                )
                test_exit_code = int(t_res.get("exit_code", 1))
                t_out = str(t_res.get("stdout") or "")
                t_err = str(t_res.get("stderr") or "")
                exec_ms_total += float(t_res.get("duration_ms") or t_res.get("_wall_ms") or 0.0)
                if t_out:
                    stdout_chunks.append(f"=== UNIT TESTS ===\n{t_out.rstrip()}")
                if t_err:
                    stderr_chunks.append(f"=== UNIT TEST STDERR ===\n{t_err.rstrip()}")
                test_passed = test_exit_code == 0 and not bool(t_res.get("timed_out"))
                test_summary = _extract_test_summary(t_out, t_err, test_exit_code)

            if run_benchmark and benchmark_py and (test_passed or not run_tests):
                params_json = json.dumps(params, separators=(",", ":"))
                b_res = await self.client.exec_sandbox(
                    sandbox_id,
                    ["python3", "/workspace/benchmark.py", "--params", params_json],
                    cwd="/workspace",
                    env={"PARAMS_JSON": params_json},
                    timeout_ms=30000,
                    traceparent=traceparent,
                )
                bench_exit_code = int(b_res.get("exit_code", 1))
                b_out = str(b_res.get("stdout") or "")
                b_err = str(b_res.get("stderr") or "")
                exec_ms_total += float(b_res.get("duration_ms") or b_res.get("_wall_ms") or 0.0)
                if b_out:
                    stdout_chunks.append(f"=== BENCHMARK ===\n{b_out.rstrip()}")
                if b_err:
                    stderr_chunks.append(f"=== BENCHMARK STDERR ===\n{b_err.rstrip()}")
                if bench_exit_code == 0 and not bool(b_res.get("timed_out")):
                    bench_data = _parse_benchmark_output(b_out)

            total_ms = (time.perf_counter() - t_total_start) * 1000.0
            return SandboxRunOutcome(
                sandbox_id=sandbox_id,
                tests_passed=test_passed,
                test_summary=test_summary,
                test_exit_code=test_exit_code,
                bench_exit_code=bench_exit_code,
                stdout="\n\n".join(stdout_chunks).strip(),
                stderr="\n\n".join(stderr_chunks).strip(),
                benchmark_data=bench_data,
                sandbox_create_ms=round(create_ms, 2),
                sandbox_exec_ms=round(exec_ms_total, 2),
                sandbox_total_ms=round(total_ms, 2),
            )
        finally:
            if sandbox_id:
                try:
                    await self.client.delete_sandbox(sandbox_id)
                except Exception:
                    pass

    async def _execute_demo_subprocess(
        self,
        *,
        algorithm_py: str,
        test_algorithm_py: str,
        benchmark_py: str,
        params: dict[str, Any],
        run_tests: bool = True,
        run_benchmark: bool = True,
    ) -> SandboxRunOutcome:
        """Offline DEMO_MODE=1 runner executing pure-Python fixture code in a temp dir."""
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="b3-paper-demo-") as tmp:
            root = Path(tmp)
            (root / "algorithm.py").write_text(algorithm_py, encoding="utf-8")
            (root / "test_algorithm.py").write_text(test_algorithm_py, encoding="utf-8")
            (root / "benchmark.py").write_text(benchmark_py, encoding="utf-8")
            create_ms = (time.perf_counter() - t0) * 1000.0

            stdout_chunks: list[str] = []
            stderr_chunks: list[str] = []
            test_passed = not run_tests
            test_summary = "Skipped unit tests (parameter sweep)" if not run_tests else ""
            test_exit_code: int | None = None
            bench_exit_code: int | None = None
            bench_data: dict[str, Any] = {}
            exec_start = time.perf_counter()

            base_env = {"PATH": os.environ.get("PATH", ""), "PYTHONUNBUFFERED": "1", "PYTHONPATH": str(root)}

            if run_tests and test_algorithm_py:
                proc = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    str(root),
                    "-p",
                    "test_*.py",
                    "-v",
                    cwd=str(root),
                    env=base_env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=15.0)
                test_exit_code = int(proc.returncode or 0)
                t_out = out_b.decode("utf-8", errors="replace")
                t_err = err_b.decode("utf-8", errors="replace")
                if t_out:
                    stdout_chunks.append(f"=== UNIT TESTS ===\n{t_out.rstrip()}")
                if t_err:
                    stderr_chunks.append(f"=== UNIT TEST STDERR ===\n{t_err.rstrip()}")
                test_passed = test_exit_code == 0
                test_summary = _extract_test_summary(t_out, t_err, test_exit_code)

            if run_benchmark and benchmark_py and (test_passed or not run_tests):
                params_json = json.dumps(params, separators=(",", ":"))
                b_env = dict(base_env)
                b_env["PARAMS_JSON"] = params_json
                proc = await asyncio.create_subprocess_exec(
                    sys.executable,
                    str(root / "benchmark.py"),
                    "--params",
                    params_json,
                    cwd=str(root),
                    env=b_env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=15.0)
                bench_exit_code = int(proc.returncode or 0)
                b_out = out_b.decode("utf-8", errors="replace")
                b_err = err_b.decode("utf-8", errors="replace")
                if b_out:
                    stdout_chunks.append(f"=== BENCHMARK ===\n{b_out.rstrip()}")
                if b_err:
                    stderr_chunks.append(f"=== BENCHMARK STDERR ===\n{b_err.rstrip()}")
                if bench_exit_code == 0:
                    bench_data = _parse_benchmark_output(b_out)

            exec_ms = (time.perf_counter() - exec_start) * 1000.0
            total_ms = (time.perf_counter() - t0) * 1000.0
            return SandboxRunOutcome(
                sandbox_id=f"demo_{uuid.uuid4().hex[:10]}",
                tests_passed=test_passed,
                test_summary=test_summary,
                test_exit_code=test_exit_code,
                bench_exit_code=bench_exit_code,
                stdout="\n\n".join(stdout_chunks).strip(),
                stderr="\n\n".join(stderr_chunks).strip(),
                benchmark_data=bench_data,
                sandbox_create_ms=round(create_ms, 2),
                sandbox_exec_ms=round(exec_ms, 2),
                sandbox_total_ms=round(total_ms, 2),
            )

    def _build_svg(
        self,
        bench_data: dict[str, Any],
        *,
        fallback_title: str,
        baseline_metrics: dict[str, Any] | None = None,
    ) -> str:
        raw_svg = str(bench_data.get("svg") or "").strip()
        if raw_svg:
            cleaned = sanitize_svg(raw_svg)
            if cleaned:
                return cleaned
        return render_benchmark_svg(
            title=str(bench_data.get("chart_title") or fallback_title),
            x_label=str(bench_data.get("x_label") or "Sweep Parameter"),
            y_label=str(bench_data.get("y_label") or "Metric"),
            series=bench_data.get("series"),
            metrics=bench_data.get("metrics") if isinstance(bench_data.get("metrics"), dict) else {},
            baseline_metrics=baseline_metrics,
        )

    async def _run_notebook_pipeline(
        self,
        *,
        notebook_id: str,
        arxiv_id_or_query: str,
        max_repair_attempts: int,
        traceparent: str | None = None,
    ) -> None:
        async with self._sem:
            resolved_title = False
            try:
                self.store.update_notebook(notebook_id, status="running", last_error=None)
                self._emit(
                    notebook_id,
                    "status",
                    {"stage": "arxiv", "message": f"Fetching arXiv metadata for '{arxiv_id_or_query}'"},
                )

                paper = await self._fetch_paper(arxiv_id_or_query, traceparent=traceparent)
                resolved_title = True
                self.store.update_notebook(
                    notebook_id,
                    arxiv_id=paper.get("arxiv_id", ""),
                    title=paper.get("title", arxiv_id_or_query),
                    authors=paper.get("authors", []),
                    published=paper.get("published", ""),
                    categories=paper.get("categories", []),
                    abs_url=paper.get("abs_url", ""),
                    pdf_url=paper.get("pdf_url", ""),
                    abstract=paper.get("summary", ""),
                )
                self._emit(
                    notebook_id,
                    "paper",
                    {
                        "arxiv_id": paper.get("arxiv_id", ""),
                        "title": paper.get("title", ""),
                        "authors": paper.get("authors", [])[:6],
                        "published": paper.get("published", ""),
                        "categories": paper.get("categories", []),
                    },
                )

                self._emit(
                    notebook_id,
                    "status",
                    {"stage": "wikipedia", "message": "Gathering concept background via io.b3os/wikipedia"},
                )
                background = await self._fetch_background(paper, traceparent=traceparent)
                self.store.update_notebook(notebook_id, background=background)
                self._emit(
                    notebook_id,
                    "background",
                    {"count": len(background), "titles": [c["title"] for c in background]},
                )

                self._emit(
                    notebook_id,
                    "status",
                    {
                        "stage": "synthesis",
                        "message": f"Synthesizing algorithm, unit tests, and benchmark with {self.settings.b3iq_model}",
                    },
                )
                bundle = await self._synthesize_code(paper, background, traceparent=traceparent)
                algorithm_py = bundle["algorithm_py"]
                test_algorithm_py = bundle["test_algorithm_py"]
                benchmark_py = bundle["benchmark_py"]
                param_schema = bundle["param_schema"]
                default_params = normalize_params(
                    bundle["default_params"], bundle["default_params"], param_schema
                )

                self.store.update_notebook(
                    notebook_id,
                    summary_markdown=bundle["summary_markdown"],
                    equations=bundle["equations"],
                    param_schema=param_schema,
                    default_params=default_params,
                    algorithm_py=algorithm_py,
                    test_algorithm_py=test_algorithm_py,
                    benchmark_py=benchmark_py,
                )
                self._emit(
                    notebook_id,
                    "synthesis",
                    {
                        "equation_count": len(bundle["equations"]),
                        "param_count": len(param_schema),
                        "lines": {
                            "algorithm_py": len(algorithm_py.splitlines()),
                            "test_algorithm_py": len(test_algorithm_py.splitlines()),
                            "benchmark_py": len(benchmark_py.splitlines()),
                        },
                    },
                )

                baseline_run: dict[str, Any] | None = None
                repairs_used = 0
                last_outcome: SandboxRunOutcome | None = None

                for attempt in range(max_repair_attempts + 1):
                    self._emit(
                        notebook_id,
                        "sandbox",
                        {
                            "attempt": attempt,
                            "message": (
                                "Launching isolated code-interpreter sandbox (egress: deny)"
                                if attempt == 0
                                else f"Re-testing repaired code in fresh sandbox (repair #{attempt})"
                            ),
                        },
                    )
                    outcome = await self._execute_in_sandbox(
                        notebook_id=notebook_id,
                        algorithm_py=algorithm_py,
                        test_algorithm_py=test_algorithm_py,
                        benchmark_py=benchmark_py,
                        params=default_params,
                        run_tests=True,
                        run_benchmark=True,
                        traceparent=traceparent,
                    )
                    last_outcome = outcome

                    self._emit(
                        notebook_id,
                        "tests",
                        {
                            "attempt": attempt,
                            "sandbox_id": outcome.sandbox_id,
                            "tests_passed": outcome.tests_passed,
                            "test_summary": outcome.test_summary,
                            "bench_exit_code": outcome.bench_exit_code,
                            "sandbox_create_ms": outcome.sandbox_create_ms,
                            "sandbox_exec_ms": outcome.sandbox_exec_ms,
                            "sandbox_total_ms": outcome.sandbox_total_ms,
                        },
                    )

                    bench_ok = outcome.tests_passed and (outcome.bench_exit_code == 0 or not benchmark_py)
                    metrics = (
                        outcome.benchmark_data.get("metrics")
                        if isinstance(outcome.benchmark_data.get("metrics"), dict)
                        else {}
                    )
                    series = (
                        outcome.benchmark_data.get("series")
                        if isinstance(outcome.benchmark_data.get("series"), list)
                        else []
                    )
                    svg_chart = (
                        self._build_svg(outcome.benchmark_data, fallback_title=paper.get("title", "Benchmark"))
                        if bench_ok
                        else ""
                    )

                    run_id = _new_id("run")
                    run_kind = "baseline" if bench_ok else "repair"
                    saved_run = self.store.add_run(
                        run_id=run_id,
                        notebook_id=notebook_id,
                        kind=run_kind,
                        attempt=attempt,
                        params=default_params,
                        code_override=False,
                        tests_passed=outcome.tests_passed,
                        test_summary=outcome.test_summary,
                        metrics=metrics,
                        series=series,
                        chart_meta={
                            "chart_title": outcome.benchmark_data.get("chart_title", ""),
                            "x_label": outcome.benchmark_data.get("x_label", ""),
                            "y_label": outcome.benchmark_data.get("y_label", ""),
                            "comparison": outcome.benchmark_data.get("comparison", []),
                            "baseline_label": outcome.benchmark_data.get("baseline_label", ""),
                            "method_label": outcome.benchmark_data.get("method_label", ""),
                        },
                        diff={},
                        svg_chart=svg_chart,
                        stdout=outcome.stdout,
                        stderr=outcome.stderr,
                        exit_code=outcome.bench_exit_code if outcome.tests_passed else outcome.test_exit_code,
                        sandbox_id=outcome.sandbox_id,
                        sandbox_create_ms=outcome.sandbox_create_ms,
                        sandbox_exec_ms=outcome.sandbox_exec_ms,
                        sandbox_total_ms=outcome.sandbox_total_ms,
                    )

                    if bench_ok:
                        baseline_run = saved_run
                        self._emit(
                            notebook_id,
                            "benchmark",
                            {
                                "run_id": run_id,
                                "metrics": metrics,
                                "sandbox_total_ms": outcome.sandbox_total_ms,
                            },
                        )
                        break

                    if attempt < max_repair_attempts and not self.settings.demo_mode:
                        repairs_used += 1
                        failure_stage = "unit tests" if not outcome.tests_passed else "benchmark.py"
                        self._emit(
                            notebook_id,
                            "repair",
                            {
                                "attempt": repairs_used,
                                "stage": failure_stage,
                                "message": f"{failure_stage} failed; asking {self.settings.b3iq_model} to self-repair",
                            },
                        )
                        repaired = await self._repair_code(
                            paper=paper,
                            algorithm_py=algorithm_py,
                            test_algorithm_py=test_algorithm_py,
                            benchmark_py=benchmark_py,
                            failure_stage=failure_stage,
                            stdout=outcome.stdout,
                            stderr=outcome.stderr,
                            traceparent=traceparent,
                        )
                        algorithm_py = repaired["algorithm_py"]
                        test_algorithm_py = repaired["test_algorithm_py"]
                        benchmark_py = repaired["benchmark_py"]
                        self.store.update_notebook(
                            notebook_id,
                            algorithm_py=algorithm_py,
                            test_algorithm_py=test_algorithm_py,
                            benchmark_py=benchmark_py,
                            repair_attempts=repairs_used,
                        )
                        self._emit(
                            notebook_id,
                            "repair",
                            {
                                "attempt": repairs_used,
                                "diagnosis": repaired["diagnosis"],
                                "message": f"Applied patch #{repairs_used}: {repaired['diagnosis']}",
                            },
                        )
                    else:
                        baseline_run = saved_run
                        break

                final_passed = bool(
                    last_outcome
                    and last_outcome.tests_passed
                    and (last_outcome.bench_exit_code == 0 or not benchmark_py)
                )
                self.store.update_notebook(
                    notebook_id,
                    status="completed",
                    tests_passed=final_passed,
                    repair_attempts=repairs_used,
                    baseline_run_id=baseline_run["id"] if baseline_run else None,
                )
                self._emit(
                    notebook_id,
                    "complete",
                    {
                        "notebook_id": notebook_id,
                        "tests_passed": final_passed,
                        "repair_attempts": repairs_used,
                        "baseline_run_id": baseline_run["id"] if baseline_run else None,
                        "metrics": baseline_run["metrics"] if baseline_run else {},
                    },
                )
            except asyncio.CancelledError:
                if notebook_id not in self._deleted_ids and self.store.get_notebook(notebook_id) is not None:
                    cancel_fields: dict[str, Any] = {
                        "status": "failed",
                        "last_error": {"code": "cancelled", "detail": "Notebook run was cancelled", "status": 499},
                    }
                    if not resolved_title:
                        cancel_fields["title"] = f"{arxiv_id_or_query} (failed)"
                    self.store.update_notebook(notebook_id, **cancel_fields)
                    self._emit(notebook_id, "error", {"code": "cancelled", "detail": "Notebook run was cancelled"})
                raise
            except B3IQError as exc:
                err_dict = exc.to_dict()
                if notebook_id not in self._deleted_ids and self.store.get_notebook(notebook_id) is not None:
                    fail_fields: dict[str, Any] = {"status": "failed", "last_error": err_dict}
                    if not resolved_title:
                        fail_fields["title"] = f"{arxiv_id_or_query} (failed)"
                    self.store.update_notebook(notebook_id, **fail_fields)
                    self._emit(notebook_id, "error", err_dict)
            except Exception as exc:
                err_dict = {
                    "status": 500,
                    "code": "pipeline_error",
                    "detail": str(exc),
                    "endpoint": "orchestrator",
                }
                if notebook_id not in self._deleted_ids and self.store.get_notebook(notebook_id) is not None:
                    fail_fields = {"status": "failed", "last_error": err_dict}
                    if not resolved_title:
                        fail_fields["title"] = f"{arxiv_id_or_query} (failed)"
                    self.store.update_notebook(notebook_id, **fail_fields)
                    self._emit(notebook_id, "error", err_dict)
            finally:
                self._close_stream(notebook_id)

    async def rerun_notebook(
        self,
        *,
        notebook_id: str,
        params: dict[str, Any] | None = None,
        code_override: str | None = None,
        run_tests: bool | None = None,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        async with self._sem:
            nb = self.store.get_notebook(notebook_id)
            if not nb:
                raise KeyError(notebook_id)

            merged_params = normalize_params(params, nb["default_params"], nb["param_schema"])
            algo_code = code_override if (code_override is not None and code_override.strip()) else nb["algorithm_py"]
            has_override = bool(code_override is not None and code_override.strip() and code_override != nb["algorithm_py"])
            should_test = bool(run_tests) if run_tests is not None else has_override

            outcome = await self._execute_in_sandbox(
                notebook_id=notebook_id,
                algorithm_py=algo_code,
                test_algorithm_py=nb["test_algorithm_py"],
                benchmark_py=nb["benchmark_py"],
                params=merged_params,
                run_tests=should_test,
                run_benchmark=True,
                traceparent=traceparent,
            )

            baseline_run = self.store.get_run(nb["baseline_run_id"]) if nb.get("baseline_run_id") else None
            baseline_metrics = baseline_run["metrics"] if baseline_run else {}
            metrics = (
                outcome.benchmark_data.get("metrics")
                if isinstance(outcome.benchmark_data.get("metrics"), dict)
                else {}
            )
            series = (
                outcome.benchmark_data.get("series")
                if isinstance(outcome.benchmark_data.get("series"), list)
                else []
            )
            diff = compute_metric_diff(baseline_metrics, metrics)
            svg_chart = (
                self._build_svg(
                    outcome.benchmark_data,
                    fallback_title=nb.get("title") or "Benchmark Re-run",
                    baseline_metrics=baseline_metrics,
                )
                if outcome.bench_exit_code == 0
                else ""
            )

            run_id = _new_id("run")
            saved = self.store.add_run(
                run_id=run_id,
                notebook_id=notebook_id,
                kind="rerun",
                attempt=0,
                params=merged_params,
                code_override=has_override,
                tests_passed=outcome.tests_passed if should_test else nb["tests_passed"],
                test_summary=outcome.test_summary,
                metrics=metrics,
                series=series,
                chart_meta={
                    "chart_title": outcome.benchmark_data.get("chart_title", ""),
                    "x_label": outcome.benchmark_data.get("x_label", ""),
                    "y_label": outcome.benchmark_data.get("y_label", ""),
                    "comparison": outcome.benchmark_data.get("comparison", []),
                    "baseline_label": outcome.benchmark_data.get("baseline_label", ""),
                    "method_label": outcome.benchmark_data.get("method_label", ""),
                },
                diff=diff,
                svg_chart=svg_chart,
                stdout=outcome.stdout,
                stderr=outcome.stderr,
                exit_code=outcome.bench_exit_code if outcome.bench_exit_code is not None else outcome.test_exit_code,
                sandbox_id=outcome.sandbox_id,
                sandbox_create_ms=outcome.sandbox_create_ms,
                sandbox_exec_ms=outcome.sandbox_exec_ms,
                sandbox_total_ms=outcome.sandbox_total_ms,
            )
            return {
                "run": saved,
                "baseline_run": baseline_run,
                "diff": diff,
                "sandbox_ms": saved["sandbox_total_ms"],
            }

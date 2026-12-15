from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from b3iq import ERROR_CATALOG, AsyncB3IQ
from fastapi.testclient import TestClient

from app.arxiv_parser import extract_arxiv_id, extract_concept_terms, parse_arxiv_atom
from app.b3iq_client import B3IQClient, B3IQError
from app.charts import render_benchmark_svg, sanitize_svg
from app.config import Settings
from app.db import NotebookStore
from app.main import create_app

SAMPLE_ARXIV_ATOM = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"
      xmlns:arxiv="http://arxiv.org/schemas/atom"
      xmlns="http://www.w3.org/2005/Atom">
  <title>arXiv Query</title>
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <published>2017-06-12T17:57:34Z</published>
    <updated>2023-08-02T00:41:18Z</updated>
    <title>Attention Is All You
      Need</title>
    <summary>We propose a new simple network architecture, the Transformer,
      based solely on attention mechanisms.</summary>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <arxiv:primary_category term="cs.CL"/>
    <category term="cs.CL"/>
    <category term="cs.LG"/>
    <link href="https://arxiv.org/abs/1706.03762v7" rel="alternate" type="text/html"/>
    <link href="https://arxiv.org/pdf/1706.03762v7" rel="related" type="application/pdf" title="pdf"/>
  </entry>
</feed>
"""


def _make_settings(tmp_path: Path, *, demo_mode: bool = False) -> Settings:
    return Settings(
        app_name="b3-paper-to-code",
        b3iq_model="b3os/default",
        b3iq_sandbox_id="sbx_01head00000000000000000000",
        data_dir=tmp_path,
        db_path=tmp_path / "notebooks.db",
        demo_mode=demo_mode,
        max_concurrent_runs=2,
    )


def problem(code: str, detail: str, *, retry_after: str | None = None) -> httpx.Response:
    """An error as the API sends it: an RFC 9457 problem with the status and title the API gives that code."""
    status, _, title = ERROR_CATALOG[code]
    headers = {"content-type": "application/problem+json"}
    if retry_after is not None:
        headers["retry-after"] = retry_after
    return httpx.Response(
        status,
        headers=headers,
        json={
            "type": f"https://docs.b3iq.org/errors#{code}",
            "title": title,
            "status": status,
            "code": code,
            "detail": detail,
        },
    )


def _client(cfg: Settings, handler: Any, *, max_retries: int = 3) -> B3IQClient:
    """The app's client on a mock API: the SDK sends every call to `handler`, as it would from inside the service."""
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sdk = AsyncB3IQ(node_url="http://127.0.0.1:7700", api_key=None, http_client=http, max_retries=max_retries)
    return B3IQClient(cfg, sdk=sdk)


class MockB3IQGateway:
    """In-memory mock of B3IQ's /v1/actions/call, /v1/infer/chat/completions, and /v1/sandboxes APIs."""

    def __init__(self, *, fail_first_test: bool = False, upstream_down: bool = False) -> None:
        self.fail_first_test = fail_first_test
        self.upstream_down = upstream_down
        self.calls: list[tuple[str, str, Any]] = []
        self.created_sandboxes: list[dict[str, Any]] = []
        self.deleted_sandboxes: list[str] = []
        self.sandbox_files: dict[str, dict[str, str]] = {}
        self.chat_calls = 0
        self.test_exec_calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        raw_body = request.content.decode("utf-8", errors="replace")
        body: Any = raw_body
        if request.headers.get("content-type", "").startswith("application/json") and raw_body:
            try:
                body = json.loads(raw_body)
            except ValueError:
                pass
        self.calls.append((method, path, body))

        if self.upstream_down:
            return problem("node_unavailable", "B3IQ node unavailable", retry_after="0")

        if method == "POST" and path == "/v1/actions/call":
            ref = body.get("ref", "")
            if ref.startswith("io.b3os/arxiv/"):
                return httpx.Response(
                    200,
                    json={
                        "object": "action_result",
                        "ref": ref,
                        "output": {"atom": SAMPLE_ARXIV_ATOM},
                        "upstream_status": 200,
                        "timing": {"total_ms": 14.2},
                    },
                )
            if ref.startswith("io.b3os/wikipedia/search"):
                return httpx.Response(
                    200,
                    json={
                        "object": "action_result",
                        "ref": ref,
                        "output": {
                            "results": [
                                {
                                    "title": "Transformer (deep learning)",
                                    "pageid": 123,
                                    "url": "https://en.wikipedia.org/wiki/Transformer_(deep_learning)",
                                    "snippet": "Attention-based architecture.",
                                }
                            ],
                            "total": 1,
                        },
                        "timing": {"total_ms": 9.1},
                    },
                )
            if ref.startswith("io.b3os/wikipedia/get-summary"):
                return httpx.Response(
                    200,
                    json={
                        "object": "action_result",
                        "ref": ref,
                        "output": {
                            "title": "Transformer (deep learning)",
                            "description": "Deep learning model",
                            "extract": "Transformers use scaled dot-product multi-head self-attention.",
                            "url": "https://en.wikipedia.org/wiki/Transformer_(deep_learning)",
                        },
                        "timing": {"total_ms": 8.4},
                    },
                )
            return problem("action_not_found", ref)

        if method == "POST" and path == "/v1/infer/chat/completions":
            self.chat_calls += 1
            if self.chat_calls == 1:
                synth = {
                    "summary_markdown": "### Core Contribution\nScaled dot-product attention stabilizes logits.",
                    "equations": [
                        {
                            "name": "Scaled Dot-Product Attention",
                            "formula": "softmax(Q K^T / sqrt(d_k)) V",
                            "description": "Scales inner products by sqrt(d_k).",
                        }
                    ],
                    "param_schema": [
                        {
                            "name": "d_model",
                            "label": "Model Dim",
                            "type": "int",
                            "min": 8,
                            "max": 64,
                            "step": 8,
                            "default": 16,
                            "description": "Embedding dimension",
                        },
                        {
                            "name": "temperature",
                            "label": "Temperature",
                            "type": "float",
                            "min": 0.5,
                            "max": 2.0,
                            "step": 0.5,
                            "default": 1.0,
                            "description": "Softmax scale",
                        },
                    ],
                    "default_params": {"d_model": 16, "temperature": 1.0},
                    "algorithm_py": "def attention_score(d_model=16, temperature=1.0):\n    return round(d_model / (temperature * 4.0), 4)\n",
                    "test_algorithm_py": "import unittest\nfrom algorithm import attention_score\nclass T(unittest.TestCase):\n    def test_pos(self):\n        self.assertGreater(attention_score(), 0)\n",
                    "benchmark_py": "import json, os\np = json.loads(os.getenv('PARAMS_JSON', '{}'))\nprint('B3_BENCHMARK_JSON:' + json.dumps({'metrics': {'score': 4.0}}))\n",
                }
                content = json.dumps(synth)
            else:
                repaired = {
                    "diagnosis": "Fixed division scale in attention_score.",
                    "algorithm_py": "def attention_score(d_model=16, temperature=1.0):\n    return round((d_model * 1.5) / max(0.1, temperature), 4)\n",
                    "test_algorithm_py": "import unittest\nfrom algorithm import attention_score\nclass T(unittest.TestCase):\n    def test_pos(self):\n        self.assertGreater(attention_score(), 0)\n",
                    "benchmark_py": "import json, os\np = json.loads(os.getenv('PARAMS_JSON', '{}'))\nprint('B3_BENCHMARK_JSON:' + json.dumps({'metrics': {'score': 6.0}}))\n",
                }
                content = json.dumps(repaired)
            return httpx.Response(
                200,
                json={
                    "id": f"chatcmpl_{self.chat_calls}",
                    "model": "b3os/default",
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 240},
                },
            )

        if method == "POST" and path == "/v1/sandboxes":
            sbx_id = f"sbx_01test{len(self.created_sandboxes):020d}"
            self.created_sandboxes.append({"id": sbx_id, "payload": body})
            self.sandbox_files[sbx_id] = {}
            return httpx.Response(
                201,
                json={
                    "id": sbx_id,
                    "object": "sandbox",
                    "status": "running",
                    "template": {"name": body.get("template", "code-interpreter")},
                    "egress": body.get("egress"),
                    "timing": {"start_ms": 38.4, "total_ms": 41.2},
                },
            )

        if method == "PUT" and path.startswith("/v1/sandboxes/") and path.endswith("/files"):
            sbx_id = path.split("/")[3]
            file_path = request.url.params.get("path", "")
            self.sandbox_files.setdefault(sbx_id, {})[file_path] = raw_body
            return httpx.Response(200, json={"path": file_path, "size": len(raw_body)})

        if method == "POST" and path.startswith("/v1/sandboxes/") and path.endswith("/exec"):
            cmd = body.get("cmd", [])
            cmd_str = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
            if "unittest" in cmd_str:
                self.test_exec_calls += 1
                if self.fail_first_test and self.test_exec_calls == 1:
                    return httpx.Response(
                        200,
                        json={
                            "object": "exec_result",
                            "exit_code": 1,
                            "timed_out": False,
                            "stdout": "",
                            "stderr": "AssertionError: attention_score failed\nFAILED (failures=1)\n",
                            "duration_ms": 11.2,
                        },
                    )
                return httpx.Response(
                    200,
                    json={
                        "object": "exec_result",
                        "exit_code": 0,
                        "timed_out": False,
                        "stdout": "test_pos (test_algorithm.T) ... ok\n",
                        "stderr": "Ran 1 test in 0.002s\n\nOK\n",
                        "duration_ms": 12.5,
                    },
                )
            # benchmark.py execution
            params = json.loads((body.get("env") or {}).get("PARAMS_JSON") or "{}")
            d_model = float(params.get("d_model", 16))
            temp = float(params.get("temperature", 1.0))
            entropy = round((d_model / 16.0) * (1.2 + 0.4 * temp), 4)
            fwd_ms = round(0.5 + d_model * 0.04, 2)
            bench_payload = {
                "chart_title": f"Attention Sweep (d={int(d_model)}, tau={temp})",
                "x_label": "Seq Len",
                "y_label": "Entropy",
                "metrics": {"scaled_entropy": entropy, "forward_ms": fwd_ms},
                "series": [
                    {"label": "Scaled", "points": [{"x": 4, "y": round(entropy * 0.7, 3)}, {"x": 16, "y": entropy}]}
                ],
            }
            return httpx.Response(
                200,
                json={
                    "object": "exec_result",
                    "exit_code": 0,
                    "timed_out": False,
                    "stdout": f"B3_BENCHMARK_JSON:{json.dumps(bench_payload)}\n",
                    "stderr": "",
                    "duration_ms": 16.8,
                },
            )

        if method == "DELETE" and path.startswith("/v1/sandboxes/"):
            sbx_id = path.split("/")[3]
            self.deleted_sandboxes.append(sbx_id)
            return httpx.Response(200, json={"id": sbx_id, "status": "stopped"})

        return problem("route_not_found", path)


# ===== Unit Tests =====


def test_arxiv_parser_id_and_atom() -> None:
    assert extract_arxiv_id("2305.14314") == "2305.14314"
    assert extract_arxiv_id("https://arxiv.org/abs/1706.03762v7") == "1706.03762v7"
    assert extract_arxiv_id("arXiv:2106.09685") == "2106.09685"
    assert extract_arxiv_id("speculative decoding transformers") is None

    papers = parse_arxiv_atom({"atom": SAMPLE_ARXIV_ATOM})
    assert len(papers) == 1
    p = papers[0]
    assert p["arxiv_id"] == "1706.03762"
    assert p["title"] == "Attention Is All You Need"
    assert p["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
    assert p["published"] == "2017-06-12"
    assert p["primary_category"] == "cs.CL"
    assert p["pdf_url"].endswith("1706.03762v7")

    concepts = extract_concept_terms(p["title"], p["summary"])
    assert any("Attention" in c or "Transformer" in c for c in concepts)


def test_svg_sanitizer_and_chart_renderer() -> None:
    dirty = (
        '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
        "<script>alert('xss')</script>"
        '<rect x="0" y="0" width="10" height="10" onclick="evil()"/>'
        "<foreignObject><body>bad</body></foreignObject>"
        "</svg>"
    )
    cleaned = sanitize_svg(dirty)
    assert "<script" not in cleaned
    assert "onload" not in cleaned
    assert "onclick" not in cleaned
    assert "foreignObject" not in cleaned
    assert "<rect" in cleaned

    line_svg = render_benchmark_svg(
        title="Entropy vs Seq Len",
        x_label="Seq Len",
        y_label="Entropy",
        series=[{"label": "Scaled", "points": [{"x": 4, "y": 1.1}, {"x": 16, "y": 2.4}]}],
    )
    assert line_svg.startswith("<svg")
    assert "<path" in line_svg

    bar_svg = render_benchmark_svg(title="Scalar Metrics", metrics={"speedup": 2.4, "alpha": 0.85})
    assert bar_svg.startswith("<svg")
    assert "<rect" in bar_svg
    assert "Manrope App" in line_svg
    assert "#306aff" in line_svg


def test_sqlite_store_wal_and_cascade(tmp_path: Path) -> None:
    store = NotebookStore(tmp_path / "test.db")
    store.init()
    try:
        assert store.healthcheck() is True
        mode = store._require_conn().execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        nb = store.create_notebook(notebook_id="nb_test1", query="1706.03762")
        assert nb["status"] == "queued"
        store.append_event("nb_test1", "status", {"stage": "arxiv"})
        store.add_run(
            run_id="run_1",
            notebook_id="nb_test1",
            kind="baseline",
            attempt=0,
            params={"d_model": 16},
            code_override=False,
            tests_passed=True,
            test_summary="OK",
            metrics={"score": 1.0},
            series=[],
            chart_meta={},
            diff={},
            svg_chart="<svg/>",
            stdout="ok",
            stderr="",
            exit_code=0,
            sandbox_id="sbx_1",
            sandbox_create_ms=40.0,
            sandbox_exec_ms=10.0,
            sandbox_total_ms=50.0,
        )
        assert len(store.list_runs("nb_test1")) == 1
        assert len(store.list_events("nb_test1")) == 1
        assert store.delete_notebook("nb_test1") is True
        assert store.list_runs("nb_test1") == []
        assert store.list_events("nb_test1") == []
    finally:
        store.close()


# ===== HTTP API + Mocked B3IQ Integration Tests =====


def test_healthz_static_assets_and_cache_control(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    gw = MockB3IQGateway()
    client = _client(cfg, gw.handler)
    app = create_app(settings=cfg, client=client)

    with TestClient(app) as tc:
        r = tc.get("/healthz")
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True
        assert data["app"] == "b3-paper-to-code"
        assert data["db"] == "ok"
        assert data["auth_mode"] == "sandbox-grant"
        assert "no-cache" in r.headers["cache-control"]

        html = tc.get("/")
        assert html.status_code == 200
        assert "./styles.css" in html.text
        assert "./app.js" in html.text
        assert "Paper brief &amp; benchmark" in html.text
        assert 'id="nb-bench-svg"' in html.text
        assert 'id="run-recap-inset"' in html.text
        assert "https://cdn." not in html.text
        assert "fonts.googleapis.com" not in html.text
        assert "no-cache" in html.headers["cache-control"]

        for asset in ("/b3iq-ui.css", "/styles.css", "/app.js", "/favicon.svg"):
            ar = tc.get(asset)
            assert ar.status_code == 200
            assert "no-cache" in ar.headers["cache-control"]

        for font_asset in ("/manrope.woff2", "/geist-mono.woff2"):
            fr = tc.get(font_asset)
            assert fr.status_code == 200
            assert fr.headers["content-type"].startswith("font/woff2")
            assert len(fr.content) > 1000


def test_papers_search_and_full_self_repair_pipeline_and_rerun(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    gw = MockB3IQGateway(fail_first_test=True)
    client = _client(cfg, gw.handler)
    app = create_app(settings=cfg, client=client)

    with TestClient(app) as tc:
        # 1. Search endpoint parses arXiv Atom XML
        sr = tc.get("/api/papers/search", params={"q": "1706.03762"})
        assert sr.status_code == 200
        papers = sr.json()["papers"]
        assert len(papers) == 1
        assert papers[0]["arxiv_id"] == "1706.03762"

        # 2. Create notebook -> triggers async pipeline with self-repair
        cr = tc.post("/api/notebooks", json={"arxiv_id_or_query": "1706.03762", "max_repair_attempts": 2})
        assert cr.status_code == 202
        nb_id = cr.json()["notebook"]["id"]
        assert cr.json()["stream_url"] == f"./api/notebooks/{nb_id}/stream"

        # 3. Consume SSE stream until completion
        with tc.stream("GET", f"/api/notebooks/{nb_id}/stream") as stream_resp:
            assert stream_resp.status_code == 200
            assert "text/event-stream" in stream_resp.headers["content-type"]
            sse_text = "".join(stream_resp.iter_text())
        assert "event: paper" in sse_text
        assert "event: repair" in sse_text
        assert "event: benchmark" in sse_text
        assert "event: complete" in sse_text

        # 4. Verify persisted notebook state and sandbox isolation + cleanup
        detail = tc.get(f"/api/notebooks/{nb_id}").json()
        nb = detail["notebook"]
        assert nb["status"] == "completed"
        assert nb["tests_passed"] is True
        assert nb["repair_attempts"] == 1
        assert nb["arxiv_id"] == "1706.03762"
        assert len(detail["runs"]) == 2  # failed attempt + passing baseline
        assert detail["baseline_run"]["svg_chart"].startswith("<svg")

        # Verify every created sandbox used warm-pool code-interpreter + egress deny + zero secrets + was deleted!
        assert len(gw.created_sandboxes) == 2
        for sbx in gw.created_sandboxes:
            assert sbx["payload"]["template"] == "code-interpreter"
            assert sbx["payload"]["vcpu"] == 1
            assert sbx["payload"]["memory_mib"] == 1024
            assert sbx["payload"]["egress"] == {"mode": "deny"}
            assert "secrets" not in sbx["payload"]
        assert set(gw.deleted_sandboxes) == {s["id"] for s in gw.created_sandboxes}

        # 5. Hyperparameter re-run in fresh sandbox with diff vs baseline
        rr = tc.post(
            f"/api/notebooks/{nb_id}/rerun",
            json={"params": {"d_model": 32, "temperature": 1.5}},
        )
        assert rr.status_code == 200
        rerun_data = rr.json()
        assert rerun_data["run"]["kind"] == "rerun"
        assert rerun_data["run"]["params"]["d_model"] == 32
        assert rerun_data["diff"]["scaled_entropy"]["delta"] > 0
        assert rerun_data["sandbox_ms"] > 0
        assert len(gw.created_sandboxes) == 3
        assert len(gw.deleted_sandboxes) == 3

        # 6. Export .py and .json + list + delete
        exp_py = tc.get(f"/api/notebooks/{nb_id}/export.py")
        assert exp_py.status_code == 200
        assert "def attention_score" in exp_py.text
        exp_json = tc.get(f"/api/notebooks/{nb_id}/export.json")
        assert exp_json.status_code == 200
        assert len(exp_json.json()["runs"]) == 3

        assert len(tc.get("/api/notebooks").json()["notebooks"]) == 1
        del_r = tc.delete(f"/api/notebooks/{nb_id}")
        assert del_r.status_code == 200
        assert tc.get(f"/api/notebooks/{nb_id}").status_code == 404


def test_upstream_failure_returns_honest_structured_error(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, demo_mode=False)
    gw = MockB3IQGateway(upstream_down=True)
    client = _client(cfg, gw.handler)
    app = create_app(settings=cfg, client=client)

    with TestClient(app) as tc:
        r = tc.get("/api/papers/search", params={"q": "1706.03762"})
        assert r.status_code == 503
        body = r.json()
        assert body["error"]["code"] == "node_unavailable"
        assert body["error"]["endpoint"] == "/v1/actions/call"
        assert "temporarily unavailable" in body["error"]["detail"]

        # Notebook run also records honest failure instead of faking demo data
        cr = tc.post("/api/notebooks", json={"arxiv_id_or_query": "1706.03762"})
        nb_id = cr.json()["notebook"]["id"]
        with tc.stream("GET", f"/api/notebooks/{nb_id}/stream") as stream_resp:
            sse_text = "".join(stream_resp.iter_text())
        assert "event: error" in sse_text
        nb = tc.get(f"/api/notebooks/{nb_id}").json()["notebook"]
        assert nb["status"] == "failed"
        assert nb["title"] == "1706.03762 (failed)"
        assert nb["last_error"]["code"] == "node_unavailable"


def test_eval_endpoint_contract(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    gw = MockB3IQGateway()
    client = _client(cfg, gw.handler)
    app = create_app(settings=cfg, client=client)

    with TestClient(app) as tc:
        r = tc.post("/api/eval", json={"arxiv_id_or_query": "1706.03762", "max_repair_attempts": 1})
        assert r.status_code == 200
        ev = r.json()
        assert ev["arxiv_id"] == "1706.03762"
        assert ev["tests_passed"] is True
        assert "def " in ev["algorithm_py"]
        assert ev["svg_chart"].startswith("<svg")
        assert isinstance(ev["metrics"], dict)


@pytest.mark.parametrize(
    "arxiv_id,tweak_params",
    [
        ("1706.03762", {"d_model": 48, "temperature": 2.0}),
        ("2106.09685", {"rank": 8, "steps": 40}),
        ("2211.17192", {"gamma": 8, "alignment": 0.9}),
        ("2305.18290", {"beta": 0.4, "steps": 40}),
    ],
)
def test_demo_mode_real_python_execution_and_export(
    tmp_path: Path, arxiv_id: str, tweak_params: dict[str, Any]
) -> None:
    cfg = _make_settings(tmp_path, demo_mode=True)
    client = B3IQClient(cfg)
    app = create_app(settings=cfg, client=client)

    with TestClient(app) as tc:
        ev = tc.post("/api/eval", json={"arxiv_id_or_query": arxiv_id}).json()
        assert ev["tests_passed"] is True
        assert ev["arxiv_id"] == arxiv_id
        assert ev["metrics"]
        assert ev["svg_chart"].startswith("<svg")

        nb_id = ev["notebook_id"]
        rr = tc.post(f"/api/notebooks/{nb_id}/rerun", json={"params": tweak_params})
        assert rr.status_code == 200
        rerun = rr.json()
        assert rerun["run"]["exit_code"] == 0
        assert rerun["diff"]

        # Verify exported single-file Python script actually runs cleanly!
        script_text = tc.get(f"/api/notebooks/{nb_id}/export.py").text
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
            tf.write(script_text)
            script_path = Path(tf.name)
        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            assert proc.returncode == 0, f"Exported script failed:\n{proc.stderr}"
            assert "B3_BENCHMARK_JSON:" in proc.stdout
        finally:
            script_path.unlink(missing_ok=True)


def test_lora_demo_metrics_distinct_and_comparison_persisted(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, demo_mode=True)
    client = B3IQClient(cfg)
    app = create_app(settings=cfg, client=client)

    with TestClient(app) as tc:
        ev = tc.post("/api/eval", json={"arxiv_id_or_query": "2106.09685"}).json()
        assert ev["tests_passed"] is True
        metrics = ev["metrics"]
        assert metrics["param_reduction_x"] == 4.0
        assert metrics["memory_saved_pct"] == 75.0
        assert metrics["trainable_params"] == 256
        assert metrics["full_params"] == 1024
        assert "full_forward_ms" in metrics and "lora_forward_ms" in metrics
        assert "forward_speedup" not in metrics

        detail = tc.get(f"/api/notebooks/{ev['notebook_id']}").json()
        base_run = detail["baseline_run"]
        comp = base_run["chart_meta"].get("comparison") or []
        assert [c["label"] for c in comp] == ["Trainable params", "Peak memory", "Forward latency"]

        # Verify strict sentence-case labels on equations and sliders
        eq_names = [e["name"] for e in detail["notebook"]["equations"]]
        assert eq_names == ["LoRA update rule", "Forward pass", "Parameter count"]
        slider_labels = [p["label"] for p in detail["notebook"]["param_schema"]]
        assert slider_labels == ["Hidden dimension (d)", "LoRA rank (r)", "Optimization steps", "Enable LoRA"]


@pytest.mark.asyncio
async def test_b3iq_client_retries_a_busy_api_and_never_retries_4xx(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    attempts = {"count": 0}
    seen_auth: list[tuple[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append((request.url.path, request.headers.get("authorization")))
        if request.url.path == "/v1/sandboxes":
            attempts["count"] += 1
            if attempts["count"] == 1:
                return problem("node_unavailable", "node restarting", retry_after="0")
            if attempts["count"] == 2:
                return problem("concurrency_limited", "too many sandboxes", retry_after="0")
            return httpx.Response(201, json={"id": "sbx_recovered", "status": "running"})
        if request.url.path == "/v1/actions/call":
            attempts["count"] += 1
            return problem("action_not_found", "missing")
        if request.url.path == "/v1/infer/chat/completions":
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "ok"}}], "model": "b3os/default"},
            )
        return problem("concurrency_limited", "max concurrent reached", retry_after="0")

    client = _client(cfg, handler)
    try:
        # A busy API is retried by the SDK until the sandbox is created.
        sbx = await client.create_runner_sandbox()
        assert sbx["id"] == "sbx_recovered"
        assert sbx["_wall_ms"] >= 0
        assert attempts["count"] == 3

        # Inside the service the SDK sends no key: the service's grant authorizes every call, inference too.
        await client.chat_completion([{"role": "user", "content": "hi"}])
        assert seen_auth[0] == ("/v1/sandboxes", None)
        assert seen_auth[-1] == ("/v1/infer/chat/completions", None)
        assert client.auth_mode == "sandbox-grant"

        # 404 must NOT be retried
        before = attempts["count"]
        with pytest.raises(B3IQError) as exc_info:
            await client.call_action("io.b3os/arxiv/search@1", {"query": "test"})
        assert exc_info.value.to_dict() == {
            "status": 404,
            "code": "action_not_found",
            "detail": "missing",
            "endpoint": "/v1/actions/call",
        }
        assert attempts["count"] == before + 1

        # Exhausted 429 concurrency_limited yields human-readable message
        seen_auth.clear()
        with pytest.raises(B3IQError) as exc_429:
            await client.exec_sandbox("sbx_recovered", ["python3", "-V"])
        assert len(seen_auth) == 4
        assert exc_429.value.status == 429
        assert exc_429.value.code == "concurrency_limited"
        assert "concurrency limit" in exc_429.value.detail.lower()
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_b3iq_client_reports_chat_errors_timeouts_and_an_unreachable_api(tmp_path: Path) -> None:
    # The chat route reports errors in the OpenAI shape. A call that gets no answer is a timeout or an unreachable API.
    no_model = httpx.Response(404, json={"error": {"code": "model_not_available", "message": "No such model"}})
    for answer, status, code in (
        (no_model, 404, "model_not_available"),
        (httpx.ReadTimeout("no answer"), 504, "upstream_timeout"),
        (httpx.ConnectError("refused"), 502, "upstream_unreachable"),
    ):

        def fail(request: httpx.Request, answer: httpx.Response | Exception = answer) -> httpx.Response:
            if isinstance(answer, Exception):
                raise answer
            return answer

        client = _client(_make_settings(tmp_path), fail, max_retries=0)
        try:
            with pytest.raises(B3IQError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "hi"}])
            assert (exc_info.value.status, exc_info.value.code) == (status, code)
            assert exc_info.value.endpoint == "/v1/infer/chat/completions"
        finally:
            await client.aclose()


def test_auth_mode_follows_how_the_sdk_authorizes_calls(tmp_path: Path) -> None:
    def api(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    # On a developer's machine the SDK sends B3IQ_API_KEY to the API host.
    with_key = AsyncB3IQ(
        api_key="b3iq_key_test",
        base_url="https://api.b3iq.test",
        transport="http",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(api)),
    )
    cfg = _make_settings(tmp_path)
    app = create_app(settings=cfg, client=B3IQClient(cfg, sdk=with_key))
    with TestClient(app) as tc:
        assert tc.get("/healthz").json()["auth_mode"] == "api-key"
        assert tc.get("/api/config").json()["auth_mode"] == "api-key"

    # Demo mode makes no calls, whatever the SDK would use.
    demo = _make_settings(tmp_path, demo_mode=True)
    app = create_app(settings=demo, client=B3IQClient(demo, sdk=with_key))
    with TestClient(app) as tc:
        assert tc.get("/healthz").json()["auth_mode"] == "demo"


def test_the_app_reaches_b3iq_only_through_the_sdk() -> None:
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for module in sorted(app_dir.glob("*.py")):
        code = module.read_text(encoding="utf-8")
        for library in ("httpx", "requests", "aiohttp", "urllib.request"):
            assert not re.search(rf"^\s*(import|from) {re.escape(library)}\b", code, re.M), (
                f"app/{module.name} imports {library}: call B3IQ through the b3iq SDK"
            )


def test_export_python_handles_import_algorithm_module() -> None:
    from app.main import _build_export_python

    nb = {
        "title": "Import Test Paper",
        "arxiv_id": "9999.00001",
        "abs_url": "https://arxiv.org/abs/9999.00001",
        "authors": ["Ada Lovelace"],
        "default_params": {"n": 4},
        "algorithm_py": "def compute(n):\n    return n * 2\n",
        "test_algorithm_py": (
            "import unittest\n"
            "import algorithm\n"
            "class TestAlgo(unittest.TestCase):\n"
            "    def test_compute(self):\n"
            "        self.assertEqual(algorithm.compute(5), 10)\n"
        ),
        "benchmark_py": (
            "import json\n"
            "import algorithm as alg\n"
            "def main():\n"
            "    print('B3_BENCHMARK_JSON:' + json.dumps({'metrics': {'val': alg.compute(4)}}))\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        ),
    }
    script = _build_export_python(nb)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
        tf.write(script)
        script_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, f"Exported script failed:\n{proc.stderr}"
        assert "B3_BENCHMARK_JSON:" in proc.stdout
    finally:
        script_path.unlink(missing_ok=True)


def test_benchmark_crash_not_marked_passing(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    gw = MockB3IQGateway()

    orig_handler = gw.handler

    def crash_bench_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/exec"):
            body = json.loads(request.content.decode("utf-8"))
            cmd = body.get("cmd", [])
            if "benchmark.py" in " ".join(cmd):
                return httpx.Response(
                    200,
                    json={
                        "object": "exec_result",
                        "exit_code": 1,
                        "timed_out": False,
                        "stdout": "",
                        "stderr": "ZeroDivisionError: division by zero\n",
                        "duration_ms": 5.0,
                    },
                )
        return orig_handler(request)

    client = _client(cfg, crash_bench_handler)
    app = create_app(settings=cfg, client=client)
    with TestClient(app) as tc:
        r = tc.post("/api/eval", json={"arxiv_id_or_query": "1706.03762", "max_repair_attempts": 0})
        assert r.status_code == 200
        assert r.json()["tests_passed"] is False

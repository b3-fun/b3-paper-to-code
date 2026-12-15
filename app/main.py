from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .arxiv_parser import CLASSIC_PAPERS, extract_arxiv_id, parse_arxiv_atom
from .b3iq_client import B3IQClient, B3IQError
from .config import Settings, load_settings
from .db import NotebookStore
from .demo_fixtures import search_demo_papers
from .orchestrator import PaperLabOrchestrator

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class CreateNotebookRequest(BaseModel):
    arxiv_id_or_query: str = Field(..., min_length=1, max_length=300)
    max_repair_attempts: int = Field(default=2, ge=0, le=5)


class RerunRequest(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)
    code_override: str | None = None
    run_tests: bool | None = None


class EvalRequest(BaseModel):
    arxiv_id_or_query: str = Field(..., min_length=1, max_length=300)
    max_repair_attempts: int = Field(default=2, ge=0, le=3)


def _traceparent(request: Request) -> str | None:
    return request.headers.get("traceparent")


def _build_export_python(nb: dict[str, Any]) -> str:
    """Assemble a single self-contained, runnable Python script from a persisted notebook."""
    authors = ", ".join(nb.get("authors") or [])
    header = (
        f'"""\n'
        f"Paper: {nb.get('title', '')}\n"
        f"arXiv: {nb.get('arxiv_id', '')} ({nb.get('abs_url', '')})\n"
        f"Authors: {authors}\n"
        f"Exported by b3-paper-to-code\n\n"
        f"Usage:\n"
        f"  python3 paper.py              # Run unit tests + empirical benchmark\n"
        f"  python3 paper.py --test       # Run unit tests only\n"
        f"  python3 paper.py --params '{json.dumps(nb.get('default_params') or {})}'\n"
        f'"""\n\n'
        f"from __future__ import annotations\n\n"
    )

    def _strip_future(src: str) -> str:
        return re.sub(r"^\s*from\s+__future__\s+import\s+.*$", "", src, flags=re.MULTILINE).strip()

    algo = _strip_future(nb.get("algorithm_py") or "")
    algo_alias = (
        "\n\n# Register inlined algorithm module so `import algorithm` and `from algorithm import ...` work standalone.\n"
        "import sys as _b3_export_sys\n"
        "_b3_export_sys.modules['algorithm'] = _b3_export_sys.modules[__name__]\n"
        "algorithm = _b3_export_sys.modules[__name__]\n"
    )
    tests = _strip_future(nb.get("test_algorithm_py") or "")
    tests = re.sub(
        r'if\s+__name__\s*==\s*["\']__main__["\']\s*:\s*\n\s*unittest\.main\(\)',
        "",
        tests,
    ).strip()

    bench = _strip_future(nb.get("benchmark_py") or "")
    bench = re.sub(
        r'if\s+__name__\s*==\s*["\']__main__["\']\s*:\s*\n\s*main\(\)',
        "",
        bench,
    ).strip()

    runner = (
        '\nif __name__ == "__main__":\n'
        "    import sys, unittest\n"
        '    if "--test" in sys.argv:\n'
        "        suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])\n"
        "        res = unittest.TextTestRunner(verbosity=2).run(suite)\n"
        "        sys.exit(0 if res.wasSuccessful() else 1)\n"
        "    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])\n"
        "    res = unittest.TextTestRunner(verbosity=1).run(suite)\n"
        "    if not res.wasSuccessful():\n"
        "        sys.exit(1)\n"
        '    if "main" in globals() and callable(globals()["main"]):\n'
        "        main()\n"
    )
    return (
        header
        + "# === algorithm.py ===\n"
        + algo
        + algo_alias
        + "\n# === test_algorithm.py ===\n"
        + tests
        + "\n\n# === benchmark.py ===\n"
        + bench
        + "\n"
        + runner
    )


def create_app(
    *,
    settings: Settings | None = None,
    client: B3IQClient | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    store = NotebookStore(cfg.db_path)
    b3_client = client or B3IQClient(cfg)
    orchestrator = PaperLabOrchestrator(cfg, store, b3_client)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        store.init()
        try:
            yield
        finally:
            await orchestrator.shutdown()
            await b3_client.aclose()
            store.close()

    app = FastAPI(
        title="b3-paper-to-code",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.store = store
    app.state.client = b3_client
    app.state.orchestrator = orchestrator

    @app.middleware("http")
    async def add_cache_control(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "private, no-cache"
        return response

    @app.exception_handler(B3IQError)
    async def b3iq_error_handler(_request: Request, exc: B3IQError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status if 400 <= exc.status <= 599 else 502,
            content={"error": exc.to_dict()},
            headers={"Cache-Control": "private, no-cache"},
        )

    def _serve_static(filename: str, media_type: str) -> FileResponse:
        target = (STATIC_DIR / filename).resolve()
        if not target.exists() or target.parent != STATIC_DIR.resolve():
            raise HTTPException(status_code=404, detail="Static asset not found")
        return FileResponse(
            target,
            media_type=media_type,
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        db_ok = store.healthcheck()
        return {
            "ok": db_ok,
            "app": cfg.app_name,
            "db": "ok" if db_ok else "error",
            "auth_mode": b3_client.auth_mode,
            "model": cfg.b3iq_model,
            "demo_mode": cfg.demo_mode,
        }

    @app.get("/")
    async def index() -> FileResponse:
        return _serve_static("index.html", "text/html; charset=utf-8")

    @app.get("/b3iq-ui.css")
    async def b3iq_ui_css() -> FileResponse:
        return _serve_static("b3iq-ui.css", "text/css; charset=utf-8")

    @app.get("/manrope.woff2")
    async def manrope_woff2() -> FileResponse:
        return _serve_static("manrope.woff2", "font/woff2")

    @app.get("/geist-mono.woff2")
    async def geist_mono_woff2() -> FileResponse:
        return _serve_static("geist-mono.woff2", "font/woff2")

    @app.get("/styles.css")
    async def styles_css() -> FileResponse:
        return _serve_static("styles.css", "text/css; charset=utf-8")

    @app.get("/app.js")
    async def app_js() -> FileResponse:
        return _serve_static("app.js", "application/javascript; charset=utf-8")

    @app.get("/favicon.svg")
    async def favicon_svg() -> FileResponse:
        return _serve_static("favicon.svg", "image/svg+xml")

    @app.get("/favicon.ico")
    async def favicon_ico() -> Response:
        return Response(status_code=204)

    @app.get("/static/{filename}")
    async def static_file(filename: str) -> FileResponse:
        media_map = {
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".html": "text/html; charset=utf-8",
            ".woff2": "font/woff2",
        }
        ext = Path(filename).suffix.lower()
        return _serve_static(filename, media_map.get(ext, "application/octet-stream"))

    @app.get("/api/config")
    async def api_config() -> dict[str, Any]:
        return {
            "app": cfg.app_name,
            "model": cfg.b3iq_model,
            "auth_mode": b3_client.auth_mode,
            "demo_mode": cfg.demo_mode,
            "packs": ["io.b3os/arxiv", "io.b3os/wikipedia"],
            "sandbox_template": "code-interpreter",
            "sandbox_egress": "deny",
            "classic_papers": CLASSIC_PAPERS,
        }

    @app.get("/api/papers/search")
    async def api_papers_search(
        request: Request,
        q: str = Query(..., min_length=1, max_length=300),
        max_results: int = Query(default=8, ge=1, le=20),
    ) -> dict[str, Any]:
        query = q.strip()
        if cfg.demo_mode:
            return {"query": query, "papers": search_demo_papers(query, max_results=max_results)}

        tp = _traceparent(request)
        arxiv_id = extract_arxiv_id(query)
        papers: list[dict[str, Any]] = []
        if arxiv_id:
            res = await b3_client.arxiv_get_papers([arxiv_id], traceparent=tp)
            papers = parse_arxiv_atom(res.get("output"))
        if not papers:
            res = await b3_client.arxiv_search(query, max_results=max_results, traceparent=tp)
            papers = parse_arxiv_atom(res.get("output"))
        return {"query": query, "papers": papers[:max_results]}

    @app.post("/api/notebooks", status_code=202)
    async def api_create_notebook(body: CreateNotebookRequest, request: Request) -> dict[str, Any]:
        nb = orchestrator.start_notebook(
            arxiv_id_or_query=body.arxiv_id_or_query,
            max_repair_attempts=body.max_repair_attempts,
            traceparent=_traceparent(request),
        )
        return {
            "notebook": nb,
            "stream_url": f"./api/notebooks/{nb['id']}/stream",
        }

    @app.get("/api/notebooks/{notebook_id}/stream")
    async def api_stream_notebook(
        notebook_id: str,
        request: Request,
        after_seq: int = Query(default=0, ge=0),
    ) -> StreamingResponse:
        nb = store.get_notebook(notebook_id)
        if not nb:
            raise HTTPException(status_code=404, detail="Notebook not found")

        last_ev_header = request.headers.get("last-event-id")
        start_seq = after_seq
        if last_ev_header and last_ev_header.isdigit():
            start_seq = max(start_seq, int(last_ev_header))

        async def event_generator() -> AsyncIterator[str]:
            async for ev in orchestrator.subscribe(notebook_id, after_seq=start_seq):
                if await request.is_disconnected():
                    break
                ev_type = ev["event_type"]
                seq = ev.get("seq", 0)
                data_json = json.dumps(ev["payload"], ensure_ascii=False)
                yield f"id: {seq}\nevent: {ev_type}\ndata: {data_json}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "private, no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/notebooks")
    async def api_list_notebooks(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        return {"notebooks": store.list_notebooks(limit=limit)}

    @app.get("/api/notebooks/{notebook_id}")
    async def api_get_notebook(notebook_id: str) -> dict[str, Any]:
        nb = store.get_notebook(notebook_id)
        if not nb:
            raise HTTPException(status_code=404, detail="Notebook not found")
        runs = store.list_runs(notebook_id)
        events = store.list_events(notebook_id)
        baseline = store.get_run(nb["baseline_run_id"]) if nb.get("baseline_run_id") else None
        return {
            "notebook": nb,
            "runs": runs,
            "baseline_run": baseline,
            "events": events,
        }

    @app.post("/api/notebooks/{notebook_id}/rerun")
    async def api_rerun_notebook(
        notebook_id: str,
        body: RerunRequest,
        request: Request,
    ) -> dict[str, Any]:
        nb = store.get_notebook(notebook_id)
        if not nb:
            raise HTTPException(status_code=404, detail="Notebook not found")
        if not nb.get("algorithm_py") or not nb.get("benchmark_py"):
            raise HTTPException(
                status_code=409,
                detail="Notebook does not have a synthesized implementation ready to re-run yet",
            )
        return await orchestrator.rerun_notebook(
            notebook_id=notebook_id,
            params=body.params,
            code_override=body.code_override,
            run_tests=body.run_tests,
            traceparent=_traceparent(request),
        )

    @app.get("/api/notebooks/{notebook_id}/export.py")
    async def api_export_python(notebook_id: str) -> PlainTextResponse:
        nb = store.get_notebook(notebook_id)
        if not nb:
            raise HTTPException(status_code=404, detail="Notebook not found")
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", nb.get("arxiv_id") or nb["id"])
        script = _build_export_python(nb)
        return PlainTextResponse(
            content=script,
            media_type="text/x-python; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="paper_{slug}.py"',
                "Cache-Control": "private, no-cache",
            },
        )

    @app.get("/api/notebooks/{notebook_id}/export.json")
    async def api_export_json(notebook_id: str) -> JSONResponse:
        nb = store.get_notebook(notebook_id)
        if not nb:
            raise HTTPException(status_code=404, detail="Notebook not found")
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", nb.get("arxiv_id") or nb["id"])
        payload = {
            "notebook": nb,
            "runs": store.list_runs(notebook_id),
            "events": store.list_events(notebook_id),
        }
        return JSONResponse(
            content=payload,
            headers={
                "Content-Disposition": f'attachment; filename="paper_{slug}.json"',
                "Cache-Control": "private, no-cache",
            },
        )

    @app.delete("/api/notebooks/{notebook_id}")
    async def api_delete_notebook(notebook_id: str) -> dict[str, Any]:
        await orchestrator.cancel_notebook_async(notebook_id)
        try:
            deleted = store.delete_notebook(notebook_id)
        finally:
            orchestrator.clear_deleted_flag(notebook_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Notebook not found")
        return {"deleted": True, "id": notebook_id}

    @app.post("/api/eval")
    async def api_eval(body: EvalRequest, request: Request) -> dict[str, Any]:
        nb = await orchestrator.run_notebook_sync(
            arxiv_id_or_query=body.arxiv_id_or_query,
            max_repair_attempts=body.max_repair_attempts,
            traceparent=_traceparent(request),
        )
        if nb["status"] == "failed" and nb.get("last_error"):
            err = nb["last_error"]
            raise HTTPException(status_code=int(err.get("status") or 502), detail=err)

        runs = nb.get("runs") or []
        baseline = next((r for r in runs if r["id"] == nb.get("baseline_run_id")), runs[0] if runs else None)
        return {
            "notebook_id": nb["id"],
            "arxiv_id": nb["arxiv_id"],
            "paper_title": nb["title"],
            "summary_markdown": nb["summary_markdown"],
            "equations": nb["equations"],
            "algorithm_py": nb["algorithm_py"],
            "test_algorithm_py": nb["test_algorithm_py"],
            "benchmark_py": nb["benchmark_py"],
            "tests_passed": bool(nb["tests_passed"]),
            "repair_attempts": int(nb["repair_attempts"]),
            "metrics": baseline["metrics"] if baseline else {},
            "svg_chart": baseline["svg_chart"] if baseline else "",
            "sandbox_total_ms": baseline["sandbox_total_ms"] if baseline else None,
        }

    return app


app = create_app()

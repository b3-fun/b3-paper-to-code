from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except ValueError:
        return fallback


class NotebookStore:
    """Thread-safe SQLite store (WAL + synchronous=NORMAL) for paper notebooks, runs, and SSE events."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def init(self) -> None:
        with self._lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS notebooks (
                    id TEXT PRIMARY KEY,
                    query TEXT NOT NULL,
                    arxiv_id TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    authors_json TEXT NOT NULL DEFAULT '[]',
                    published TEXT NOT NULL DEFAULT '',
                    categories_json TEXT NOT NULL DEFAULT '[]',
                    abs_url TEXT NOT NULL DEFAULT '',
                    pdf_url TEXT NOT NULL DEFAULT '',
                    abstract TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'queued',
                    summary_markdown TEXT NOT NULL DEFAULT '',
                    equations_json TEXT NOT NULL DEFAULT '[]',
                    background_json TEXT NOT NULL DEFAULT '[]',
                    algorithm_py TEXT NOT NULL DEFAULT '',
                    test_algorithm_py TEXT NOT NULL DEFAULT '',
                    benchmark_py TEXT NOT NULL DEFAULT '',
                    param_schema_json TEXT NOT NULL DEFAULT '[]',
                    default_params_json TEXT NOT NULL DEFAULT '{}',
                    tests_passed INTEGER NOT NULL DEFAULT 0,
                    repair_attempts INTEGER NOT NULL DEFAULT 0,
                    max_repair_attempts INTEGER NOT NULL DEFAULT 2,
                    baseline_run_id TEXT,
                    last_error_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL,
                    attempt INTEGER NOT NULL DEFAULT 0,
                    params_json TEXT NOT NULL DEFAULT '{}',
                    code_override INTEGER NOT NULL DEFAULT 0,
                    tests_passed INTEGER NOT NULL DEFAULT 0,
                    test_summary TEXT NOT NULL DEFAULT '',
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    series_json TEXT NOT NULL DEFAULT '[]',
                    chart_meta_json TEXT NOT NULL DEFAULT '{}',
                    diff_json TEXT NOT NULL DEFAULT '{}',
                    svg_chart TEXT NOT NULL DEFAULT '',
                    stdout TEXT NOT NULL DEFAULT '',
                    stderr TEXT NOT NULL DEFAULT '',
                    exit_code INTEGER,
                    sandbox_id TEXT NOT NULL DEFAULT '',
                    sandbox_create_ms REAL,
                    sandbox_exec_ms REAL,
                    sandbox_total_ms REAL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_runs_notebook_created
                    ON runs(notebook_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_events_notebook_seq
                    ON events(notebook_id, seq ASC);
                """
            )
            self._conn = conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                except sqlite3.Error:
                    pass
                self._conn.close()
                self._conn = None

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("NotebookStore is not initialized")
        return self._conn

    def healthcheck(self) -> bool:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return bool(row and row["ok"] == 1)

    def _row_to_notebook(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "query": row["query"],
            "arxiv_id": row["arxiv_id"],
            "title": row["title"],
            "authors": _json_loads(row["authors_json"], []),
            "published": row["published"],
            "categories": _json_loads(row["categories_json"], []),
            "abs_url": row["abs_url"],
            "pdf_url": row["pdf_url"],
            "abstract": row["abstract"],
            "status": row["status"],
            "summary_markdown": row["summary_markdown"],
            "equations": _json_loads(row["equations_json"], []),
            "background": _json_loads(row["background_json"], []),
            "algorithm_py": row["algorithm_py"],
            "test_algorithm_py": row["test_algorithm_py"],
            "benchmark_py": row["benchmark_py"],
            "param_schema": _json_loads(row["param_schema_json"], []),
            "default_params": _json_loads(row["default_params_json"], {}),
            "tests_passed": bool(row["tests_passed"]),
            "repair_attempts": int(row["repair_attempts"]),
            "max_repair_attempts": int(row["max_repair_attempts"]),
            "baseline_run_id": row["baseline_run_id"],
            "last_error": _json_loads(row["last_error_json"], None),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _row_to_run(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "notebook_id": row["notebook_id"],
            "kind": row["kind"],
            "attempt": int(row["attempt"]),
            "params": _json_loads(row["params_json"], {}),
            "code_override": bool(row["code_override"]),
            "tests_passed": bool(row["tests_passed"]),
            "test_summary": row["test_summary"],
            "metrics": _json_loads(row["metrics_json"], {}),
            "series": _json_loads(row["series_json"], []),
            "chart_meta": _json_loads(row["chart_meta_json"], {}),
            "diff": _json_loads(row["diff_json"], {}),
            "svg_chart": row["svg_chart"],
            "stdout": row["stdout"],
            "stderr": row["stderr"],
            "exit_code": row["exit_code"],
            "sandbox_id": row["sandbox_id"],
            "sandbox_create_ms": row["sandbox_create_ms"],
            "sandbox_exec_ms": row["sandbox_exec_ms"],
            "sandbox_total_ms": row["sandbox_total_ms"],
            "created_at": row["created_at"],
        }

    def create_notebook(
        self,
        *,
        notebook_id: str,
        query: str,
        max_repair_attempts: int = 2,
    ) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                INSERT INTO notebooks (id, query, title, status, max_repair_attempts, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', ?, ?, ?)
                """,
                (notebook_id, query, f"Loading {query}…", max_repair_attempts, now, now),
            )
            row = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
            assert row is not None
            return self._row_to_notebook(row)

    def update_notebook(self, notebook_id: str, **fields: Any) -> dict[str, Any] | None:
        json_map = {
            "authors": "authors_json",
            "categories": "categories_json",
            "equations": "equations_json",
            "background": "background_json",
            "param_schema": "param_schema_json",
            "default_params": "default_params_json",
            "last_error": "last_error_json",
        }
        direct_cols = {
            "arxiv_id",
            "title",
            "published",
            "abs_url",
            "pdf_url",
            "abstract",
            "status",
            "summary_markdown",
            "algorithm_py",
            "test_algorithm_py",
            "benchmark_py",
            "tests_passed",
            "repair_attempts",
            "max_repair_attempts",
            "baseline_run_id",
        }
        sets: list[str] = []
        values: list[Any] = []
        for k, v in fields.items():
            if k in json_map:
                sets.append(f"{json_map[k]} = ?")
                values.append(_json_dumps(v) if v is not None else None)
            elif k in direct_cols:
                sets.append(f"{k} = ?")
                if k == "tests_passed":
                    values.append(1 if v else 0)
                else:
                    values.append(v)
        if not sets:
            return self.get_notebook(notebook_id)
        sets.append("updated_at = ?")
        values.append(utc_now())
        values.append(notebook_id)
        with self._lock:
            conn = self._require_conn()
            conn.execute(f"UPDATE notebooks SET {', '.join(sets)} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
            return self._row_to_notebook(row) if row else None

    def get_notebook(self, notebook_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
            return self._row_to_notebook(row) if row else None

    def list_notebooks(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT n.*,
                       (SELECT COUNT(*) FROM runs r WHERE r.notebook_id = n.id) AS run_count
                FROM notebooks n
                ORDER BY n.created_at DESC
                LIMIT ?
                """,
                (max(1, min(200, limit)),),
            ).fetchall()
            items: list[dict[str, Any]] = []
            for row in rows:
                nb = self._row_to_notebook(row)
                items.append(
                    {
                        "id": nb["id"],
                        "query": nb["query"],
                        "arxiv_id": nb["arxiv_id"],
                        "title": nb["title"],
                        "authors": nb["authors"][:3],
                        "published": nb["published"],
                        "categories": nb["categories"][:3],
                        "status": nb["status"],
                        "tests_passed": nb["tests_passed"],
                        "repair_attempts": nb["repair_attempts"],
                        "run_count": int(row["run_count"]),
                        "created_at": nb["created_at"],
                        "updated_at": nb["updated_at"],
                    }
                )
            return items

    def delete_notebook(self, notebook_id: str) -> bool:
        with self._lock:
            conn = self._require_conn()
            cur = conn.execute("DELETE FROM notebooks WHERE id = ?", (notebook_id,))
            return cur.rowcount > 0

    def add_run(
        self,
        *,
        run_id: str,
        notebook_id: str,
        kind: str,
        attempt: int,
        params: dict[str, Any],
        code_override: bool,
        tests_passed: bool,
        test_summary: str,
        metrics: dict[str, Any],
        series: list[Any],
        chart_meta: dict[str, Any],
        diff: dict[str, Any],
        svg_chart: str,
        stdout: str,
        stderr: str,
        exit_code: int | None,
        sandbox_id: str,
        sandbox_create_ms: float | None,
        sandbox_exec_ms: float | None,
        sandbox_total_ms: float | None,
    ) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                INSERT INTO runs (
                    id, notebook_id, kind, attempt, params_json, code_override,
                    tests_passed, test_summary, metrics_json, series_json, chart_meta_json,
                    diff_json, svg_chart, stdout, stderr, exit_code,
                    sandbox_id, sandbox_create_ms, sandbox_exec_ms, sandbox_total_ms, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    notebook_id,
                    kind,
                    attempt,
                    _json_dumps(params),
                    1 if code_override else 0,
                    1 if tests_passed else 0,
                    test_summary,
                    _json_dumps(metrics),
                    _json_dumps(series),
                    _json_dumps(chart_meta),
                    _json_dumps(diff),
                    svg_chart,
                    stdout,
                    stderr,
                    exit_code,
                    sandbox_id,
                    sandbox_create_ms,
                    sandbox_exec_ms,
                    sandbox_total_ms,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            assert row is not None
            return self._row_to_run(row)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            return self._row_to_run(row) if row else None

    def list_runs(self, notebook_id: str) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                "SELECT * FROM runs WHERE notebook_id = ? ORDER BY created_at DESC",
                (notebook_id,),
            ).fetchall()
            return [self._row_to_run(r) for r in rows]

    def append_event(self, notebook_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            conn = self._require_conn()
            cur = conn.execute(
                """
                INSERT INTO events (notebook_id, event_type, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (notebook_id, event_type, _json_dumps(payload), now),
            )
            seq = int(cur.lastrowid or 0)
            return {
                "seq": seq,
                "notebook_id": notebook_id,
                "event_type": event_type,
                "payload": payload,
                "created_at": now,
            }

    def list_events(self, notebook_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT seq, notebook_id, event_type, payload_json, created_at
                FROM events
                WHERE notebook_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (notebook_id, after_seq),
            ).fetchall()
            return [
                {
                    "seq": int(r["seq"]),
                    "notebook_id": r["notebook_id"],
                    "event_type": r["event_type"],
                    "payload": _json_loads(r["payload_json"], {}),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

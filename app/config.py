from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str
    b3iq_model: str
    b3iq_sandbox_id: str | None
    data_dir: Path
    db_path: Path
    demo_mode: bool
    max_concurrent_runs: int


def load_settings() -> Settings:
    model = (
        os.getenv("B3IQ_MODEL")
        or os.getenv("B3OS_MODEL")
        or "b3os/default"
    ).strip()
    sandbox_id = (
        os.getenv("B3IQ_SANDBOX_ID")
        or os.getenv("B3OS_SANDBOX_ID")
        or None
    )
    data_dir = Path(os.getenv("DATA_DIR", "./data")).resolve()
    db_path = data_dir / "notebooks.db"
    demo_mode = _env_bool("DEMO_MODE", default=False)
    try:
        max_runs = max(1, min(16, int(os.getenv("MAX_CONCURRENT_RUNS", "4"))))
    except ValueError:
        max_runs = 4
    return Settings(
        app_name="b3-paper-to-code",
        b3iq_model=model,
        b3iq_sandbox_id=sandbox_id,
        data_dir=data_dir,
        db_path=db_path,
        demo_mode=demo_mode,
        max_concurrent_runs=max_runs,
    )

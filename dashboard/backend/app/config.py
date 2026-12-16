from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
DASHBOARD_DIR = BACKEND_DIR.parent
PROJECT_ROOT = DASHBOARD_DIR.parent


@dataclass(frozen=True)
class Settings:
    project_root: Path
    data_dir: Path
    frontend_dist: Path
    digest_script: Path
    powershell_executable: str = "powershell.exe"
    run_timeout_seconds: int = 600
    max_queued_runs: int = 10
    manage_process_tree: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(
            os.environ.get("DASHBOARD_DATA_DIR", DASHBOARD_DIR / "data")
        ).resolve()
        timeout = int(os.environ.get("DASHBOARD_RUN_TIMEOUT_SECONDS", "600"))
        max_queued = int(os.environ.get("DASHBOARD_MAX_QUEUED_RUNS", "10"))
        return cls(
            project_root=PROJECT_ROOT,
            data_dir=data_dir,
            frontend_dist=DASHBOARD_DIR / "frontend" / "dist",
            digest_script=PROJECT_ROOT / "scripts" / "digest.ps1",
            powershell_executable=os.environ.get(
                "DASHBOARD_POWERSHELL", "powershell.exe"
            ),
            run_timeout_seconds=max(1, timeout),
            max_queued_runs=max(1, max_queued),
        )

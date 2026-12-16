from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('queued', 'running', 'completed', 'failed', 'cancelled')
    ),
    params_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    summary TEXT NOT NULL,
    error TEXT,
    log_output TEXT NOT NULL DEFAULT '',
    exit_code INTEGER,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status);

CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    path TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_run_id ON artifacts(run_id);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _json_loads(value: str) -> dict[str, Any]:
    return json.loads(value) if value else {}


def run_from_row(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    result["params"] = _json_loads(result.pop("params_json"))
    result["result"] = _json_loads(result.pop("result_json"))
    return result


class RunCapacityExceeded(Exception):
    """Raised when the active run limit is reached inside the insert transaction."""


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def create_run(
        self,
        *,
        run_id: str,
        agent_id: str,
        action: str,
        params: dict[str, Any],
        summary: str,
        max_active_runs: int | None = None,
    ) -> dict[str, Any]:
        empty_result = {"schema_version": "1.0", "blocks": [], "metrics": []}
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if max_active_runs is not None:
                active = connection.execute(
                    "SELECT COUNT(*) FROM runs WHERE status IN ('queued', 'running')"
                ).fetchone()[0]
                if int(active) >= max_active_runs:
                    raise RunCapacityExceeded()
            connection.execute(
                """
                INSERT INTO runs (
                    id, agent_id, action, status, params_json, result_json,
                    summary, created_at
                ) VALUES (?, ?, ?, 'queued', ?, ?, ?, ?)
                """,
                (
                    run_id,
                    agent_id,
                    action,
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(empty_result, ensure_ascii=False),
                    summary,
                    utc_now(),
                ),
            )
        run = self.get_run(run_id)
        assert run is not None
        return run

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM runs WHERE id = ?", (run_id,)
            ).fetchone()
        return run_from_row(row) if row else None

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [run_from_row(row) for row in rows]

    def count_active_runs(self) -> int:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM runs WHERE status IN ('queued', 'running')"
            ).fetchone()
        return int(row["count"])

    def set_running(self, run_id: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                UPDATE runs
                SET status = 'running', started_at = ?, summary = ?, error = NULL
                WHERE id = ?
                """,
                (utc_now(), "Агент выполняет сводку", run_id),
            )

    def set_completed(
        self,
        run_id: str,
        *,
        summary: str,
        result: dict[str, Any],
        log_output: str,
        exit_code: int,
        artifact: dict[str, Any] | None = None,
    ) -> None:
        with self.connection() as connection:
            if artifact:
                connection.execute(
                    """
                    INSERT INTO artifacts (
                        id, run_id, kind, name, path, mime_type, size_bytes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        artifact["id"],
                        run_id,
                        artifact["kind"],
                        artifact["name"],
                        artifact["path"],
                        artifact["mime_type"],
                        artifact["size_bytes"],
                        utc_now(),
                    ),
                )
            connection.execute(
                """
                UPDATE runs
                SET status = 'completed', summary = ?, result_json = ?,
                    log_output = ?, exit_code = ?, error = NULL, finished_at = ?
                WHERE id = ?
                """,
                (
                    summary,
                    json.dumps(result, ensure_ascii=False),
                    log_output,
                    exit_code,
                    utc_now(),
                    run_id,
                ),
            )

    def set_failed(
        self,
        run_id: str,
        *,
        error: str,
        log_output: str = "",
        exit_code: int | None = None,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                UPDATE runs
                SET status = 'failed', summary = 'Запуск завершился с ошибкой',
                    error = ?, log_output = ?, exit_code = ?, finished_at = ?
                WHERE id = ?
                """,
                (error, log_output, exit_code, utc_now(), run_id),
            )

    def fail_interrupted_runs(self) -> int:
        with self.connection() as connection:
            cursor = connection.execute(
                """
                UPDATE runs
                SET status = 'failed', summary = 'Запуск прерван',
                    error = 'Сервер был остановлен или перезапущен во время выполнения.',
                    finished_at = ?
                WHERE status IN ('queued', 'running')
                """,
                (utc_now(),),
            )
            return cursor.rowcount

    def add_artifact(
        self,
        *,
        artifact_id: str,
        run_id: str,
        kind: str,
        name: str,
        path: str,
        mime_type: str,
        size_bytes: int,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO artifacts (
                    id, run_id, kind, name, path, mime_type, size_bytes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact_id,
                    run_id,
                    kind,
                    name,
                    path,
                    mime_type,
                    size_bytes,
                    utc_now(),
                ),
            )

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM artifacts WHERE id = ?", (artifact_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_artifacts(self, run_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM artifacts WHERE run_id = ? ORDER BY created_at", (run_id,)
            ).fetchall()
        return [dict(row) for row in rows]

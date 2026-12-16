from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest

from app.config import Settings
from app.database import Database
from app.runner import AgentRunner


class FakeProcess:
    def __init__(self, command: tuple[str, ...], returncode: int):
        self.command = command
        self.returncode = returncode
        self.pid = 12345
        self._first_call = True

    async def communicate(self) -> tuple[bytes, bytes]:
        if self._first_call and self.returncode == 0:
            reports_dir = Path(self.command[self.command.index("-ReportsDir") + 1])
            reports_dir.mkdir(parents=True, exist_ok=True)
            (reports_dir / "2026-12-15-morning.md").write_text(
                "# Тестовая сводка\n\nРезультат готов.", encoding="utf-8"
            )
        self._first_call = False
        return "Отчёт создан".encode("utf-8"), b""

    def kill(self) -> None:
        self.returncode = -1

    def terminate(self) -> None:
        self.returncode = -1


def make_settings(tmp_path: Path) -> Settings:
    script = tmp_path / "scripts" / "digest.ps1"
    script.parent.mkdir(parents=True)
    script.write_text("# test", encoding="utf-8")
    return Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        frontend_dist=tmp_path / "dist",
        digest_script=script,
        manage_process_tree=False,
    )


def create_run(database: Database) -> str:
    run_id = str(uuid.uuid4())
    database.create_run(
        run_id=run_id,
        agent_id="personal-assistant",
        action="digest",
        params={"kind": "morning"},
        summary="test",
    )
    return run_id


def test_runner_registers_report_and_result(tmp_path: Path, monkeypatch) -> None:
    settings = make_settings(tmp_path)
    database = Database(settings.data_dir / "dashboard.sqlite3")
    database.initialize()
    run_id = create_run(database)

    async def fake_subprocess(*command, **kwargs):
        return FakeProcess(command, 0)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_subprocess)
    runner = AgentRunner(database, settings)
    asyncio.run(runner._execute(run_id))

    run = database.get_run(run_id)
    assert run["status"] == "completed"
    assert run["exit_code"] == 0
    artifacts = database.list_artifacts(run_id)
    assert len(artifacts) == 1
    assert run["result"]["blocks"][0]["artifact_id"] == artifacts[0]["id"]
    report = settings.data_dir / artifacts[0]["path"]
    assert "Результат готов" in report.read_text(encoding="utf-8")


def test_runner_preserves_nonzero_exit_code(tmp_path: Path, monkeypatch) -> None:
    settings = make_settings(tmp_path)
    database = Database(settings.data_dir / "dashboard.sqlite3")
    database.initialize()
    run_id = create_run(database)

    async def fake_subprocess(*command, **kwargs):
        return FakeProcess(command, 2)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_subprocess)
    runner = AgentRunner(database, settings)
    asyncio.run(runner._execute(run_id))

    run = database.get_run(run_id)
    assert run["status"] == "failed"
    assert run["exit_code"] == 2
    assert "кодом 2" in run["error"]


def test_interrupted_runs_are_not_left_active(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    database = Database(settings.data_dir / "dashboard.sqlite3")
    database.initialize()
    run_id = create_run(database)
    database.set_running(run_id)

    assert database.fail_interrupted_runs() == 1
    run = database.get_run(run_id)
    assert run["status"] == "failed"
    assert "перезапущен" in run["error"]


def test_runner_does_not_restart_a_failed_queued_item(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    database = Database(settings.data_dir / "dashboard.sqlite3")
    database.initialize()
    run_id = create_run(database)
    database.fail_interrupted_runs()
    runner = AgentRunner(database, settings)

    asyncio.run(runner._execute(run_id))

    run = database.get_run(run_id)
    assert run["status"] == "failed"
    assert run["started_at"] is None


def test_runner_accepts_enqueue_from_http_thread(tmp_path: Path, monkeypatch) -> None:
    settings = make_settings(tmp_path)
    database = Database(settings.data_dir / "dashboard.sqlite3")
    database.initialize()

    async def fake_subprocess(*command, **kwargs):
        return FakeProcess(command, 0)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_subprocess)

    async def scenario() -> str:
        runner = AgentRunner(database, settings)
        await runner.start()
        run_id = create_run(database)
        try:
            await asyncio.to_thread(runner.enqueue, run_id)
            for _ in range(100):
                if database.get_run(run_id)["status"] == "completed":
                    return run_id
                await asyncio.sleep(0.01)
            raise AssertionError(f"Queued run was not executed: {database.get_run(run_id)}")
        finally:
            await runner.stop()

    completed_id = asyncio.run(scenario())
    assert database.get_run(completed_id)["status"] == "completed"


def test_artifact_and_completion_are_one_transaction(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    database = Database(settings.data_dir / "dashboard.sqlite3")
    database.initialize()
    run_id = create_run(database)
    artifact_id = str(uuid.uuid4())

    with pytest.raises(TypeError):
        database.set_completed(
            run_id,
            summary="must roll back",
            result={"not_serializable": object()},
            log_output="",
            exit_code=0,
            artifact={
                "id": artifact_id,
                "kind": "markdown",
                "name": "report.md",
                "path": "runs/test/report.md",
                "mime_type": "text/markdown",
                "size_bytes": 10,
            },
        )

    assert database.get_run(run_id)["status"] == "queued"
    assert database.list_artifacts(run_id) == []

from __future__ import annotations

import asyncio
import os
import uuid
from pathlib import Path
from typing import Any

from .config import Settings
from .database import Database


MAX_LOG_CHARS = 64_000
PROCESS_DRAIN_TIMEOUT_SECONDS = 5


def _decode_output(value: bytes | None) -> str:
    if not value:
        return ""
    for encoding in ("utf-8-sig", "cp866", "cp1251"):
        try:
            return value.decode(encoding)
        except UnicodeDecodeError:
            continue
    return value.decode("utf-8", errors="replace")


def _format_log(stdout: bytes | None, stderr: bytes | None) -> str:
    parts: list[str] = []
    if stdout:
        parts.append(_decode_output(stdout).strip())
    if stderr:
        parts.append("[stderr]\n" + _decode_output(stderr).strip())
    output = "\n\n".join(part for part in parts if part)
    if len(output) > MAX_LOG_CHARS:
        half = MAX_LOG_CHARS // 2
        output = output[:half] + "\n\n… журнал сокращён …\n\n" + output[-half:]
    return output


class AgentRunner:
    """Serial background runner for explicitly registered agent actions."""

    def __init__(self, database: Database, settings: Settings):
        self.database = database
        self.settings = settings
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._consumer: asyncio.Task[None] | None = None
        self._processes: set[asyncio.subprocess.Process] = set()
        self._jobs: dict[int, Any] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.database.fail_interrupted_runs()
        self._consumer = asyncio.create_task(
            self._consume(), name="dashboard-agent-runner"
        )

    async def stop(self) -> None:
        for process in list(self._processes):
            self._terminate_process_tree(process)
        if self._consumer:
            self._consumer.cancel()
            try:
                await self._consumer
            except asyncio.CancelledError:
                pass
            self._consumer = None
        self._loop = None

    def enqueue(self, run_id: str) -> None:
        if self._loop is None:
            raise RuntimeError("Исполнитель агентов не запущен.")
        self._loop.call_soon_threadsafe(self._queue.put_nowait, run_id)

    def _attach_process_job(self, process: asyncio.subprocess.Process) -> None:
        if os.name == "nt" and self.settings.manage_process_tree:
            from .windows_job import WindowsJob

            self._jobs[process.pid] = WindowsJob.for_process(process.pid)

    def _close_process_job(self, process: asyncio.subprocess.Process) -> None:
        job = self._jobs.pop(process.pid, None)
        if job:
            job.close()

    def _terminate_process_tree(self, process: asyncio.subprocess.Process) -> None:
        self._close_process_job(process)
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass

    @staticmethod
    async def _drain_process(
        process: asyncio.subprocess.Process,
    ) -> tuple[bytes | None, bytes | None]:
        try:
            return await asyncio.wait_for(
                process.communicate(), timeout=PROCESS_DRAIN_TIMEOUT_SECONDS
            )
        except TimeoutError:
            return None, "Чтение вывода процесса прервано по тайм-ауту.".encode("utf-8")

    async def _consume(self) -> None:
        while True:
            run_id = await self._queue.get()
            try:
                await self._execute(run_id)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                self.database.set_failed(
                    run_id,
                    error=f"Внутренняя ошибка исполнителя: {error}",
                )
            finally:
                self._queue.task_done()

    async def _execute(self, run_id: str) -> None:
        run = self.database.get_run(run_id)
        if not run or run["status"] != "queued":
            return
        if run["agent_id"] != "personal-assistant" or run["action"] != "digest":
            self.database.set_failed(run_id, error="Неизвестный агент или действие.")
            return

        kind = run["params"].get("kind", "morning")
        if kind not in ("morning", "evening"):
            self.database.set_failed(run_id, error="Некорректный тип сводки.")
            return

        self.database.set_running(run_id)
        run_dir = self.settings.data_dir / "runs" / run_id
        reports_dir = run_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        command = (
            self.settings.powershell_executable,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(self.settings.digest_script),
            "-Kind",
            kind,
            "-ReportsDir",
            str(reports_dir),
        )

        process: asyncio.subprocess.Process | None = None
        stdout: bytes | None = None
        stderr: bytes | None = None
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(self.settings.project_root),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._processes.add(process)
            self._attach_process_job(process)
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=self.settings.run_timeout_seconds
                )
            except TimeoutError:
                self._terminate_process_tree(process)
                stdout, stderr = await self._drain_process(process)
                self.database.set_failed(
                    run_id,
                    error=(
                        "Превышено допустимое время выполнения: "
                        f"{self.settings.run_timeout_seconds} секунд."
                    ),
                    log_output=_format_log(stdout, stderr),
                )
                return
        except asyncio.CancelledError:
            if process:
                self._terminate_process_tree(process)
                await self._drain_process(process)
            raise
        except OSError as error:
            if process:
                self._terminate_process_tree(process)
                stdout, stderr = await self._drain_process(process)
            self.database.set_failed(
                run_id,
                error=f"Не удалось запустить или изолировать PowerShell: {error}",
                log_output=_format_log(stdout, stderr),
            )
            return
        finally:
            if process:
                self._processes.discard(process)
                self._close_process_job(process)

        log_output = _format_log(stdout, stderr)
        exit_code = process.returncode if process else None
        if exit_code != 0:
            self.database.set_failed(
                run_id,
                error=f"Сценарий агента завершился с кодом {exit_code}.",
                log_output=log_output,
                exit_code=exit_code,
            )
            return

        reports = sorted(
            reports_dir.glob("*.md"), key=lambda path: path.stat().st_mtime, reverse=True
        )
        if not reports:
            self.database.set_failed(
                run_id,
                error="Сценарий завершился успешно, но Markdown-отчёт не создан.",
                log_output=log_output,
                exit_code=exit_code,
            )
            return

        report = reports[0]
        artifact_id = str(uuid.uuid4())
        relative_path = report.relative_to(self.settings.data_dir).as_posix()
        result: dict[str, Any] = {
            "schema_version": "1.0",
            "blocks": [
                {
                    "type": "markdown",
                    "title": "Сводка",
                    "artifact_id": artifact_id,
                }
            ],
            "metrics": [],
        }
        summary = "Утренняя сводка готова" if kind == "morning" else "Вечерняя сводка готова"
        self.database.set_completed(
            run_id,
            summary=summary,
            result=result,
            log_output=log_output,
            exit_code=exit_code or 0,
            artifact={
                "id": artifact_id,
                "kind": "markdown",
                "name": report.name,
                "path": relative_path,
                "mime_type": "text/markdown",
                "size_bytes": report.stat().st_size,
            },
        )

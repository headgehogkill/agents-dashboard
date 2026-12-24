from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .activities import ActivitiesService
from .config import Settings
from .database import Database, RunCapacityExceeded
from .models import ActivitiesOut, AgentOut, HealthOut, RunCreate, RunOut
from .runner import AgentRunner


VERSION = "0.6.0"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _is_loopback_origin(value: str) -> bool:
    try:
        origin = urlsplit(value)
        return (
            origin.scheme in {"http", "https"}
            and origin.hostname in LOOPBACK_HOSTS
            and origin.username is None
            and origin.password is None
            and origin.path in {"", "/"}
            and not origin.query
            and not origin.fragment
        )
    except ValueError:
        return False


def _artifact_out(artifact: dict[str, Any]) -> dict[str, Any]:
    artifact_id = artifact["id"]
    return {
        "id": artifact_id,
        "run_id": artifact["run_id"],
        "kind": artifact["kind"],
        "name": artifact["name"],
        "mime_type": artifact["mime_type"],
        "size_bytes": artifact["size_bytes"],
        "created_at": artifact["created_at"],
        "content_url": f"/api/artifacts/{artifact_id}/content",
        "download_url": f"/api/artifacts/{artifact_id}/download",
    }


def _run_out(
    database: Database, run: dict[str, Any], *, include_details: bool = True
) -> dict[str, Any]:
    result = dict(run)
    result["artifacts"] = (
        [_artifact_out(item) for item in database.list_artifacts(run["id"])]
        if include_details
        else []
    )
    if not include_details:
        result["log_output"] = ""
        result["result"] = {"schema_version": "1.0", "blocks": [], "metrics": []}
    return result


def create_app(
    settings: Settings | None = None,
    runner: Any | None = None,
    activities_service: Any | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.data_dir / "dashboard.sqlite3")
    agent_runner = runner or AgentRunner(database, settings)
    activities = activities_service or ActivitiesService(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        database.initialize()
        await agent_runner.start()
        try:
            yield
        finally:
            await agent_runner.stop()

    app = FastAPI(
        title="Пульт агентов",
        description="Локальная панель запуска агентов и просмотра результатов.",
        version=VERSION,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.runner = agent_runner
    app.state.activities = activities

    @app.middleware("http")
    async def protect_local_writes(request: Request, call_next: Any) -> Any:
        if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/"):
            fetch_site = request.headers.get("sec-fetch-site", "").lower()
            origin = request.headers.get("origin")
            cross_site = fetch_site not in {"", "none", "same-origin"}
            invalid_origin = origin is not None and not _is_loopback_origin(origin)
            if cross_site or invalid_origin:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Запрос из внешнего источника запрещён."},
                )
        return await call_next(request)

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "[::1]"],
    )

    @app.get("/api/health", response_model=HealthOut, tags=["system"])
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": VERSION,
            "agent_script_available": settings.digest_script.is_file(),
        }

    @app.get("/api/activities/today", response_model=ActivitiesOut, tags=["activities"])
    def activities_today() -> dict[str, Any]:
        try:
            return activities.get_today()
        except Exception as error:
            raise HTTPException(
                status_code=503,
                detail=f"Сервис активностей временно недоступен: {type(error).__name__}",
            ) from None

    @app.get("/api/agents", response_model=list[AgentOut], tags=["agents"])
    def list_agents() -> list[dict[str, Any]]:
        return [
            {
                "id": "personal-assistant",
                "name": "Личный ассистент",
                "description": "Формирует утренние и вечерние сводки рабочего пространства.",
                "version": "1.0",
                "available": settings.digest_script.is_file(),
                "actions": [
                    {
                        "id": "digest",
                        "title": "Сформировать сводку",
                        "description": (
                            "Запускает scripts/digest.ps1. Изменяет только локальные "
                            "файлы отчётов; не изменяет Todoist и календари."
                        ),
                        "params": {"kind": ["morning", "evening"]},
                    }
                ],
            }
        ]

    @app.get("/api/runs", response_model=list[RunOut], tags=["runs"])
    def list_runs(
        limit: int = Query(default=50, ge=1, le=100),
    ) -> list[dict[str, Any]]:
        return [
            _run_out(database, run, include_details=False)
            for run in database.list_runs(limit)
        ]

    @app.post("/api/runs", response_model=RunOut, status_code=202, tags=["runs"])
    def create_run(payload: RunCreate) -> dict[str, Any]:
        if not settings.digest_script.is_file():
            raise HTTPException(status_code=503, detail="Сценарий агента не найден.")
        kind_title = "утренней" if payload.params.kind == "morning" else "вечерней"
        try:
            run = database.create_run(
                run_id=str(uuid.uuid4()),
                agent_id=payload.agent_id,
                action=payload.action,
                params=payload.params.model_dump(),
                summary=f"Ожидается запуск {kind_title} сводки",
                max_active_runs=settings.max_queued_runs,
            )
        except RunCapacityExceeded:
            raise HTTPException(
                status_code=429,
                detail="Очередь заполнена. Дождитесь завершения текущих запусков.",
            ) from None
        agent_runner.enqueue(run["id"])
        return _run_out(database, run)

    @app.get("/api/runs/{run_id}", response_model=RunOut, tags=["runs"])
    def get_run(run_id: str) -> dict[str, Any]:
        run = database.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Запуск не найден.")
        return _run_out(database, run)

    def resolve_artifact(artifact_id: str) -> tuple[dict[str, Any], Path]:
        artifact = database.get_artifact(artifact_id)
        if not artifact:
            raise HTTPException(status_code=404, detail="Файл не найден.")
        data_root = settings.data_dir.resolve()
        path = (data_root / artifact["path"]).resolve()
        if not path.is_relative_to(data_root) or not path.is_file():
            raise HTTPException(status_code=404, detail="Файл недоступен.")
        return artifact, path

    @app.get("/api/artifacts/{artifact_id}/content", tags=["artifacts"])
    def artifact_content(artifact_id: str) -> Any:
        artifact, path = resolve_artifact(artifact_id)
        if artifact["kind"] == "markdown":
            return PlainTextResponse(
                path.read_text(encoding="utf-8-sig"),
                media_type="text/markdown",
            )
        if artifact["mime_type"].startswith("image/"):
            return FileResponse(path, media_type=artifact["mime_type"])
        raise HTTPException(
            status_code=415,
            detail="Этот тип файла доступен только для скачивания.",
        )

    @app.get("/api/artifacts/{artifact_id}/download", tags=["artifacts"])
    def download_artifact(artifact_id: str) -> FileResponse:
        artifact, path = resolve_artifact(artifact_id)
        return FileResponse(
            path,
            media_type=artifact["mime_type"],
            filename=artifact["name"],
        )

    assets_dir = settings.frontend_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str) -> Any:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API-метод не найден.")
        index_path = settings.frontend_dist / "index.html"
        if not index_path.is_file():
            return HTMLResponse(
                """
                <!doctype html><html lang="ru"><meta charset="utf-8">
                <title>Пульт агентов</title>
                <body style="font-family: sans-serif; max-width: 720px; margin: 64px auto">
                <h1>Backend запущен</h1>
                <p>Интерфейс ещё не собран. Выполните
                <code>npm.cmd --prefix frontend ci</code> и
                <code>npm.cmd --prefix frontend run build</code> в каталоге dashboard,
                затем перезапустите сервер.</p>
                <p><a href="/docs">Документация API</a></p></body></html>
                """,
                status_code=503,
            )
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    return app


app = create_app()

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class FakeRunner:
    def __init__(self) -> None:
        self.enqueued: list[str] = []
        self.started = False

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.started = False

    def enqueue(self, run_id: str) -> None:
        self.enqueued.append(run_id)


class FakeActivities:
    def get_today(self) -> dict:
        return {
            "date": "2026-12-16",
            "timezone": "Europe/Moscow",
            "generated_at": "2026-12-16T08:00:00+00:00",
            "calendar": {
                "status": "ok",
                "calendars": [
                    {
                        "calendar": 1,
                        "name": "Test calendar",
                        "type": "caldav",
                        "status": "ok",
                        "events_count": 1,
                        "error": None,
                    }
                ],
                "events": [
                    {
                        "uid": "event-1",
                        "calendar": "Test calendar",
                        "summary": "Lesson",
                        "date": "2026-12-16",
                        "start": "17:00",
                        "end": "17:50",
                        "end_date": "2026-12-16",
                        "all_day": False,
                        "location": "Online",
                        "description": "Description",
                        "repeated": True,
                        "attendees_count": 0,
                    }
                ],
            },
            "todoist": {
                "status": "ok",
                "tasks_count": 1,
                "tasks": [
                    {
                        "id": "task-1",
                        "content": "Task",
                        "description": "",
                        "project": "Family",
                        "priority": "p2",
                        "labels": ["family"],
                        "due": "2026-12-16",
                        "due_time": None,
                        "url": "https://app.todoist.com/app/task/task-1",
                    }
                ],
                "error": None,
            },
            "jira": {
                "status": "ok",
                "project_name": "Разработка",
                "project_key": "TSA",
                "total": 13,
                "done": 7,
                "open": 6,
                "url": "https://example.atlassian.net/browse/TSA",
                "error": None,
            },
        }


@pytest.fixture()
def client(tmp_path: Path):
    script = tmp_path / "scripts" / "digest.ps1"
    script.parent.mkdir(parents=True)
    script.write_text("# test", encoding="utf-8")
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        frontend_dist=tmp_path / "dist",
        digest_script=script,
        max_queued_runs=1,
    )
    runner = FakeRunner()
    app = create_app(settings, runner=runner, activities_service=FakeActivities())
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        test_client.app.state.fake_runner = runner
        yield test_client


def test_health_and_agents(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["agent_script_available"] is True

    agents = client.get("/api/agents").json()
    assert agents[0]["id"] == "personal-assistant"
    assert agents[0]["actions"][0]["id"] == "digest"


def test_activities_returns_calendar_and_todoist(client: TestClient) -> None:
    response = client.get("/api/activities/today")
    assert response.status_code == 200
    payload = response.json()
    assert payload["date"] == "2026-12-16"
    assert payload["calendar"]["events"][0]["summary"] == "Lesson"
    assert payload["todoist"]["tasks"][0]["content"] == "Task"
    assert payload["jira"]["project_name"] == "Разработка"
    assert (payload["jira"]["total"], payload["jira"]["done"], payload["jira"]["open"]) == (
        13,
        7,
        6,
    )
    assert "token" not in response.text.lower()
    assert "password" not in response.text.lower()


def test_create_and_read_run(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={
            "agent_id": "personal-assistant",
            "action": "digest",
            "params": {"kind": "evening"},
        },
    )
    assert response.status_code == 202
    created = response.json()
    assert created["status"] == "queued"
    assert created["params"] == {"kind": "evening"}
    assert client.app.state.fake_runner.enqueued == [created["id"]]

    listed = client.get("/api/runs").json()
    assert len(listed) == 1
    assert listed[0]["result"]["blocks"] == []

    detailed = client.get(f"/api/runs/{created['id']}").json()
    assert detailed["id"] == created["id"]
    assert detailed["result"]["schema_version"] == "1.0"


def test_run_input_is_allowlisted(client: TestClient) -> None:
    unknown_agent = client.post(
        "/api/runs", json={"agent_id": "unknown", "action": "digest", "params": {}}
    )
    assert unknown_agent.status_code == 422

    arbitrary_parameter = client.post(
        "/api/runs",
        json={
            "agent_id": "personal-assistant",
            "action": "digest",
            "params": {"kind": "morning", "command": "not-allowed"},
        },
    )
    assert arbitrary_parameter.status_code == 422


def test_queue_capacity_is_checked_atomically(client: TestClient) -> None:
    payload = {
        "agent_id": "personal-assistant",
        "action": "digest",
        "params": {"kind": "morning"},
    }
    assert client.post("/api/runs", json=payload).status_code == 202
    assert client.post("/api/runs", json=payload).status_code == 429
    assert len(client.get("/api/runs").json()) == 1


def test_untrusted_host_is_rejected(client: TestClient) -> None:
    response = client.get("/api/runs", headers={"host": "evil.example"})
    assert response.status_code == 400


def test_external_origin_cannot_create_runs(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={"agent_id": "personal-assistant", "action": "digest", "params": {}},
        headers={"origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert client.get("/api/runs").json() == []


def test_cross_site_browser_request_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={"agent_id": "personal-assistant", "action": "digest", "params": {}},
        headers={"sec-fetch-site": "cross-site"},
    )
    assert response.status_code == 403


def test_loopback_origin_can_create_runs(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={"agent_id": "personal-assistant", "action": "digest", "params": {}},
        headers={"origin": "http://127.0.0.1:5173", "sec-fetch-site": "same-origin"},
    )
    assert response.status_code == 202


def test_missing_run_returns_404(client: TestClient) -> None:
    response = client.get(f"/api/runs/{uuid.uuid4()}")
    assert response.status_code == 404


def test_markdown_artifact_content_and_download(client: TestClient) -> None:
    database = client.app.state.database
    run = database.create_run(
        run_id=str(uuid.uuid4()),
        agent_id="personal-assistant",
        action="digest",
        params={"kind": "morning"},
        summary="test",
    )
    reports = client.app.state.settings.data_dir / "runs" / run["id"] / "reports"
    reports.mkdir(parents=True)
    report = reports / "report.md"
    report.write_text("# Сводка\n\nВсё готово.", encoding="utf-8")
    artifact_id = str(uuid.uuid4())
    database.add_artifact(
        artifact_id=artifact_id,
        run_id=run["id"],
        kind="markdown",
        name="report.md",
        path=report.relative_to(client.app.state.settings.data_dir).as_posix(),
        mime_type="text/markdown",
        size_bytes=report.stat().st_size,
    )

    content = client.get(f"/api/artifacts/{artifact_id}/content")
    assert content.status_code == 200
    assert "Всё готово" in content.text
    assert content.headers["content-type"].startswith("text/markdown")

    download = client.get(f"/api/artifacts/{artifact_id}/download")
    assert download.status_code == 200
    assert "attachment" in download.headers["content-disposition"]


def test_artifact_path_cannot_escape_data_directory(client: TestClient) -> None:
    settings = client.app.state.settings
    database = client.app.state.database
    run = database.create_run(
        run_id=str(uuid.uuid4()),
        agent_id="personal-assistant",
        action="digest",
        params={"kind": "morning"},
        summary="test",
    )
    outside = settings.project_root / "outside.md"
    outside.write_text("secret", encoding="utf-8")
    artifact_id = str(uuid.uuid4())
    database.add_artifact(
        artifact_id=artifact_id,
        run_id=run["id"],
        kind="markdown",
        name="outside.md",
        path="../outside.md",
        mime_type="text/markdown",
        size_bytes=6,
    )

    response = client.get(f"/api/artifacts/{artifact_id}/content")
    assert response.status_code == 404

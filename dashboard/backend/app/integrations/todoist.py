from __future__ import annotations

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx


TODOIST_BASE_URL = "https://api.todoist.com/api/v1"
PRIORITY_LABELS = {4: "p1", 3: "p2", 2: "p3", 1: "p4"}


class TodoistClient:
    def __init__(
        self,
        config: dict[str, str],
        timezone_info: ZoneInfo,
        timeout: int = 20,
        transport: httpx.BaseTransport | None = None,
    ):
        self.token = config.get("TODOIST_API_TOKEN", "")
        self.timezone = timezone_info
        self.timeout = timeout
        self.transport = transport

    def get_tasks(self, day: date) -> dict[str, Any]:
        if not self.token:
            return {
                "status": "not_configured",
                "tasks_count": 0,
                "tasks": [],
                "error": None,
            }
        try:
            with httpx.Client(
                base_url=TODOIST_BASE_URL,
                timeout=self.timeout,
                follow_redirects=False,
                headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
                transport=self.transport,
            ) as client:
                projects = self._paged(client, "/projects")
                tasks = self._paged(client, "/tasks")
        except httpx.HTTPStatusError as error:
            return {
                "status": "error",
                "tasks_count": 0,
                "tasks": [],
                "error": f"Todoist HTTP {error.response.status_code}",
            }
        except httpx.RequestError as error:
            return {
                "status": "error",
                "tasks_count": 0,
                "tasks": [],
                "error": f"Ошибка соединения с Todoist: {type(error).__name__}",
            }

        project_names = {
            str(project.get("id", "")): str(project.get("name", ""))
            for project in projects
        }
        result: list[dict[str, Any]] = []
        for task in tasks:
            due = task.get("due") or {}
            due_value = str(due.get("date", ""))
            if due_value[:10] != day.isoformat():
                continue
            priority = PRIORITY_LABELS.get(int(task.get("priority", 1)), "p4")
            task_id = str(task.get("id", ""))
            result.append(
                {
                    "id": task_id,
                    "content": str(task.get("content", "")),
                    "description": str(task.get("description", ""))[:10_000],
                    "project": project_names.get(str(task.get("project_id", "")), "Без проекта"),
                    "priority": priority,
                    "labels": [str(label) for label in task.get("labels", [])],
                    "due": due_value,
                    "due_time": self._due_time(due_value),
                    "url": f"https://app.todoist.com/app/task/{task_id}",
                }
            )
        result.sort(
            key=lambda item: (
                item["due_time"] is not None,
                item["due_time"] or "",
                item["priority"],
                item["content"].lower(),
            )
        )
        return {
            "status": "ok",
            "tasks_count": len(result),
            "tasks": result,
            "error": None,
        }

    @staticmethod
    def _paged(client: httpx.Client, path: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {"limit": 200}
            if cursor:
                params["cursor"] = cursor
            response = client.get(path, params=params)
            response.raise_for_status()
            payload = response.json()
            bucket = payload.get("results") or payload.get("items") or []
            items.extend(item for item in bucket if isinstance(item, dict))
            cursor = payload.get("next_cursor")
            if not cursor:
                return items

    def _due_time(self, due_value: str) -> str | None:
        if "T" not in due_value:
            return None
        try:
            parsed = datetime.fromisoformat(due_value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=self.timezone)
        return parsed.astimezone(self.timezone).strftime("%H:%M")

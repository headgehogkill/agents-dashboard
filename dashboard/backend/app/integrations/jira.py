from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx


class JiraClient:
    def __init__(
        self,
        config: dict[str, str],
        timeout: int = 20,
        transport: httpx.BaseTransport | None = None,
    ):
        self.url = config.get("JIRA_URL", "")
        self.email = config.get("JIRA_EMAIL", "")
        self.token = config.get("JIRA_API_TOKEN", "")
        self.project_key = config.get("JIRA_PROJECT_KEY", "")
        self.timeout = timeout
        self.transport = transport

    def get_summary(self) -> dict[str, Any]:
        if not (self.url and self.email and self.token and self.project_key):
            return self._result("not_configured", error="Jira не настроена")

        parts = urlsplit(self.url)
        if not parts.scheme or not parts.netloc:
            return self._result("error", error="Некорректный адрес Jira")

        base_url = f"{parts.scheme}://{parts.netloc}"
        project_key = self.project_key
        browse_url = f"{base_url}/browse/{project_key}"
        try:
            with httpx.Client(
                base_url=base_url,
                timeout=self.timeout,
                follow_redirects=False,
                transport=self.transport,
                auth=(self.email, self.token),
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            ) as client:
                response = client.get(f"/rest/api/3/project/{project_key}")
                response.raise_for_status()
                project = response.json()
                total = self._count(client, f"project = {project_key}")
                done = self._count(
                    client, f"project = {project_key} AND statusCategory = Done"
                )
        except httpx.HTTPStatusError as error:
            return self._result(
                "error", error=f"Jira HTTP {error.response.status_code}"
            )
        except httpx.RequestError as error:
            return self._result(
                "error",
                error=f"Ошибка соединения с Jira: {type(error).__name__}",
            )

        total = max(total, 0)
        done = min(max(done, 0), total)
        return self._result(
            "ok",
            project_name=str(project.get("name") or project_key),
            project_key=str(project.get("key") or project_key),
            total=total,
            done=done,
            open=total - done,
            url=browse_url,
        )

    def _count(self, client: httpx.Client, jql: str) -> int:
        response = client.post(
            "/rest/api/3/search/approximate-count", json={"jql": jql}
        )
        if response.status_code == 200:
            payload = response.json()
            if isinstance(payload, dict) and "count" in payload:
                return int(payload["count"])
        if response.status_code in (400, 404, 405, 410, 501):
            return self._count_by_search(client, jql)
        response.raise_for_status()
        return 0

    def _count_by_search(self, client: httpx.Client, jql: str) -> int:
        counted = 0
        token: str | None = None
        for _ in range(50):
            params: dict[str, Any] = {
                "jql": jql,
                "maxResults": 100,
                "fields": "statusCategory",
            }
            if token:
                params["nextPageToken"] = token
            response = client.get("/rest/api/3/search/jql", params=params)
            response.raise_for_status()
            payload = response.json()
            issues = payload.get("issues") or []
            counted += len(issues)
            token = payload.get("nextPageToken")
            if payload.get("isLast") or not token or not issues:
                return counted
        return counted

    @staticmethod
    def _result(
        status: str,
        *,
        project_name: str = "",
        project_key: str = "",
        total: int = 0,
        done: int = 0,
        open: int = 0,
        url: str = "",
        error: str | None = None,
    ) -> dict[str, Any]:
        return {
            "status": status,
            "project_name": project_name,
            "project_key": project_key,
            "total": total,
            "done": done,
            "open": open,
            "url": url,
            "error": error,
        }

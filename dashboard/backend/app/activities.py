from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .config import Settings
from .integrations.jira import JiraClient
from .integrations.todoist import TodoistClient
from .integrations.yandex_calendar import YandexCalendarClient
from .local_config import read_local_config, timezone_from_config


class ActivitiesService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def get_today(self) -> dict[str, Any]:
        config = read_local_config(self.settings.project_root)
        timezone_name, timezone_info = timezone_from_config(config)
        day = datetime.now(timezone_info).date()
        calendar = YandexCalendarClient(config, timezone_info).get_events(day)
        todoist = TodoistClient(config, timezone_info).get_tasks(day)
        jira = JiraClient(config).get_summary()
        return {
            "date": day.isoformat(),
            "timezone": timezone_name,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "calendar": calendar,
            "todoist": todoist,
            "jira": jira,
        }

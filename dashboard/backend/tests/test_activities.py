from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.integrations.jira import JiraClient
from app.integrations.todoist import TodoistClient
from app.integrations.yandex_calendar import expand_calendar_events


MOSCOW = ZoneInfo("Europe/Moscow")
CALENDAR_FIXTURE = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:english
DTSTART;TZID=Europe/Moscow:20260831T181500
DTEND;TZID=Europe/Moscow:20260831T191500
RRULE:FREQ=WEEKLY;BYDAY=MO,WE;INTERVAL=1
SUMMARY:English
END:VEVENT
BEGIN:VEVENT
UID:football
DTSTART;TZID=Europe/Moscow:20260831T160000
DTEND;TZID=Europe/Moscow:20260831T170000
RRULE:FREQ=WEEKLY;BYDAY=MO,WE;INTERVAL=1
EXDATE;TZID=Europe/Moscow:20261214T160000
SUMMARY:Football
END:VEVENT
BEGIN:VEVENT
UID:programming
DTSTART;TZID=Europe/Moscow:20261216T170000
DTEND;TZID=Europe/Moscow:20261216T175000
SUMMARY:Programming
DESCRIPTION:Personal lesson
END:VEVENT
END:VCALENDAR
"""


def test_recurring_events_and_explicit_instance_are_expanded() -> None:
    events = expand_calendar_events(
        [CALENDAR_FIXTURE],
        "Test calendar",
        datetime(2026, 12, 16, 0, 0, tzinfo=MOSCOW),
        datetime(2026, 12, 17, 0, 0, tzinfo=MOSCOW),
    )

    assert {event["summary"] for event in events} == {
        "English",
        "Football",
        "Programming",
    }
    assert all(event["date"] == "2026-12-16" for event in events)
    assert {event["start"] for event in events} == {"16:00", "17:00", "18:15"}
    programming = next(event for event in events if event["summary"] == "Programming")
    assert programming["description"] == "Personal lesson"


def test_recurrence_exception_is_respected() -> None:
    events = expand_calendar_events(
        [CALENDAR_FIXTURE],
        "Test calendar",
        datetime(2026, 12, 14, 0, 0, tzinfo=MOSCOW),
        datetime(2026, 12, 15, 0, 0, tzinfo=MOSCOW),
    )

    assert [event["summary"] for event in events] == ["English"]


def test_todoist_filters_and_maps_tasks_for_today() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/projects":
            return httpx.Response(
                200,
                json={"results": [{"id": "project-1", "name": "Family"}]},
            )
        if request.url.path == "/api/v1/tasks":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "task-1",
                            "content": "Today task",
                            "description": "Details",
                            "project_id": "project-1",
                            "priority": 4,
                            "labels": ["family"],
                            "due": {"date": "2026-12-16T14:00:00Z"},
                        },
                        {
                            "id": "task-2",
                            "content": "Tomorrow task",
                            "project_id": "project-1",
                            "priority": 1,
                            "due": {"date": "2026-12-17"},
                        },
                    ]
                },
            )
        return httpx.Response(404)

    client = TodoistClient(
        {"TODOIST_API_TOKEN": "test-token"},
        MOSCOW,
        transport=httpx.MockTransport(handler),
    )
    result = client.get_tasks(datetime(2026, 12, 16).date())

    assert result["status"] == "ok"
    assert result["tasks_count"] == 1
    task = result["tasks"][0]
    assert task["content"] == "Today task"
    assert task["project"] == "Family"
    assert task["priority"] == "p1"
    assert task["due_time"] == "17:00"
    assert task["url"].endswith("task-1")


JIRA_CONFIG = {
    "JIRA_URL": "https://example.atlassian.net/jira/your-work",
    "JIRA_EMAIL": "user@example.com",
    "JIRA_API_TOKEN": "test-token",
    "JIRA_PROJECT_KEY": "TSA",
}


def test_jira_summary_counts_done_and_open() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/rest/api/3/project/TSA":
            return httpx.Response(200, json={"key": "TSA", "name": "Разработка"})
        if request.url.path == "/rest/api/3/search/approximate-count":
            jql = request.content.decode("utf-8")
            if "statusCategory = Done" in jql:
                return httpx.Response(200, json={"count": 7})
            return httpx.Response(200, json={"count": 13})
        return httpx.Response(404)

    result = JiraClient(JIRA_CONFIG, transport=httpx.MockTransport(handler)).get_summary()

    assert result["status"] == "ok"
    assert result["project_name"] == "Разработка"
    assert result["project_key"] == "TSA"
    assert (result["total"], result["done"], result["open"]) == (13, 7, 6)
    assert result["url"] == "https://example.atlassian.net/browse/TSA"
    assert result["error"] is None


def test_jira_counts_fall_back_to_search_api() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/rest/api/3/project/TSA":
            return httpx.Response(200, json={"key": "TSA", "name": "Разработка"})
        if request.url.path == "/rest/api/3/search/approximate-count":
            return httpx.Response(404)
        if request.url.path == "/rest/api/3/search/jql":
            jql = request.url.params.get("jql", "")
            if "statusCategory = Done" in jql:
                return httpx.Response(200, json={"issues": [{"id": "1"}], "isLast": True})
            return httpx.Response(
                200,
                json={
                    "issues": [{"id": "1"}, {"id": "2"}, {"id": "3"}],
                    "isLast": True,
                },
            )
        return httpx.Response(404)

    result = JiraClient(JIRA_CONFIG, transport=httpx.MockTransport(handler)).get_summary()

    assert result["status"] == "ok"
    assert (result["total"], result["done"], result["open"]) == (3, 1, 2)


def test_jira_reports_http_error_without_details() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"errorMessages": ["unauthorized"]})

    result = JiraClient(JIRA_CONFIG, transport=httpx.MockTransport(handler)).get_summary()

    assert result["status"] == "error"
    assert result["error"] == "Jira HTTP 401"
    assert result["total"] == 0


def test_jira_is_not_configured_without_credentials() -> None:
    result = JiraClient({"JIRA_PROJECT_KEY": "TSA"}).get_summary()

    assert result["status"] == "not_configured"
    assert result["project_name"] == ""

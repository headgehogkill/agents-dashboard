from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events


PROPFIND_BODY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:propfind xmlns:d="DAV:"><d:prop><d:displayname/>'
    '<d:resourcetype/></d:prop></d:propfind>'
)


def expand_calendar_events(
    calendar_texts: list[str],
    source: str,
    day_start: datetime,
    day_end: datetime,
) -> list[dict[str, Any]]:
    combined = icalendar.Calendar()
    combined.add("PRODID", "-//Agents Dashboard//Calendar Reader//EN")
    combined.add("VERSION", "2.0")
    for text in calendar_texts:
        parsed = icalendar.Calendar.from_ical(text)
        for component in parsed.walk("VEVENT"):
            combined.add_component(component)

    expanded = recurring_ical_events.of(
        combined, keep_recurrence_attributes=True
    ).between(day_start, day_end)
    events: list[dict[str, Any]] = []
    for component in expanded:
        if str(component.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start = component.decoded("DTSTART", None)
        end = component.decoded("DTEND", None)
        if start is None:
            continue
        all_day = not isinstance(start, datetime)
        if all_day:
            local_start = datetime.combine(start, time.min, tzinfo=day_start.tzinfo)
            local_end = (
                datetime.combine(end, time.min, tzinfo=day_start.tzinfo)
                if end
                else local_start + timedelta(days=1)
            )
        else:
            if start.tzinfo is None:
                start = start.replace(tzinfo=day_start.tzinfo)
            local_start = start.astimezone(day_start.tzinfo)
            if end:
                if end.tzinfo is None:
                    end = end.replace(tzinfo=day_start.tzinfo)
                local_end = end.astimezone(day_start.tzinfo)
            else:
                local_end = local_start

        attendees = component.get("ATTENDEE", [])
        if attendees and not isinstance(attendees, list):
            attendees = [attendees]
        events.append(
            {
                "uid": str(component.get("UID", "")),
                "calendar": source,
                "summary": str(component.get("SUMMARY", "(без названия)")),
                "date": local_start.strftime("%Y-%m-%d"),
                "start": None if all_day else local_start.strftime("%H:%M"),
                "end": None if all_day else local_end.strftime("%H:%M"),
                "end_date": local_end.strftime("%Y-%m-%d"),
                "all_day": all_day,
                "location": str(component.get("LOCATION", "")),
                "description": str(component.get("DESCRIPTION", ""))[:10_000],
                "repeated": bool(component.get("RRULE") or component.get("RECURRENCE-ID")),
                "attendees_count": len(attendees),
            }
        )
    return events


class YandexCalendarClient:
    def __init__(self, config: dict[str, str], timezone_info: ZoneInfo, timeout: int = 20):
        self.config = config
        self.timezone = timezone_info
        self.timeout = timeout

    def get_events(self, day: date) -> dict[str, Any]:
        urls = [
            item.strip()
            for item in self.config.get("YANDEX_CALENDAR_URLS", "").split(",")
            if item.strip()
        ]
        if not urls:
            return {"status": "not_configured", "calendars": [], "events": []}

        day_start = datetime.combine(day, time.min, tzinfo=self.timezone)
        day_end = day_start + timedelta(days=1)
        login = self.config.get("YANDEX_CALENDAR_LOGIN") or self.config.get(
            "YANDEX_MAIL_LOGIN", ""
        )
        password = self.config.get("YANDEX_CALENDAR_APP_PASSWORD", "")
        sources: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []

        with httpx.Client(
            timeout=self.timeout,
            follow_redirects=False,
            headers={"Accept": "*/*", "User-Agent": "agents-dashboard/0.2"},
        ) as client:
            for index, original_url in enumerate(urls, 1):
                url = (
                    "https://" + original_url[len("webcal://") :]
                    if original_url.lower().startswith("webcal://")
                    else original_url
                )
                parts = urlsplit(url)
                is_caldav = "caldav" in (parts.hostname or "").lower() or parts.path.lower().startswith(
                    "/calendars/"
                )
                source: dict[str, Any] = {
                    "calendar": index,
                    "name": f"CalDAV {index}" if is_caldav else f"ICS {index}",
                    "type": "caldav" if is_caldav else "ics",
                    "status": "error",
                    "events_count": 0,
                    "error": None,
                }
                try:
                    if parts.scheme != "https" or not parts.hostname:
                        raise ValueError("invalid_calendar_url")
                    if is_caldav:
                        if not (parts.hostname == "yandex.ru" or parts.hostname.endswith(".yandex.ru")):
                            raise ValueError("unsupported_caldav_host")
                        if not login or not password:
                            raise ValueError("calendar_credentials_missing")
                        source_events = self._read_caldav(
                            client, url, login, password, source, day_start, day_end
                        )
                    else:
                        source_events = self._read_ics(
                            client, url, login, password, source, day_start, day_end
                        )
                    events.extend(source_events)
                    source["events_count"] = len(source_events)
                    source["status"] = "ok"
                except ValueError as error:
                    source["error"] = self._value_error_message(str(error))
                except httpx.HTTPStatusError as error:
                    source["error"] = f"HTTP {error.response.status_code} при чтении календаря"
                except (httpx.RequestError, ET.ParseError) as error:
                    source["error"] = f"Ошибка соединения или формата: {type(error).__name__}"
                except Exception as error:
                    source["error"] = f"Ошибка обработки календаря: {type(error).__name__}"
                sources.append(source)

        unique: dict[tuple, dict[str, Any]] = {}
        for event in events:
            key = (
                event["calendar"],
                event["uid"],
                event["date"],
                event["start"],
                event["summary"],
            )
            unique[key] = event
        events = list(unique.values())
        events.sort(
            key=lambda item: (
                item["date"],
                not item["all_day"],
                item["start"] or "",
                item["summary"],
            )
        )
        successful = sum(1 for source in sources if source["status"] == "ok")
        if successful == len(sources):
            status = "ok"
        elif successful:
            status = "partial"
        else:
            status = "error"
        return {"status": status, "calendars": sources, "events": events}

    def _read_caldav(
        self,
        client: httpx.Client,
        url: str,
        login: str,
        password: str,
        source: dict[str, Any],
        day_start: datetime,
        day_end: datetime,
    ) -> list[dict[str, Any]]:
        auth = (login, password)
        info = client.request(
            "PROPFIND",
            url,
            auth=auth,
            content=PROPFIND_BODY.encode("utf-8"),
            headers={"Depth": "0", "Content-Type": "application/xml; charset=utf-8"},
        )
        info.raise_for_status()
        if info.status_code == 207:
            root = ET.fromstring(info.content)
            names = [
                (node.text or "").strip()
                for node in root.iter()
                if node.tag.endswith("displayname") and (node.text or "").strip()
            ]
            if names:
                source["name"] = names[0]

        start_utc = day_start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        end_utc = day_end.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        query = f'''<?xml version="1.0" encoding="utf-8"?>
<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
<d:prop><c:calendar-data/></d:prop>
<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">
<c:time-range start="{start_utc}" end="{end_utc}"/>
</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>'''
        response = client.request(
            "REPORT",
            url,
            auth=auth,
            content=query.encode("utf-8"),
            headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"},
        )
        response.raise_for_status()
        if response.status_code != 207:
            raise ValueError("unexpected_caldav_status")
        root = ET.fromstring(response.content)
        texts = [
            node.text or ""
            for node in root.iter()
            if node.tag.endswith("calendar-data")
        ]
        return expand_calendar_events(texts, source["name"], day_start, day_end)

    def _read_ics(
        self,
        client: httpx.Client,
        url: str,
        login: str,
        password: str,
        source: dict[str, Any],
        day_start: datetime,
        day_end: datetime,
    ) -> list[dict[str, Any]]:
        response = client.get(url)
        hostname = urlsplit(url).hostname or ""
        if response.status_code in (401, 403) and hostname.endswith(".yandex.ru") and login and password:
            response = client.get(url, auth=(login, password))
        response.raise_for_status()
        text = response.content.decode("utf-8-sig", errors="replace")
        return expand_calendar_events([text], source["name"], day_start, day_end)

    @staticmethod
    def _value_error_message(error: str) -> str:
        messages = {
            "invalid_calendar_url": "Некорректный HTTPS-адрес календаря",
            "unsupported_caldav_host": "CalDAV-хост не относится к Яндексу",
            "calendar_credentials_missing": "Не заданы логин или пароль приложения календаря",
            "unexpected_caldav_status": "Неожиданный ответ CalDAV",
        }
        return messages.get(error, "Ошибка конфигурации календаря")

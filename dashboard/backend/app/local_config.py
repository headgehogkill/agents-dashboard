from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def read_local_config(project_root: Path) -> dict[str, str]:
    path = project_root / "conf.env"
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2:
            quote = value[0]
            if quote in {"'", '"'} and value[-1] == quote:
                value = value[1:-1]
            elif " #" in value:
                value = value.split(" #", 1)[0].rstrip()
        values[key.strip()] = value
    return values


def timezone_from_config(config: dict[str, str]) -> tuple[str, ZoneInfo]:
    name = config.get("TZ") or "Europe/Moscow"
    try:
        return name, ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return "Europe/Moscow", ZoneInfo("Europe/Moscow")

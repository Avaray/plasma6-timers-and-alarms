"""Data model, duration parsing and alarm occurrence math.

Pure logic only: no I/O, no clocks read behind the caller's back. Every
time-dependent function takes the current time as an argument so the
scheduler is fully testable with a fake clock.
"""

from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1

TIMER_STATUSES = ("running", "paused", "ringing", "done", "disabled")
ALARM_REPEATS = ("once", "daily", "weekdays", "weekends", "custom")

_UNIT_SECONDS = {
    "s": 1,
    "sec": 1,
    "secs": 1,
    "second": 1,
    "seconds": 1,
    "m": 60,
    "min": 60,
    "mins": 60,
    "minute": 60,
    "minutes": 60,
    "h": 3600,
    "hour": 3600,
    "hours": 3600,
}

_SEGMENT = re.compile(r"(\d+(?:\.\d+)?)\s*([a-z]*)")


def new_id() -> str:
    return secrets.token_hex(6)


def parse_duration(value: object) -> int:
    """Parse a duration into whole seconds (> 0).

    Accepts a number (seconds) or text made of `<number><unit>` segments
    such as ``90s``, ``10m``, ``2h``, ``1h30m``. A bare number in text
    means seconds and is only allowed as the sole segment.
    """
    if isinstance(value, bool):
        raise ValueError("duration must be a positive number of seconds")
    if isinstance(value, (int, float)):
        seconds = int(value)
        if seconds <= 0:
            raise ValueError("duration must be positive")
        return seconds
    if not isinstance(value, str) or not value.strip():
        raise ValueError("duration must not be empty")
    text = value.strip().lower()
    parts = _SEGMENT.findall(text)
    if not parts or "".join(num + unit for num, unit in parts) != text.replace(" ", ""):
        raise ValueError(f"invalid duration: {value!r}")
    if len(parts) > 1 and any(unit == "" for _, unit in parts):
        raise ValueError(f"invalid duration: {value!r}")
    total = 0.0
    for number, unit in parts:
        if unit == "":
            factor = 1
        elif unit in _UNIT_SECONDS:
            factor = _UNIT_SECONDS[unit]
        else:
            raise ValueError(f"invalid duration unit: {unit!r}")
        total += float(number) * factor
    seconds = int(total)
    if seconds <= 0:
        raise ValueError("duration must be positive")
    return seconds


def suggest_extensions(duration_seconds: int | None, *, is_alarm: bool = False) -> list[int]:
    """Extend choices offered in the ringing notification, in seconds.

    Single source of truth for widget, backend and CLI (docs/PROJECT.md).
    """
    if is_alarm or duration_seconds is None:
        return [60, 300, 600]
    d = duration_seconds
    if d <= 120:
        return [10, 30, 60]
    if d <= 900:
        return [60, 300, 600]
    if d <= 3600:
        return [300, 600, 900]
    return [600, 1800, 3600]


def format_extension(seconds: int) -> str:
    if seconds % 3600 == 0 and seconds >= 3600:
        return f"+{seconds // 3600} h"
    if seconds % 60 == 0:
        return f"+{seconds // 60} min"
    return f"+{seconds} s"


@dataclass
class Timer:
    id: str
    name: str
    duration_seconds: int
    status: str = "running"
    ends_at: float | None = None
    remaining_seconds: float | None = None
    sound: str = "beep"
    icon: str = ""
    favorite: bool = False
    created_at: float = 0.0
    last_fired_key: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "duration_seconds": self.duration_seconds,
            "status": self.status,
            "ends_at": self.ends_at,
            "remaining_seconds": self.remaining_seconds,
            "sound": self.sound,
            "icon": self.icon,
            "favorite": self.favorite,
            "created_at": self.created_at,
            "last_fired_key": self.last_fired_key,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Timer:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            duration_seconds=int(data["duration_seconds"]),
            status=str(data.get("status", "running")),
            ends_at=data.get("ends_at"),
            remaining_seconds=data.get("remaining_seconds"),
            sound=str(data.get("sound", "beep")),
            icon=str(data.get("icon", "")),
            favorite=bool(data.get("favorite", False)),
            created_at=float(data.get("created_at", 0.0)),
            last_fired_key=str(data.get("last_fired_key", "")),
        )

    def fired_key(self) -> str:
        return f"timer:{self.id}@{int(self.ends_at or 0)}"


@dataclass
class Alarm:
    id: str
    name: str
    time: str  # "HH:MM", local wall time in `timezone`
    enabled: bool = True
    date: str | None = None  # "YYYY-MM-DD", one-shot with explicit date only
    repeat: str = "once"
    weekdays: list[int] = field(default_factory=list)  # custom only, 0=Mon..6=Sun
    timezone: str = "local"
    sound: str = "beep"
    icon: str = ""
    snooze_until: float | None = None
    favorite: bool = False
    # True from firing until the user acknowledges the notification
    # (click/dismiss), snoozes, stops or disables the alarm. Drives the
    # green tray icon.
    ringing: bool = False
    created_at: float = 0.0
    last_fired_key: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "time": self.time,
            "enabled": self.enabled,
            "date": self.date,
            "repeat": self.repeat,
            "weekdays": list(self.weekdays),
            "timezone": self.timezone,
            "sound": self.sound,
            "icon": self.icon,
            "snooze_until": self.snooze_until,
            "favorite": self.favorite,
            "ringing": self.ringing,
            "created_at": self.created_at,
            "last_fired_key": self.last_fired_key,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Alarm:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            time=str(data["time"]),
            enabled=bool(data.get("enabled", True)),
            date=data.get("date"),
            repeat=str(data.get("repeat", "once")),
            weekdays=[int(d) for d in data.get("weekdays", [])],
            timezone=str(data.get("timezone", "local")),
            sound=str(data.get("sound", "beep")),
            icon=str(data.get("icon", "")),
            snooze_until=data.get("snooze_until"),
            favorite=bool(data.get("favorite", False)),
            ringing=bool(data.get("ringing", False)),
            created_at=float(data.get("created_at", 0.0)),
            last_fired_key=str(data.get("last_fired_key", "")),
        )


@dataclass
class Preset:
    id: str
    name: str
    duration_seconds: int
    unit: str = "min"  # display unit only: "s" | "min" | "h"
    sound: str = "beep"
    icon: str = ""
    enabled: bool = True
    order: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "duration_seconds": self.duration_seconds,
            "unit": self.unit,
            "sound": self.sound,
            "icon": self.icon,
            "enabled": self.enabled,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Preset:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            duration_seconds=int(data["duration_seconds"]),
            unit=str(data.get("unit", "min")),
            sound=str(data.get("sound", "beep")),
            icon=str(data.get("icon", "")),
            enabled=bool(data.get("enabled", True)),
            order=int(data.get("order", 0)),
        )


DEFAULT_SETTINGS = {
    "default_timer_sound": "alarm",
    "default_alarm_sound": "alarm",
    "ui_sounds_enabled": True,  # master switch for add/delete feedback sounds (ringing always plays)
    "ui_add_sound": "add.wav",  # short sound on timer/alarm add ("" = silent)
    "ui_delete_sound": "delete.wav",  # short sound on timer/alarm delete
    "volume_percent": 80,
    "ring_repeats": 10,
    "max_ring_seconds": 60,
    "fade_in": False,
    "fade_in_seconds": 3,
    "missed_policy": "immediate",  # immediate | within_limit | silent
    "missed_limit_minutes": 15,
    "language": "en",
    "port": 8788,
}


@dataclass
class State:
    timers: list[Timer] = field(default_factory=list)
    alarms: list[Alarm] = field(default_factory=list)
    presets: list[Preset] = field(default_factory=list)
    last_events: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA_VERSION,
            "timers": [t.to_dict() for t in self.timers],
            "alarms": [a.to_dict() for a in self.alarms],
            "presets": [p.to_dict() for p in self.presets],
            "last_events": list(self.last_events),
        }

    @classmethod
    def from_dict(cls, data: dict) -> State:
        if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
            raise ValueError(f"unsupported state schema: {data.get('schema') if isinstance(data, dict) else type(data)}")
        return cls(
            timers=[Timer.from_dict(t) for t in data.get("timers", [])],
            alarms=[Alarm.from_dict(a) for a in data.get("alarms", [])],
            presets=[Preset.from_dict(p) for p in data.get("presets", [])],
            last_events=list(data.get("last_events", [])),
        )

    def timer_by_id(self, item_id: str) -> Timer:
        for timer in self.timers:
            if timer.id == item_id:
                return timer
        raise KeyError(item_id)

    def alarm_by_id(self, item_id: str) -> Alarm:
        for alarm in self.alarms:
            if alarm.id == item_id:
                return alarm
        raise KeyError(item_id)

    def preset_by_id(self, item_id: str) -> Preset:
        for preset in self.presets:
            if preset.id == item_id:
                return preset
        raise KeyError(item_id)

    def record_event(self, kind: str, item_id: str, name: str, when: float, missed: bool) -> None:
        self.last_events.append({"kind": kind, "id": item_id, "name": name, "at": when, "missed": missed})
        del self.last_events[:-50]


def resolve_id(items, prefix: str, kind: str):
    """Find an item by full id or unambiguous prefix (CLI convenience)."""
    exact = [i for i in items if i.id == prefix]
    if exact:
        return exact[0]
    matches = [i for i in items if i.id.startswith(prefix)]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise KeyError(f"no {kind} with id {prefix!r}")
    raise ValueError(f"ambiguous {kind} id prefix: {prefix!r}")


def local_zone(name: str = "local"):
    if not name or name == "local":
        return datetime.now().astimezone().tzinfo
    return ZoneInfo(name)


_TIME_OF_DAY = re.compile(r"^(\d{1,2})(?::(\d{1,2}))?$")


def normalize_time(value: object) -> str:
    """Normalize an alarm time of day to ``HH:MM``.

    Accepts ``HH:MM`` and a bare hour ``HH`` (``12`` means ``12:00``).
    ``24`` / ``24:00`` is midnight at the end of the day, normalized to
    ``00:00``; any other minute with hour 24 is invalid.
    """
    match = _TIME_OF_DAY.match(value.strip()) if isinstance(value, str) else None
    if match is None:
        raise ValueError(f"invalid time: {value!r} (expected HH:MM or HH)")
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    if hour == 24 and minute == 0:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"invalid time: {value!r} (expected HH:MM or HH)")
    return f"{hour:02d}:{minute:02d}"


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour, minute = normalize_time(value).split(":")
    return int(hour), int(minute)


def _matches(alarm: Alarm, day) -> bool:
    if alarm.repeat == "once":
        if alarm.date:
            return day.isoformat() == alarm.date
        return True  # time-only: handled by next/latest search windows
    if alarm.repeat == "daily":
        return True
    if alarm.repeat == "weekdays":
        return day.weekday() < 5
    if alarm.repeat == "weekends":
        return day.weekday() >= 5
    if alarm.repeat == "custom":
        return day.weekday() in alarm.weekdays
    raise ValueError(f"invalid repeat: {alarm.repeat!r}")


def _at(alarm: Alarm, day, tz) -> datetime:
    hour, minute = _parse_hhmm(alarm.time)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)


def next_occurrence(alarm: Alarm, now_ts: float) -> float | None:
    """Epoch of the next firing strictly after `now_ts` (snooze aware)."""
    tz = local_zone(alarm.timezone)
    now_local = datetime.fromtimestamp(now_ts, tz)
    if alarm.snooze_until is not None and alarm.snooze_until > now_ts:
        return float(alarm.snooze_until)
    if alarm.repeat == "once" and alarm.date:
        candidate = _at(alarm, date.fromisoformat(alarm.date), tz).timestamp()
        return candidate if candidate > now_ts else None
    for delta in range(0, 9):
        day = (now_local + timedelta(days=delta)).date()
        if alarm.repeat == "once" and alarm.date:
            if day.isoformat() != alarm.date:
                continue
        elif not _matches(alarm, day):
            continue
        candidate = _at(alarm, day, tz)
        if candidate.timestamp() > now_ts:
            return candidate.timestamp()
    return None


def latest_occurrence(alarm: Alarm, now_ts: float) -> tuple[float, str] | None:
    """Most recent occurrence at or before `now_ts`: (epoch, key suffix)."""
    if alarm.snooze_until is not None and alarm.snooze_until <= now_ts:
        return float(alarm.snooze_until), "snooze"
    tz = local_zone(alarm.timezone)
    if alarm.repeat == "once" and alarm.date:
        candidate = _at(alarm, date.fromisoformat(alarm.date), tz).timestamp()
        return (candidate, "schedule") if candidate <= now_ts else None
    now_local = datetime.fromtimestamp(now_ts, tz)
    for delta in range(0, 9):
        day = (now_local - timedelta(days=delta)).date()
        if alarm.repeat == "once" and alarm.date:
            if day.isoformat() != alarm.date:
                continue
        elif not _matches(alarm, day):
            continue
        candidate = _at(alarm, day, tz)
        if candidate.timestamp() <= now_ts:
            return candidate.timestamp(), "schedule"
    return None


def alarm_fired_key(alarm: Alarm, occurrence: float, suffix: str) -> str:
    return f"alarm:{alarm.id}@{int(occurrence)}:{suffix}"


def now_epoch() -> float:
    return time.time()


# Re-exported for callers that only need the timezone helper.
__all__ = [
    "SCHEMA_VERSION",
    "TIMER_STATUSES",
    "ALARM_REPEATS",
    "DEFAULT_SETTINGS",
    "Timer",
    "Alarm",
    "Preset",
    "State",
    "new_id",
    "parse_duration",
    "suggest_extensions",
    "format_extension",
    "resolve_id",
    "normalize_time",
    "local_zone",
    "next_occurrence",
    "latest_occurrence",
    "alarm_fired_key",
    "now_epoch",
]

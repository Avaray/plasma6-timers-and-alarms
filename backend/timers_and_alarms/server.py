"""HTTP JSON API and application service.

One App object owns the state, the scheduler, the sound player and the
notification threads. All mutations go through App methods under a lock;
the scheduler marks occurrences fired before the App persists and rings,
which keeps firing exactly-once across restarts.
"""

from __future__ import annotations

import contextlib
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import notify as notify_module
from .model import (
    ALARM_REPEATS,
    DEFAULT_SETTINGS,
    Alarm,
    Preset,
    State,
    Timer,
    alarm_fired_key,
    format_extension,
    latest_occurrence,
    new_id,
    next_occurrence,
    normalize_time,
    parse_duration,
    suggest_extensions,
)
from .names import generate_name
from .scheduler import FiredEvent, Scheduler
from .sound import SoundPlayer
from .store import Store, list_sounds, resolve_sound, validate_settings

log = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _text(payload: dict, key: str, default: str = "") -> str:
    value = payload.get(key, default)
    if value is None:
        return default
    if not isinstance(value, str):
        raise ApiError(400, f"{key} must be a string")
    return value


def _duration(payload: dict) -> int:
    raw = payload.get("duration_seconds", payload.get("duration"))
    if raw is None:
        raise ApiError(400, "duration is required")
    try:
        return parse_duration(raw)
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc


def _extend_seconds(payload: dict) -> int:
    """Extend delta in seconds; numeric values may be negative (subtract)."""
    raw = payload.get("duration_seconds", payload.get("duration"))
    if raw is None:
        raise ApiError(400, "extend requires a duration")
    if isinstance(raw, str):
        try:
            return parse_duration(raw)
        except ValueError as exc:
            raise ApiError(400, str(exc)) from exc
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ApiError(400, "duration must be a number of seconds")
    seconds = int(raw)
    if seconds == 0:
        raise ApiError(400, "extend duration must not be zero")
    return seconds


def _validate_time(value: str) -> str:
    try:
        return normalize_time(value)
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc


def _validate_repeat(value: str) -> str:
    if value not in ALARM_REPEATS:
        raise ApiError(400, f"invalid repeat: {value!r}")
    return value


def _validate_weekdays(value: object) -> list[int]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ApiError(400, "weekdays must be a list of numbers 0-6")
    days = []
    for day in value:
        if isinstance(day, bool) or not isinstance(day, (int, float)) or not 0 <= int(day) <= 6:
            raise ApiError(400, "weekdays must be numbers 0-6 (Mon-Sun)")
        days.append(int(day))
    return days


class App:
    def __init__(self, store: Store, state: State, settings: dict, now_fn, notify_enabled: bool = True, on_event=None):
        self.store = store
        self.state = state
        self.settings = settings
        self.now_fn = now_fn
        self.lock = threading.RLock()
        self.scheduler = Scheduler(state, settings, now_fn)
        self.player = SoundPlayer()
        self.notify_enabled = notify_enabled
        self.on_event = on_event  # test hook: callable(FiredEvent) replaces ring+notify

    # -- persistence ----------------------------------------------------------

    def save_state(self) -> None:
        self.store.save_state(self.state)

    def save_settings(self) -> None:
        self.store.save_settings(self.settings)

    def _generated_name(self, kind: str, exclude_id: str | None = None) -> str:
        taken = [t.name for t in self.state.timers if t.id != exclude_id] if kind == "timer" else [a.name for a in self.state.alarms if a.id != exclude_id]
        return generate_name(taken)

    def fill_missing_names(self) -> bool:
        """Generate names for legacy items stored without one."""
        changed = False
        for items in (self.state.timers, self.state.alarms):
            taken = [item.name for item in items if item.name.strip()]
            before = [item.name for item in items]
            self._fill_missing_names(items, taken)
            changed = changed or before != [item.name for item in items]
        return changed

    @staticmethod
    def _fill_missing_names(items, taken: list) -> None:
        for item in items:
            item.name = item.name.strip() or generate_name(taken)
            taken.append(item.name)

    # -- timers ---------------------------------------------------------------

    def _play_ui_sound(self, kind: str) -> None:
        """Short add/delete feedback sound, if configured (ui_add_sound /
        ui_delete_sound settings; empty = silent). Never interrupts a
        ringing item's sound."""
        if not self.settings.get("ui_sounds_enabled", True):
            return
        name = str(self.settings.get(f"ui_{kind}_sound", "") or "")
        if not name:
            return
        if any(t.status == "ringing" for t in self.state.timers) or any(a.ringing for a in self.state.alarms):
            return
        self.player.play_async(
            name,
            volume_percent=int(self.settings["volume_percent"]),
            repeats=1,
            max_seconds=5.0,
            fade_in=False,
        )

    def create_timer(self, payload: dict) -> Timer:
        duration = _duration(payload)
        enabled = payload.get("enabled", True)
        timer = Timer(
            id=new_id(),
            name=_text(payload, "name").strip(),
            duration_seconds=duration,
            status="running" if enabled else "disabled",
            ends_at=self.now_fn() + duration if enabled else None,
            remaining_seconds=None if enabled else float(duration),
            sound=_text(payload, "sound", self.settings["default_timer_sound"]),
            icon=_text(payload, "icon"),
            created_at=self.now_fn(),
        )
        with self.lock:
            if not timer.name:
                timer.name = self._generated_name("timer")
            self.state.timers.append(timer)
            self.save_state()
            self._play_ui_sound("add")
        return timer

    def get_timer(self, item_id: str) -> Timer:
        try:
            return self.state.timer_by_id(item_id)
        except KeyError:
            raise ApiError(404, f"no timer with id {item_id!r}") from None

    def _sync_timer_favorite_preset(self, timer: Timer) -> None:
        if timer.favorite:
            order = max((p.order for p in self.state.presets), default=-1) + 1
            self.state.presets.append(
                Preset(
                    id=new_id(),
                    name=timer.name,
                    duration_seconds=timer.duration_seconds,
                    sound=timer.sound,
                    icon=timer.icon,
                    enabled=True,
                    order=order,
                )
            )
        else:
            self.state.presets = [p for p in self.state.presets if not (p.name == timer.name and p.duration_seconds == timer.duration_seconds and p.sound == timer.sound)]

    def patch_timer(self, item_id: str, payload: dict) -> Timer:
        with self.lock:
            timer = self.get_timer(item_id)
            if "name" in payload:
                timer.name = _text(payload, "name").strip() or self._generated_name("timer", timer.id)
            if "sound" in payload:
                timer.sound = _text(payload, "sound", timer.sound)
            if "icon" in payload:
                timer.icon = _text(payload, "icon")
            if "favorite" in payload:
                if not isinstance(payload["favorite"], bool):
                    raise ApiError(400, "favorite must be a boolean")
                if payload["favorite"] != timer.favorite:
                    timer.favorite = payload["favorite"]
                    self._sync_timer_favorite_preset(timer)
            if "duration" in payload or "duration_seconds" in payload:
                duration = _duration(payload)
                timer.duration_seconds = duration
                timer.last_fired_key = ""
                if timer.status == "running":
                    timer.ends_at = self.now_fn() + duration
                elif timer.status in ("paused", "disabled") or timer.status == "done":
                    timer.remaining_seconds = float(duration)
            self.save_state()
            return timer

    def delete_timer(self, item_id: str) -> None:
        with self.lock:
            timer = self.get_timer(item_id)
            self.state.timers.remove(timer)
            self.save_state()
            self._play_ui_sound("delete")

    def timer_action(self, item_id: str, action: str, payload: dict) -> Timer:
        with self.lock:
            timer = self.get_timer(item_id)
            now = self.now_fn()
            if action == "pause":
                if timer.status == "ringing":
                    self.player.stop()
                    timer.status = "done"
                    timer.ends_at = None
                elif timer.status == "running":
                    timer.remaining_seconds = max(0.0, (timer.ends_at or now) - now)
                    timer.ends_at = None
                    timer.status = "paused"
                else:
                    raise ApiError(409, f"cannot pause a timer in status {timer.status}")
            elif action == "resume":
                if timer.status == "paused":
                    timer.ends_at = now + (timer.remaining_seconds or timer.duration_seconds)
                    timer.remaining_seconds = None
                    timer.status = "running"
                elif timer.status == "done":
                    timer.ends_at = now + timer.duration_seconds
                    timer.status = "running"
                elif timer.status == "disabled":
                    timer.remaining_seconds = timer.remaining_seconds or float(timer.duration_seconds)
                    timer.status = "paused"
                else:
                    raise ApiError(409, f"cannot resume a timer in status {timer.status}")
            elif action == "reset":
                self.player.stop()
                timer.remaining_seconds = float(timer.duration_seconds)
                timer.ends_at = None
                timer.last_fired_key = ""
                timer.status = "paused"
            elif action == "extend":
                seconds = _extend_seconds(payload)
                timer.duration_seconds = max(1, timer.duration_seconds + seconds)
                timer.last_fired_key = ""
                if timer.status == "running" and timer.ends_at is not None:
                    # Subtracting past the deadline fires on the next tick.
                    timer.ends_at = max(now, timer.ends_at + seconds) if seconds < 0 else timer.ends_at + seconds
                elif timer.status == "paused":
                    timer.remaining_seconds = max(0.0, (timer.remaining_seconds or 0) + seconds)
                elif timer.status == "ringing":
                    self.player.stop()
                    if seconds > 0:
                        timer.ends_at = now + seconds
                        timer.status = "running"
                    else:
                        timer.ends_at = None
                        timer.status = "done"
                elif timer.status == "done":
                    timer.ends_at = now + seconds
                    timer.status = "running"
                else:
                    raise ApiError(409, f"cannot extend a timer in status {timer.status}")
            elif action == "toggle":
                if timer.status == "disabled":
                    timer.status = "paused"
                else:
                    if timer.status == "running" and timer.ends_at is not None:
                        timer.remaining_seconds = max(0.0, timer.ends_at - now)
                    elif timer.status == "ringing":
                        self.player.stop()
                        timer.remaining_seconds = 0.0
                    timer.ends_at = None
                    timer.status = "disabled"
            else:
                raise ApiError(404, f"unknown timer action: {action}")
            self.save_state()
            return timer

    def duplicate_timer(self, item_id: str) -> Timer:
        with self.lock:
            source = self.get_timer(item_id)
            copy = Timer(
                id=new_id(),
                name=source.name.strip() or self._generated_name("timer"),
                duration_seconds=source.duration_seconds,
                status="running",
                ends_at=self.now_fn() + source.duration_seconds,
                sound=source.sound,
                icon=source.icon,
                created_at=self.now_fn(),
            )
            self.state.timers.append(copy)
            self.save_state()
            self._play_ui_sound("add")
            return copy

    # -- alarms ---------------------------------------------------------------

    def create_alarm(self, payload: dict) -> Alarm:
        time_value = _validate_time(_text(payload, "time"))
        date_value = payload.get("date")
        if date_value is not None:
            if not isinstance(date_value, str):
                raise ApiError(400, "date must be YYYY-MM-DD")
            try:
                from datetime import date as _date

                _date.fromisoformat(date_value)
            except ValueError as exc:
                raise ApiError(400, f"invalid date: {date_value!r}") from exc
        alarm = Alarm(
            id=new_id(),
            name=_text(payload, "name").strip(),
            time=time_value,
            enabled=bool(payload.get("enabled", True)),
            date=date_value,
            repeat=_validate_repeat(_text(payload, "repeat", "once")),
            weekdays=_validate_weekdays(payload.get("weekdays")),
            timezone=_text(payload, "timezone", "local") or "local",
            sound=_text(payload, "sound", self.settings["default_alarm_sound"]),
            icon=_text(payload, "icon"),
            created_at=self.now_fn(),
        )
        self._check_timezone(alarm.timezone)
        with self.lock:
            if not alarm.name:
                alarm.name = self._generated_name("alarm")
            self.state.alarms.append(alarm)
            self.save_state()
            self._play_ui_sound("add")
        return alarm

    @staticmethod
    def _check_timezone(name: str) -> None:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        if name and name != "local":
            try:
                ZoneInfo(name)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ApiError(400, f"invalid timezone: {name!r}") from exc

    def get_alarm(self, item_id: str) -> Alarm:
        try:
            return self.state.alarm_by_id(item_id)
        except KeyError:
            raise ApiError(404, f"no alarm with id {item_id!r}") from None

    def patch_alarm(self, item_id: str, payload: dict) -> Alarm:
        with self.lock:
            alarm = self.get_alarm(item_id)
            if "name" in payload:
                alarm.name = _text(payload, "name").strip() or self._generated_name("alarm", alarm.id)
            schedule_changed = False
            if "time" in payload:
                alarm.time = _validate_time(_text(payload, "time"))
                schedule_changed = True
            if "date" in payload:
                alarm.date = payload.get("date")
                schedule_changed = True
            if "repeat" in payload:
                alarm.repeat = _validate_repeat(_text(payload, "repeat"))
                schedule_changed = True
            if "weekdays" in payload:
                alarm.weekdays = _validate_weekdays(payload.get("weekdays"))
                schedule_changed = True
            if "timezone" in payload:
                alarm.timezone = _text(payload, "timezone") or "local"
                self._check_timezone(alarm.timezone)
                schedule_changed = True
            if schedule_changed:
                self._skip_past_occurrence(alarm)
            if "favorite" in payload:
                if not isinstance(payload["favorite"], bool):
                    raise ApiError(400, "favorite must be a boolean")
                alarm.favorite = payload["favorite"]
            if "sound" in payload:
                alarm.sound = _text(payload, "sound", alarm.sound)
            if "icon" in payload:
                alarm.icon = _text(payload, "icon")
            if "enabled" in payload:
                self._set_alarm_enabled(alarm, bool(payload["enabled"]))
            self.save_state()
            return alarm

    def _set_alarm_enabled(self, alarm: Alarm, enabled: bool) -> None:
        alarm.enabled = enabled
        if not enabled:
            alarm.snooze_until = None
            self.player.stop()
        else:
            # Skip occurrences missed while disabled: mark the latest past
            # occurrence as handled so enabling never rings immediately.
            self._skip_past_occurrence(alarm)

    def _skip_past_occurrence(self, alarm: Alarm) -> None:
        found = latest_occurrence(alarm, self.now_fn())
        if found is not None:
            occurrence, suffix = found
            alarm.last_fired_key = alarm_fired_key(alarm, occurrence, suffix)

    def delete_alarm(self, item_id: str) -> None:
        with self.lock:
            alarm = self.get_alarm(item_id)
            self.state.alarms.remove(alarm)
            self.save_state()
            self._play_ui_sound("delete")

    def alarm_action(self, item_id: str, action: str, payload: dict) -> Alarm:
        with self.lock:
            alarm = self.get_alarm(item_id)
            now = self.now_fn()
            if action == "toggle":
                self._set_alarm_enabled(alarm, not alarm.enabled)
            elif action == "acknowledge":
                self.player.stop()
            elif action in ("extend", "snooze"):
                seconds = _extend_seconds(payload)
                alarm.snooze_until = now + seconds
                alarm.enabled = True
                alarm.last_fired_key = ""
            else:
                raise ApiError(404, f"unknown alarm action: {action}")
            alarm.ringing = False  # any row action acknowledges a ringing alarm
            self.save_state()
            return alarm

    def duplicate_alarm(self, item_id: str) -> Alarm:
        with self.lock:
            source = self.get_alarm(item_id)
            copy = Alarm.from_dict(source.to_dict())
            copy.id = new_id()
            copy.name = copy.name.strip() or self._generated_name("alarm")
            copy.snooze_until = None
            copy.last_fired_key = ""
            copy.ringing = False
            copy.created_at = self.now_fn()
            self.state.alarms.append(copy)
            self.save_state()
            self._play_ui_sound("add")
            return copy

    # -- presets --------------------------------------------------------------

    def create_preset(self, payload: dict) -> Preset:
        order = max((p.order for p in self.state.presets), default=-1) + 1
        preset = Preset(
            id=new_id(),
            name=_text(payload, "name"),
            duration_seconds=_duration(payload),
            unit=_text(payload, "unit", "min") or "min",
            sound=_text(payload, "sound", self.settings["default_timer_sound"]),
            icon=_text(payload, "icon"),
            enabled=bool(payload.get("enabled", True)),
            order=order,
        )
        with self.lock:
            self.state.presets.append(preset)
            self.save_state()
        return preset

    def get_preset(self, item_id: str) -> Preset:
        try:
            return self.state.preset_by_id(item_id)
        except KeyError:
            raise ApiError(404, f"no preset with id {item_id!r}") from None

    def patch_preset(self, item_id: str, payload: dict) -> Preset:
        with self.lock:
            preset = self.get_preset(item_id)
            if "name" in payload:
                preset.name = _text(payload, "name")
            if "duration" in payload or "duration_seconds" in payload:
                preset.duration_seconds = _duration(payload)
            if "unit" in payload:
                preset.unit = _text(payload, "unit", preset.unit)
            if "sound" in payload:
                preset.sound = _text(payload, "sound", preset.sound)
            if "icon" in payload:
                preset.icon = _text(payload, "icon")
            if "enabled" in payload:
                preset.enabled = bool(payload["enabled"])
            self.save_state()
            return preset

    def delete_preset(self, item_id: str) -> None:
        with self.lock:
            preset = self.get_preset(item_id)
            self.state.presets.remove(preset)
            self.save_state()

    def reorder_presets(self, ids: list) -> None:
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ApiError(400, "ids must be a list of preset ids")
        with self.lock:
            ordered = []
            for item_id in ids:
                ordered.append(self.get_preset(item_id))
            rest = [p for p in self.state.presets if p not in ordered]
            self.state.presets = ordered + rest
            for index, preset in enumerate(self.state.presets):
                preset.order = index
            self.save_state()

    def start_preset(self, item_id: str, payload: dict) -> Timer:
        with self.lock:
            preset = self.get_preset(item_id)
        return self.create_timer(
            {
                "name": payload.get("name", preset.name),
                "duration_seconds": preset.duration_seconds,
                "sound": preset.sound,
                "icon": preset.icon,
            }
        )

    # -- settings / export / import --------------------------------------------

    def patch_settings(self, payload: dict) -> dict:
        try:
            new_settings = validate_settings(payload, self.settings)
        except ValueError as exc:
            raise ApiError(400, str(exc)) from exc
        with self.lock:
            self.settings = new_settings
            self.scheduler.settings = new_settings
            self.save_settings()
            return dict(self.settings)

    def export_document(self) -> dict:
        with self.lock:
            return {
                "format": "timers-and-alarms",
                "version": 1,
                "state": self.state.to_dict(),
                "settings": dict(self.settings),
            }

    def import_document(self, document: object, mode: str) -> dict:
        if mode not in ("replace", "merge"):
            raise ApiError(400, "mode must be replace or merge")
        if not isinstance(document, dict) or document.get("format") != "timers-and-alarms":
            raise ApiError(400, "not a timers-and-alarms export file")
        if document.get("version") != 1:
            raise ApiError(400, f"unsupported export version: {document.get('version')!r}")
        try:
            imported = State.from_dict(document.get("state") or {})
            for alarm in imported.alarms:
                alarm.time = normalize_time(alarm.time)
            new_settings = validate_settings(document.get("settings") or {}, dict(DEFAULT_SETTINGS))
        except (ValueError, KeyError, TypeError) as exc:
            raise ApiError(400, f"invalid export file: {exc}") from exc
        with self.lock:
            if mode == "replace":
                self._fill_missing_names(imported.timers, [])
                self._fill_missing_names(imported.alarms, [])
                self.store.backup_state()
                self.state = imported
            else:
                self._fill_missing_names(imported.timers, [t.name for t in self.state.timers])
                self._fill_missing_names(imported.alarms, [a.name for a in self.state.alarms])
                for timer in imported.timers:
                    timer.id = new_id()
                    timer.last_fired_key = ""
                    self.state.timers.append(timer)
                for alarm in imported.alarms:
                    alarm.id = new_id()
                    alarm.last_fired_key = ""
                    alarm.snooze_until = None
                    alarm.created_at = self.now_fn()
                    self.state.alarms.append(alarm)
                base_order = max((p.order for p in self.state.presets), default=-1) + 1
                for preset in imported.presets:
                    preset.id = new_id()
                    preset.order = base_order
                    base_order += 1
                    self.state.presets.append(preset)
                self.state.last_events.extend(imported.last_events)
                del self.state.last_events[:-50]
            self.scheduler.state = self.state
            self.save_state()
            if mode == "replace":
                self.settings = new_settings
                self.scheduler.settings = new_settings
                self.save_settings()
            return self.export_document()

    @staticmethod
    def _home_path(raw: object) -> Path:
        if not isinstance(raw, str) or not raw.strip():
            raise ApiError(400, "path is required")
        path = Path(raw).expanduser().resolve()
        home = Path.home().resolve()
        if path != home and home not in path.parents:
            raise ApiError(400, "path must be inside your home directory")
        return path

    def export_to_file(self, payload: dict) -> dict:
        path = self._home_path(payload.get("path"))
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.export_document(), indent=2, ensure_ascii=False) + "\n"
        path.write_text(text, encoding="utf-8")
        return {"path": str(path)}

    def import_from_file(self, payload: dict) -> dict:
        path = self._home_path(payload.get("path"))
        if not path.is_file():
            raise ApiError(404, f"file not found: {path}")
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ApiError(400, f"cannot read import file: {exc}") from exc
        return self.import_document(document, str(payload.get("mode", "replace")))

    # -- summary / sound ---------------------------------------------------------

    def public_state(self) -> dict:
        """State document enriched for display: each alarm gains ``next_at``
        (epoch of the next occurrence, or null) computed by the backend —
        the single place occurrence math lives."""
        data = self.state.to_dict()
        now = self.now_fn()
        alarms_by_id = {a["id"]: a for a in data["alarms"]}
        for alarm in self.state.alarms:
            alarms_by_id[alarm.id]["next_at"] = next_occurrence(alarm, now) if alarm.enabled else None
        return data

    def summary(self) -> dict:
        with self.lock:
            now = self.now_fn()
            running = [t for t in self.state.timers if t.status == "running" and t.ends_at]
            next_timer = min(running, key=lambda t: t.ends_at) if running else None
            enabled_alarms = [a for a in self.state.alarms if a.enabled]
            next_alarm = None
            next_alarm_at = None
            for alarm in enabled_alarms:
                occurrence = next_occurrence(alarm, now)
                if occurrence is not None and (next_alarm_at is None or occurrence < next_alarm_at):
                    next_alarm, next_alarm_at = alarm, occurrence
            active_timers = sum(1 for t in self.state.timers if t.status in ("running", "paused", "ringing"))
            return {
                "next_timer": ({"id": next_timer.id, "name": next_timer.name, "ends_at": next_timer.ends_at, "remaining_seconds": max(0.0, next_timer.ends_at - now)} if next_timer else None),
                "next_alarm": ({"id": next_alarm.id, "name": next_alarm.name, "at": next_alarm_at} if next_alarm else None),
                "active_timers": active_timers,
                "active_alarms": len(enabled_alarms),
                "ringing_alarms": sum(1 for a in self.state.alarms if a.ringing),
            }

    def test_sound(self, payload: dict) -> None:
        sound = _text(payload, "sound", self.settings["default_timer_sound"])
        try:
            resolve_sound(sound)
        except FileNotFoundError as exc:
            raise ApiError(400, str(exc)) from exc
        self.player.play_async(
            sound,
            volume_percent=int(payload.get("volume_percent", self.settings["volume_percent"])),
            repeats=1,
            max_seconds=10,
        )

    def stop_sound(self) -> None:
        self.player.stop()

    # -- firing: sound + notification + actions ----------------------------------

    def tick_once(self) -> list[FiredEvent]:
        with self.lock:
            events = self.scheduler.tick()
            if events:
                self.save_state()
        for event in events:
            self._dispatch(event)
        return events

    def _dispatch(self, event: FiredEvent) -> None:
        if self.on_event is not None:
            self.on_event(event)
            return
        self.player.play_async(
            event.sound,
            volume_percent=int(self.settings["volume_percent"]),
            repeats=int(self.settings["ring_repeats"]),
            max_seconds=float(self.settings["max_ring_seconds"]),
            fade_in=bool(self.settings["fade_in"]),
            fade_in_seconds=float(self.settings["fade_in_seconds"]),
        )
        if self.notify_enabled:
            thread = threading.Thread(target=self._notify_loop, args=(event,), daemon=True)
            thread.start()

    def _notify_loop(self, event: FiredEvent) -> None:
        summary, body = _notification_texts(self.settings.get("language", "en"), event)
        suggestions = suggest_extensions(event.duration_seconds, is_alarm=event.kind == "alarm")
        # "default" is the notification-body click action (not rendered
        # as a button by KDE/GNOME servers).
        actions = [("default", summary), ("stop", _stop_label(self.settings.get("language", "en")))]
        actions += [(f"ext{i}", format_extension(s)) for i, s in enumerate(suggestions)]
        # Wait only a little past the ring duration: a notification the
        # user closed must never leave this thread (and the firing)
        # blocked forever.
        wait_cap = float(self.settings.get("max_ring_seconds", 60)) + 15
        try:
            chosen = notify_module.send(summary, body, actions, timeout_seconds=wait_cap)
        except notify_module.NotifyError as exc:
            log.warning("notification failed: %s", exc)
            return
        # Any completion acknowledges the firing: an action button, a
        # click on the notification body, or dismissing it (chosen None).
        self.handle_action(event, chosen, suggestions)

    def handle_action(self, event: FiredEvent, action: str | None, suggestions: list[int]) -> None:
        with self.lock:
            self.player.stop()
            now = self.now_fn()
            if event.kind == "timer":
                try:
                    timer = self.state.timer_by_id(event.item_id)
                except KeyError:
                    return
                if action in ("stop", "default") or action is None:
                    if timer.status == "ringing":
                        timer.status = "done"
                        timer.ends_at = None
                elif action.startswith("ext"):
                    seconds = suggestions[int(action[3:])]
                    timer.duration_seconds += seconds
                    timer.ends_at = now + seconds
                    timer.remaining_seconds = None
                    timer.last_fired_key = ""
                    timer.status = "running"
            else:
                try:
                    alarm = self.state.alarm_by_id(event.item_id)
                except KeyError:
                    return
                alarm.ringing = False
                if action is not None and action.startswith("ext"):
                    seconds = suggestions[int(action[3:])]
                    alarm.snooze_until = now + seconds
                    alarm.enabled = True
                    alarm.last_fired_key = ""
            self.save_state()


def _stop_label(language: str) -> str:
    return "Stop" if language != "pl" else "Wyłącz"


def _notification_texts(language: str, event: FiredEvent) -> tuple[str, str]:
    name = event.name or ("Timer" if event.kind == "timer" else "Alarm")
    if language == "pl":
        if event.kind == "timer":
            return name, "Pominięty timer — czas minął, gdy urządzenie było uśpione/wyłączone" if event.missed else "Koniec timera"
        return name, "Pominięty alarm — czas minął, gdy urządzenie było uśpione/wyłączone" if event.missed else "Alarm"
    if event.kind == "timer":
        return name, "Missed timer — it ended while the device was asleep/off" if event.missed else "Timer finished"
    return name, "Missed alarm — it fired while the device was asleep/off" if event.missed else "Alarm"


# -- HTTP layer ---------------------------------------------------------------


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.debug("%s - %s", self.address_string(), fmt % args)

        def _send_json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                raise ApiError(400, f"invalid JSON body: {exc}") from exc
            if not isinstance(data, dict):
                raise ApiError(400, "JSON body must be an object")
            return data

        def _route(self, method: str) -> None:
            try:
                status, payload = self._dispatch(method)
                self._send_json(status, payload)
            except ApiError as exc:
                self._send_json(exc.status, {"error": exc.message})
            except BrokenPipeError:
                pass
            except Exception as exc:  # last-resort guard, logged with traceback
                log.exception("unhandled API error")
                with contextlib.suppress(Exception):
                    self._send_json(500, {"error": f"internal error: {exc}"})

        def _dispatch(self, method: str) -> tuple[int, dict]:
            parts = [p for p in urlparse(self.path).path.split("/") if p]
            payload = self._read_json() if method in ("POST", "PATCH") else {}

            if method == "GET" and parts == ["state"]:
                with app.lock:
                    return 200, {"state": app.public_state(), "settings": dict(app.settings)}
            if method == "GET" and parts == ["summary"]:
                return 200, app.summary()
            if method == "GET" and parts == ["sounds"]:
                return 200, {"sounds": list_sounds()}
            if method == "GET" and parts == ["settings"]:
                return 200, dict(app.settings)
            if method == "POST" and parts == ["settings"]:
                return 200, app.patch_settings(payload)
            if method == "GET" and parts == ["export"]:
                return 200, app.export_document()
            if method == "POST" and parts == ["import"]:
                return 200, app.import_document(payload.get("document"), str(payload.get("mode", "replace")))
            if method == "POST" and parts == ["export-file"]:
                return 200, app.export_to_file(payload)
            if method == "POST" and parts == ["import-file"]:
                return 200, app.import_from_file(payload)
            if method == "POST" and parts == ["stop-sound"]:
                app.stop_sound()
                return 200, {"ok": True}
            if method == "POST" and parts == ["sound", "test"]:
                app.test_sound(payload)
                return 200, {"ok": True}
            if parts[:1] in (["timers"], ["alarms"], ["presets"]):
                return self._dispatch_items(method, parts, payload)
            raise ApiError(404, f"unknown route: {method} /{'/'.join(parts)}")

        def _dispatch_items(self, method: str, parts: list[str], payload: dict) -> tuple[int, dict]:
            kind = parts[0]
            if len(parts) == 1:
                if method != "POST":
                    raise ApiError(405, f"{method} not allowed here")
                created = {
                    "timers": app.create_timer,
                    "alarms": app.create_alarm,
                    "presets": app.create_preset,
                }[kind](payload)
                return 201, created.to_dict()
            item_id = parts[1]
            if kind == "presets" and item_id == "reorder" and method == "POST":
                app.reorder_presets(payload.get("ids", []))
                return 200, {"ok": True}
            if len(parts) == 2:
                if method == "DELETE":
                    {"timers": app.delete_timer, "alarms": app.delete_alarm, "presets": app.delete_preset}[kind](item_id)
                    return 200, {"ok": True}
                if method == "PATCH":
                    updated = {
                        "timers": app.patch_timer,
                        "alarms": app.patch_alarm,
                        "presets": app.patch_preset,
                    }[kind](item_id, payload)
                    return 200, updated.to_dict()
                raise ApiError(405, f"{method} not allowed here")
            if method != "POST" or len(parts) != 3:
                raise ApiError(404, f"unknown route: {'/'.join(parts)}")
            action = parts[2]
            if kind == "timers" and action == "duplicate":
                return 201, app.duplicate_timer(item_id).to_dict()
            if kind == "alarms" and action == "duplicate":
                return 201, app.duplicate_alarm(item_id).to_dict()
            if kind == "presets" and action == "start":
                return 201, app.start_preset(item_id, payload).to_dict()
            if kind == "timers":
                return 200, app.timer_action(item_id, action, payload).to_dict()
            if kind == "alarms":
                return 200, app.alarm_action(item_id, action, payload).to_dict()
            raise ApiError(404, f"unknown route: {'/'.join(parts)}")

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

        def do_PATCH(self):
            self._route("PATCH")

        def do_DELETE(self):
            self._route("DELETE")

    return Handler


def make_server(host: str, port: int, app: App) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server

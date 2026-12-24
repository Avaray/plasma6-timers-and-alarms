"""Tick scheduler: decides what fires, exactly once per occurrence.

The scheduler is pure state manipulation driven by an injected clock.
It marks an occurrence as fired *before* returning it (and the caller
persists the state immediately), so a restart can never ring the same
occurrence twice. Sound and notifications are the caller's problem —
a failing player therefore cannot break scheduling.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from .model import (
    Alarm,
    State,
    Timer,
    alarm_fired_key,
    latest_occurrence,
)

log = logging.getLogger(__name__)

# An occurrence this many seconds in the past already counts as missed
# (the backend ticks about once per second).
MISSED_AFTER_SECONDS = 2.0


@dataclass
class FiredEvent:
    kind: str  # "timer" | "alarm"
    item_id: str
    name: str
    missed: bool
    occurrence: float
    sound: str
    duration_seconds: int  # original duration (timer) — drives extend suggestions


def _fired_epoch(key: str) -> float | None:
    """Epoch parsed from an alarm fired key ("alarm:<id>@<epoch>:<suffix>")."""
    if "@" not in key:
        return None
    try:
        return float(key.rsplit("@", 1)[1].split(":", 1)[0])
    except ValueError:
        return None


class Scheduler:
    def __init__(self, state: State, settings: dict, now_fn: Callable[[], float]):
        self.state = state
        self.settings = settings
        self.now_fn = now_fn

    def tick(self) -> list[FiredEvent]:
        now = self.now_fn()
        events: list[FiredEvent] = []
        for timer in self.state.timers:
            event = self._tick_timer(timer, now)
            if event is not None:
                events.append(event)
        for alarm in self.state.alarms:
            event = self._tick_alarm(alarm, now)
            if event is not None:
                events.append(event)
        return events

    def _missed_allowed(self, lateness: float) -> bool:
        policy = self.settings.get("missed_policy", "immediate")
        if policy == "immediate":
            return True
        if policy == "within_limit":
            return lateness <= float(self.settings.get("missed_limit_minutes", 15)) * 60
        return False  # silent

    def _tick_timer(self, timer: Timer, now: float) -> FiredEvent | None:
        if timer.status != "running" or timer.ends_at is None:
            return None
        if timer.ends_at > now:
            return None
        if timer.last_fired_key == timer.fired_key():
            return None
        occurrence = float(timer.ends_at)
        lateness = now - occurrence
        missed = lateness > MISSED_AFTER_SECONDS
        timer.last_fired_key = timer.fired_key()
        if missed and not self._missed_allowed(lateness):
            timer.status = "done"
            timer.ends_at = None
            self.state.record_event("timer", timer.id, timer.name, occurrence, missed=True)
            log.info("timer %s missed (suppressed by policy)", timer.id)
            return None
        timer.status = "ringing"
        self.state.record_event("timer", timer.id, timer.name, occurrence, missed=missed)
        return FiredEvent(
            kind="timer",
            item_id=timer.id,
            name=timer.name,
            missed=missed,
            occurrence=occurrence,
            sound=timer.sound,
            duration_seconds=timer.duration_seconds,
        )

    def _tick_alarm(self, alarm: Alarm, now: float) -> FiredEvent | None:
        if not alarm.enabled:
            return None
        found = latest_occurrence(alarm, now)
        if found is None:
            return None
        occurrence, suffix = found
        if suffix == "schedule" and occurrence < alarm.created_at - 1e-9:
            return None  # predates the alarm itself (e.g. created today at 07:29, daily 07:30)
        key = alarm_fired_key(alarm, occurrence, suffix)
        if alarm.last_fired_key == key:
            return None
        # Clock moved backwards: an older occurrence than the last fired one
        # must never fire (it belongs to a period already handled).
        last_fired_at = _fired_epoch(alarm.last_fired_key)
        if last_fired_at is not None and occurrence < last_fired_at:
            return None
        lateness = now - occurrence
        missed = lateness > MISSED_AFTER_SECONDS
        alarm.last_fired_key = key
        if suffix == "snooze":
            alarm.snooze_until = None
        if missed and not self._missed_allowed(lateness):
            self.state.record_event("alarm", alarm.id, alarm.name, occurrence, missed=True)
            if alarm.repeat == "once":
                alarm.enabled = False
            log.info("alarm %s missed (suppressed by policy)", alarm.id)
            return None
        is_one_shot = alarm.repeat == "once"
        if is_one_shot:
            alarm.enabled = False
        alarm.ringing = True
        self.state.record_event("alarm", alarm.id, alarm.name, occurrence, missed=missed)
        return FiredEvent(
            kind="alarm",
            item_id=alarm.id,
            name=alarm.name,
            missed=missed,
            occurrence=occurrence,
            sound=alarm.sound,
            duration_seconds=0,  # alarms use the fixed default suggestions
        )

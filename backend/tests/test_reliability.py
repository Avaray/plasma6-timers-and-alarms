"""Reliability matrix (docs/PROJECT.md, Testing): DST transitions, clock
jumps, restarts mid-countdown, paused timers across restarts and broken
sound files must never break scheduling."""

from datetime import datetime
from zoneinfo import ZoneInfo

from timers_and_alarms.model import Alarm, State, Timer, latest_occurrence, next_occurrence
from timers_and_alarms.scheduler import Scheduler
from timers_and_alarms.server import App

WARSAW = ZoneInfo("Europe/Warsaw")


def ts(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=WARSAW).timestamp()


def daily(time="07:30", **kwargs):
    base = {"id": "a1", "name": "", "time": time, "repeat": "daily", "timezone": "Europe/Warsaw"}
    base.update(kwargs)
    return Alarm(**base)


def test_dst_spring_forward_nonexistent_time_fires_after_gap():
    # 2026-03-29 02:00 CET -> 03:00 CEST: 02:30 does not exist that day.
    alarm = daily("02:30")
    occurrence = next_occurrence(alarm, ts(2026, 3, 28, 12, 0))
    local = datetime.fromtimestamp(occurrence, WARSAW)
    assert (local.day, local.hour, local.minute) == (29, 3, 30)


def test_dst_fall_back_ambiguous_time_uses_first_occurrence():
    # 2026-10-25 03:00 CEST -> 02:00 CET: 02:30 happens twice; fold=0 wins.
    alarm = daily("02:30")
    occurrence = next_occurrence(alarm, ts(2026, 10, 24, 12, 0))
    local = datetime.fromtimestamp(occurrence, WARSAW)
    assert (local.day, local.hour, local.minute) == (25, 2, 30)
    assert local.fold == 0
    assert local.utcoffset().total_seconds() == 7200


def test_dated_one_shot_beyond_search_window():
    alarm = daily("07:30", repeat="once", date="2026-12-31")
    before = ts(2026, 12, 20, 10, 0)
    assert next_occurrence(alarm, before) == ts(2026, 12, 31, 7, 30)
    assert latest_occurrence(alarm, before) is None
    after = ts(2027, 1, 5, 10, 0)
    assert next_occurrence(alarm, after) is None
    assert latest_occurrence(alarm, after) == (ts(2026, 12, 31, 7, 30), "schedule")


def test_clock_moving_backwards_does_not_refire(clock, settings):
    clock.now = ts(2026, 12, 24, 7, 30)
    alarm = daily(created_at=ts(2026, 12, 20, 0, 0))
    state = State(alarms=[alarm])
    scheduler = Scheduler(state, settings, clock)
    assert len(scheduler.tick()) == 1
    clock.now = ts(2026, 12, 24, 6, 0)  # clock set back an hour+
    assert scheduler.tick() == []
    clock.now = ts(2026, 12, 24, 8, 0)  # and forward again past the alarm
    assert scheduler.tick() == []


def test_clock_jumping_forward_two_days_fires_once_as_missed(clock, settings):
    clock.now = ts(2026, 12, 24, 7, 29)
    alarm = daily(created_at=ts(2026, 12, 20, 0, 0))
    state = State(alarms=[alarm])
    scheduler = Scheduler(state, settings, clock)
    clock.now = ts(2026, 12, 26, 9, 0)  # machine off/asleep for two days
    events = scheduler.tick()
    assert len(events) == 1 and events[0].missed is True
    assert events[0].occurrence == ts(2026, 12, 26, 7, 30)
    assert scheduler.tick() == []
    assert next_occurrence(alarm, clock.now) == ts(2026, 12, 27, 7, 30)


def test_running_timer_survives_reload_and_fires_once(clock, settings, store):
    timer = Timer(
        id="t1",
        name="Pasta",
        duration_seconds=600,
        status="running",
        ends_at=clock.now + 600,
        created_at=clock.now,
    )
    store.save_state(State(timers=[timer]))
    clock.advance(300)  # backend restart mid-countdown
    reloaded = store.load_state()
    scheduler = Scheduler(reloaded, settings, clock)
    assert scheduler.tick() == []
    clock.advance(300)
    events = scheduler.tick()
    assert len(events) == 1 and events[0].item_id == "t1"
    assert scheduler.tick() == []


def test_paused_timer_survives_reload_and_resumes(clock, settings, store, app):
    created = app.create_timer({"name": "Tea", "duration_seconds": 120})
    clock.advance(30)
    app.timer_action(created.id, "pause", {})
    loaded_store_state = store.load_state()
    assert loaded_store_state.timers[0].status == "paused"
    assert loaded_store_state.timers[0].remaining_seconds == 90

    events = []
    resumed_app = App(store, loaded_store_state, settings, clock, notify_enabled=False, on_event=events.append)
    resumed_app.timer_action(created.id, "resume", {})
    clock.advance(89)
    assert resumed_app.tick_once() == []
    clock.advance(1)
    fired = resumed_app.tick_once()
    assert len(fired) == 1 and fired[0].item_id == created.id


def test_missing_sound_file_does_not_break_firing(clock, settings, store):
    # No on_event hook: the real dispatch path runs (player + no notify).
    broken_app = App(store, State(), settings, clock, notify_enabled=False)
    created = broken_app.create_timer({"name": "BrokenSound", "duration_seconds": 5, "sound": "no-such-sound"})
    clock.advance(5)
    events = broken_app.tick_once()
    assert len(events) == 1 and events[0].item_id == created.id
    assert broken_app.state.timers[0].status == "ringing"


def test_alarm_missed_after_suspend_same_day(clock, settings):
    clock.now = ts(2026, 12, 24, 7, 29)
    alarm = daily(created_at=ts(2026, 12, 20, 0, 0))
    state = State(alarms=[alarm])
    scheduler = Scheduler(state, settings, clock)
    clock.now = ts(2026, 12, 24, 9, 0)  # suspended 07:30 -> 09:00
    events = scheduler.tick()
    assert len(events) == 1 and events[0].missed is True and events[0].occurrence == ts(2026, 12, 24, 7, 30)

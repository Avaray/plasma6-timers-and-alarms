"""Scheduler tests with a fake clock: firing, idempotency, missed events."""

from datetime import datetime
from zoneinfo import ZoneInfo

from timers_and_alarms.model import Alarm, State, Timer, next_occurrence
from timers_and_alarms.scheduler import Scheduler

WARSAW = ZoneInfo("Europe/Warsaw")


def ts(hour, minute=0, day=24):
    return datetime(2026, 12, day, hour, minute, tzinfo=WARSAW).timestamp()


def make_timer(clock, duration=60, **kwargs):
    fields = {
        "id": "t1",
        "name": "Pasta",
        "duration_seconds": duration,
        "status": "running",
        "ends_at": clock.now + duration,
        "created_at": clock.now,
    }
    fields.update(kwargs)
    return Timer(**fields)


def test_timer_fires_once_at_deadline(clock, settings):
    state = State(timers=[make_timer(clock)])
    scheduler = Scheduler(state, settings, clock)
    clock.advance(59)
    assert scheduler.tick() == []
    clock.advance(1)
    events = scheduler.tick()
    assert len(events) == 1 and events[0].kind == "timer" and events[0].missed is False
    assert state.timers[0].status == "ringing"
    assert scheduler.tick() == []  # exactly once


def test_fired_timer_does_not_refire_after_restart(clock, settings, store):
    state = State(timers=[make_timer(clock)])
    clock.advance(60)
    first = Scheduler(state, settings, clock)
    assert len(first.tick()) == 1
    store.save_state(state)
    reloaded = store.load_state()
    clock.advance(600)
    second = Scheduler(reloaded, settings, clock)
    assert second.tick() == []


def test_paused_timer_never_fires(clock, settings):
    timer = make_timer(clock, status="paused", ends_at=None, remaining_seconds=30.0)
    state = State(timers=[timer])
    clock.advance(3600)
    assert Scheduler(state, settings, clock).tick() == []
    assert timer.remaining_seconds == 30.0


def test_missed_timer_policies(clock, settings):
    # immediate (default): fires as missed even an hour late.
    state = State(timers=[make_timer(clock)])
    clock.advance(3660)
    events = Scheduler(state, settings, clock).tick()
    assert len(events) == 1 and events[0].missed is True

    # silent: suppressed, marked done, recorded in last_events.
    silent = dict(settings, missed_policy="silent")
    state2 = State(timers=[make_timer(clock)])
    clock.now -= 3660
    state2.timers[0].ends_at = clock.now + 60
    clock.advance(3660)
    assert Scheduler(state2, silent, clock).tick() == []
    assert state2.timers[0].status == "done"
    assert state2.last_events and state2.last_events[0]["missed"] is True

    # within_limit: 10 min late fires with a 15 min limit, 20 min late does not.
    limited = dict(settings, missed_policy="within_limit", missed_limit_minutes=15)
    clock.now = 1_700_000_000.0
    state3 = State(timers=[make_timer(clock)])
    clock.advance(60 + 600)
    assert len(Scheduler(state3, limited, clock).tick()) == 1
    clock.now = 1_700_000_000.0
    state4 = State(timers=[make_timer(clock)])
    clock.advance(60 + 1200)
    assert Scheduler(state4, limited, clock).tick() == []
    assert state4.timers[0].status == "done"


def test_several_timers_same_second_all_fire(clock, settings):
    state = State(timers=[make_timer(clock, id="a"), make_timer(clock, id="b"), make_timer(clock, id="c")])
    clock.advance(60)
    events = Scheduler(state, settings, clock).tick()
    assert {e.item_id for e in events} == {"a", "b", "c"}


def test_daily_alarm_fires_and_repeats(clock, settings):
    clock.now = ts(7, 29)
    alarm = Alarm(id="a1", name="Wake", time="07:30", repeat="daily", timezone="Europe/Warsaw", created_at=clock.now)
    state = State(alarms=[alarm])
    scheduler = Scheduler(state, settings, clock)
    assert scheduler.tick() == []
    clock.advance(60)
    events = scheduler.tick()
    assert len(events) == 1 and events[0].kind == "alarm" and events[0].missed is False
    assert alarm.enabled is True  # repeating stays enabled
    assert next_occurrence(alarm, clock.now) == ts(7, 30, day=25)
    assert scheduler.tick() == []  # not twice


def test_one_shot_alarm_disables_after_firing(clock, settings):
    clock.now = ts(7, 29)
    alarm = Alarm(id="a1", name="Once", time="07:30", repeat="once", timezone="Europe/Warsaw", created_at=clock.now)
    state = State(alarms=[alarm])
    clock.advance(60)
    assert len(Scheduler(state, settings, clock).tick()) == 1
    assert alarm.enabled is False


def test_snoozed_alarm_fires_from_override_then_schedule_resumes(clock, settings):
    clock.now = ts(7, 30)
    alarm = Alarm(id="a1", name="Wake", time="07:30", repeat="daily", timezone="Europe/Warsaw", created_at=clock.now)
    state = State(alarms=[alarm])
    scheduler = Scheduler(state, settings, clock)
    assert len(scheduler.tick()) == 1
    # User extends the ringing alarm by 10 minutes (notification action).
    alarm.snooze_until = clock.now + 600
    alarm.last_fired_key = ""
    snooze_at = alarm.snooze_until
    clock.advance(600)
    events = scheduler.tick()
    assert len(events) == 1 and events[0].occurrence == snooze_at
    assert alarm.snooze_until is None
    assert next_occurrence(alarm, clock.now) == ts(7, 30, day=25)


def test_disabled_alarm_never_fires(clock, settings):
    clock.now = ts(7, 29)
    alarm = Alarm(id="a1", name="", time="07:30", repeat="daily", enabled=False, timezone="Europe/Warsaw")
    state = State(alarms=[alarm])
    clock.advance(120)
    assert Scheduler(state, settings, clock).tick() == []

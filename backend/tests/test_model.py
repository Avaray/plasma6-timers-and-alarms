"""Tests for duration parsing, extend suggestions and alarm occurrences."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from timers_and_alarms.model import (
    DEFAULT_SETTINGS,
    Alarm,
    format_extension,
    latest_occurrence,
    next_occurrence,
    normalize_time,
    parse_duration,
    suggest_extensions,
)

WARSAW = ZoneInfo("Europe/Warsaw")


def test_official_sound_defaults():
    assert DEFAULT_SETTINGS["default_timer_sound"] == "alarm"
    assert DEFAULT_SETTINGS["default_alarm_sound"] == "alarm"
    assert DEFAULT_SETTINGS["ui_add_sound"] == "add.wav"
    assert DEFAULT_SETTINGS["ui_delete_sound"] == "delete.wav"
    assert DEFAULT_SETTINGS["ui_sounds_enabled"] is True


def local_ts(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=WARSAW).timestamp()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("90s", 90),
        ("10m", 600),
        ("2h", 7200),
        ("1h30m", 5400),
        ("1h 30m", 5400),
        ("45", 45),
        ("1.5m", 90),
        ("2minutes", 120),
        (300, 300),
        (2.5, 2),
    ],
)
def test_parse_duration_valid(text, expected):
    assert parse_duration(text) == expected


@pytest.mark.parametrize("text", ["", " ", "10x", "abc", "1h30", "10.5.2", "-5s", 0, -3, True, None, "0s"])
def test_parse_duration_invalid(text):
    with pytest.raises(ValueError):
        parse_duration(text)


@pytest.mark.parametrize(
    ("duration", "is_alarm", "expected"),
    [
        (60, False, [10, 30, 60]),
        (120, False, [10, 30, 60]),
        (121, False, [60, 300, 600]),
        (900, False, [60, 300, 600]),
        (901, False, [300, 600, 900]),
        (3600, False, [300, 600, 900]),
        (3601, False, [600, 1800, 3600]),
        (None, True, [60, 300, 600]),
        (30, True, [60, 300, 600]),
    ],
)
def test_suggest_extensions_boundaries(duration, is_alarm, expected):
    assert suggest_extensions(duration, is_alarm=is_alarm) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(10, "+10 s"), (45, "+45 s"), (60, "+1 min"), (300, "+5 min"), (5400, "+90 min"), (3600, "+1 h"), (7200, "+2 h")],
)
def test_format_extension(seconds, expected):
    assert format_extension(seconds) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12", "12:00"),
        ("24", "00:00"),
        ("0", "00:00"),
        ("7", "07:00"),
        ("07:30", "07:30"),
        ("7:30", "07:30"),
        ("12:00", "12:00"),
        ("24:00", "00:00"),
        (" 23:59 ", "23:59"),
    ],
)
def test_normalize_time_valid(text, expected):
    assert normalize_time(text) == expected


@pytest.mark.parametrize("text", ["", " ", "25", "24:01", "24:30", "12:60", "7:5x", "123", "12:", ":30", "ab", None, 12])
def test_normalize_time_invalid(text):
    with pytest.raises(ValueError):
        normalize_time(text)


def test_bare_hour_alarm_occurrence():
    alarm = make_alarm(time="12", repeat="daily")
    assert next_occurrence(alarm, local_ts(2026, 12, 24, 11, 0)) == local_ts(2026, 12, 24, 12, 0)


def make_alarm(**kwargs) -> Alarm:
    base = {"id": "a1", "name": "", "time": "07:30", "timezone": "Europe/Warsaw"}
    base.update(kwargs)
    return Alarm(**base)


def test_next_daily_today_and_tomorrow():
    alarm = make_alarm(repeat="daily")
    assert next_occurrence(alarm, local_ts(2026, 12, 24, 6, 0)) == local_ts(2026, 12, 24, 7, 30)
    assert next_occurrence(alarm, local_ts(2026, 12, 24, 10, 0)) == local_ts(2026, 12, 25, 7, 30)


def test_next_weekdays_skips_weekend():
    alarm = make_alarm(repeat="weekdays")
    # 2026-12-25 is a Friday; after Friday 10:00 the next hit is Monday 28th.
    assert datetime(2026, 12, 25).weekday() == 4
    assert next_occurrence(alarm, local_ts(2026, 12, 25, 10, 0)) == local_ts(2026, 12, 28, 7, 30)


def test_next_weekends_and_custom():
    weekends = make_alarm(repeat="weekends")
    assert next_occurrence(weekends, local_ts(2026, 12, 24, 10, 0)) == local_ts(2026, 12, 26, 7, 30)
    custom = make_alarm(repeat="custom", weekdays=[0])  # Mondays only
    assert next_occurrence(custom, local_ts(2026, 12, 24, 10, 0)) == local_ts(2026, 12, 28, 7, 30)


def test_next_one_shot_date_and_time_only():
    dated = make_alarm(repeat="once", date="2026-12-31")
    assert next_occurrence(dated, local_ts(2026, 12, 24, 10, 0)) == local_ts(2026, 12, 31, 7, 30)
    assert next_occurrence(dated, local_ts(2027, 1, 1, 10, 0)) is None
    time_only = make_alarm(repeat="once")
    assert next_occurrence(time_only, local_ts(2026, 12, 24, 6, 0)) == local_ts(2026, 12, 24, 7, 30)
    assert next_occurrence(time_only, local_ts(2026, 12, 24, 10, 0)) == local_ts(2026, 12, 25, 7, 30)


def test_next_occurrence_dst_fall_back():
    # 2026-10-25 03:00 CEST -> CET (clocks go back). Daily 07:30 after
    # Oct 24 noon must land on Oct 25 at local 07:30 with +01:00 offset.
    alarm = make_alarm(repeat="daily")
    occurrence = next_occurrence(alarm, local_ts(2026, 10, 24, 12, 0))
    local = datetime.fromtimestamp(occurrence, WARSAW)
    assert (local.day, local.hour, local.minute) == (25, 7, 30)
    assert local.utcoffset().total_seconds() == 3600


def test_latest_occurrence_and_snooze():
    alarm = make_alarm(repeat="daily")
    found = latest_occurrence(alarm, local_ts(2026, 12, 24, 10, 0))
    assert found == (local_ts(2026, 12, 24, 7, 30), "schedule")
    alarm.snooze_until = local_ts(2026, 12, 24, 11, 0)
    assert next_occurrence(alarm, local_ts(2026, 12, 24, 10, 30)) == alarm.snooze_until
    assert latest_occurrence(alarm, local_ts(2026, 12, 24, 11, 5)) == (alarm.snooze_until, "snooze")

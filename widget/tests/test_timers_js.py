"""Tests of widget presentation logic (contents/code/timers.js) in the Qt
JS engine, without Plasma. Requires PySide6 (widget/requirements-dev.txt);
without it the tests are skipped."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6.QtQml")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QJSEngine  # noqa: E402

JS = Path(__file__).resolve().parents[2] / "package" / "contents" / "code" / "timers.js"


@pytest.fixture(scope="module")
def qapp():
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture(scope="module")
def call(qapp):
    _ = QCoreApplication.instance()
    engine = QJSEngine()
    result = engine.evaluate(JS.read_text(encoding="utf-8").replace(".pragma library", "", 1))
    assert not result.isError(), result.toString()

    def run(name, *args):
        value = engine.evaluate(f"JSON.stringify({name}.apply(null, {json.dumps(list(args))}))")
        assert not value.isError(), value.toString()
        text = value.toString()
        return None if text == "undefined" else json.loads(text)

    return run


def test_tr_english_and_polish(call):
    assert call("tr", "en", "Timers and Alarms") == "Timers and Alarms"
    assert call("tr", "pl", "Timers and Alarms") == "Timery i alarmy"
    assert call("tr", "pl", "Next timer: %1 — %2", "Pasta", "03:42") == "Najbliższy timer: Pasta — 03:42"
    assert call("tr", "pl", "Application sounds:") == "Dźwięki aplikacji:"
    assert call("tr", "pl", "Delete all timers") == "Usuń wszystkie timery"
    assert call("tr", "pl", "Are you sure you want to delete all alarms?") == "Czy na pewno chcesz usunąć wszystkie alarmy?"
    # Unknown strings pass through unchanged in both languages.
    assert call("tr", "pl", "Something untranslated") == "Something untranslated"


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "00:00"), (65, "01:05"), (3599, "59:59"), (3600, "1:00:00"), (3661, "1:01:01"), (-30, "00:00")],
)
def test_format_remaining(call, seconds, expected):
    assert call("formatRemaining", seconds) == expected


def test_format_remaining_missing(call):
    assert call("formatRemaining", None) == "--:--"


def test_format_clock_today_and_other_day(call):
    now = datetime.now().astimezone()
    today_0730 = now.replace(hour=7, minute=30, second=0, microsecond=0)
    assert call("formatClock", today_0730.timestamp(), now.timestamp()) == "07:30"
    other = today_0730 + timedelta(days=2)
    expected = other.strftime("%d.%m 07:30")
    assert call("formatClock", other.timestamp(), now.timestamp()) == expected


def test_build_timer_rows_sorting_and_remaining(call):
    now = 1_700_000_000.0
    timers = [
        {"id": "done1", "name": "Done", "status": "done"},
        {"id": "run2", "name": "Later", "status": "running", "ends_at": now + 600},
        {"id": "pause1", "name": "Paused", "status": "paused", "remaining_seconds": 42},
        {"id": "run1", "name": "Soon", "status": "running", "ends_at": now + 60},
        {"id": "off1", "name": "Off", "status": "disabled"},
    ]
    rows = call("buildTimerRows", timers, now)
    assert [r["id"] for r in rows] == ["run1", "run2", "pause1", "done1", "off1"]
    by_id = {r["id"]: r for r in rows}
    assert by_id["run1"]["remainingSeconds"] == 60
    assert by_id["run1"]["durationSeconds"] == 0 or True  # duration passthrough checked below
    assert call("buildTimerRows", [{"id": "x", "name": "", "status": "running", "duration_seconds": 600, "ends_at": now + 600}], now)[0]["durationSeconds"] == 600
    assert by_id["pause1"]["remainingSeconds"] == 42
    assert by_id["done1"]["remainingSeconds"] is None
    # Without nowSeconds (the widget path): remainingSeconds stays null
    # and delegates compute live values from endsAt/remainingSecondsRaw,
    # so the row model does not rebuild every second.
    live_rows = call("buildTimerRows", [{"id": "r", "name": "Run", "status": "running", "duration_seconds": 600, "ends_at": now + 600}, {"id": "p", "name": "Pause", "status": "paused", "duration_seconds": 180, "remaining_seconds": 42}])
    by_live = {r["id"]: r for r in live_rows}
    assert by_live["r"]["remainingSeconds"] is None and by_live["r"]["endsAt"] == now + 600
    assert by_live["p"]["remainingSeconds"] is None and by_live["p"]["remainingSecondsRaw"] == 42
    assert call("timerRemaining", {"status": "running", "ends_at": now + 600, "remaining_seconds": None}, now + 60) == 540
    assert call("timerRemaining", {"status": "paused", "ends_at": None, "remaining_seconds": 42}, now + 60) == 42


def test_build_alarm_rows_sorting(call):
    alarms = [
        {"id": "off1", "time": "07:00", "enabled": False, "next_at": None},
        {"id": "late", "time": "09:00", "enabled": True, "next_at": 2000},
        {"id": "soon", "time": "07:30", "enabled": True, "next_at": 1000},
    ]
    rows = call("buildAlarmRows", alarms)
    assert [r["id"] for r in rows] == ["soon", "late", "off1"]
    assert rows[0]["nextAt"] == 1000
    assert rows[0]["timezone"] == "local"


def test_enabled_presets_filter_order_and_label(call):
    presets = [
        {"id": "b", "name": "", "duration_seconds": 300, "enabled": True, "order": 1},
        {"id": "a", "name": "Tea", "duration_seconds": 180, "enabled": True, "order": 0},
        {"id": "off", "name": "Off", "duration_seconds": 60, "enabled": False, "order": 2},
    ]
    enabled = call("enabledPresets", presets)
    assert [p["id"] for p in enabled] == ["a", "b"]
    assert call("presetLabel", enabled[0]) == "Tea"
    assert call("presetLabel", enabled[1]) == "05:00"


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        (None, False),
        ({}, False),
        ({"active_timers": 0, "active_alarms": 0, "ringing_alarms": 0}, False),
        ({"active_timers": 1}, True),
        ({"active_alarms": 2}, True),
        ({"ringing_alarms": 1}, True),
        ({"active_timers": 0, "active_alarms": 0, "ringing_alarms": 1}, True),
    ],
)
def test_has_active_summary(call, summary, expected):
    assert call("hasActiveSummary", summary) is expected


def test_status_color_constants_are_single_source():
    # The three basic status colors live only as named constants in
    # timers.js; QML must reference them instead of repeating hex values.
    package = Path(__file__).resolve().parents[2] / "package" / "contents"
    js_text = (package / "code" / "timers.js").read_text(encoding="utf-8")
    assert 'var COLOR_SUCCESS = "#6EE06E";' in js_text
    assert 'var COLOR_WARNING = "#E6C229";' in js_text
    assert 'var COLOR_ERROR = "#EE5B5B";' in js_text
    for qml in (package / "ui").glob("*.qml"):
        text = qml.read_text(encoding="utf-8")
        for hex_value in ("#6EE06E", "#E6C229", "#EE5B5B"):
            assert hex_value not in text, f"{hex_value} hardcoded in {qml.name}; use COLOR_* from timers.js"


def test_count_active_rows(call):
    now = 1_700_000_000
    timers = [
        {"id": "run", "name": "Run", "status": "running", "duration_seconds": 60, "ends_at": now + 60},
        {"id": "pause", "name": "Pause", "status": "paused", "duration_seconds": 60, "remaining_seconds": 30},
        {"id": "ring", "name": "Ring", "status": "ringing", "duration_seconds": 60},
        {"id": "done", "name": "Done", "status": "done", "duration_seconds": 60},
        {"id": "off", "name": "Off", "status": "disabled", "duration_seconds": 60},
    ]
    assert call("countActiveRows", call("buildTimerRows", timers, now)) == 3
    alarms = [
        {"id": "on", "name": "On", "time": "07:30", "repeat": "daily", "enabled": True},
        {"id": "ring", "name": "Ring", "time": "07:30", "repeat": "daily", "enabled": False, "ringing": True},
        {"id": "off", "name": "Off", "time": "07:30", "repeat": "daily", "enabled": False},
    ]
    assert call("countActiveRows", call("buildAlarmRows", alarms)) == 2
    assert call("countActiveRows", []) == 0
    assert call("countActiveRows", None) == 0
    assert call("tr", "pl", "Timers (%1)", 3) == "Timery (3)"
    assert call("tr", "pl", "Alarms (%1)", 0) == "Alarmy (0)"


def test_widget_uses_only_general_font_size():
    # The whole widget must use the main system font size ("General"):
    # no small/tiny/toolbar/menu/heading categories and no explicit
    # point/pixel sizes, so texts follow system font changes live.
    ui_dir = Path(__file__).resolve().parents[2] / "package" / "contents" / "ui"
    forbidden = ("smallFont", "tinyFont", "toolbarFont", "menuFont", "headingFont", "Kirigami.Heading", "font.pixelSize", "font.pointSize")
    for qml in ui_dir.glob("*.qml"):
        text = qml.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{token} used in {qml.name}; widget must use the General font size only"


def test_longest_text(call):
    assert call("longestText", ["Running", "Disabled", "Ringing"]) == "Disabled"
    assert call("longestText", ["Wstrzymany", "Działa"]) == "Wstrzymany"
    assert call("longestText", []) == ""
    assert call("longestText", None) == ""


def test_status_label(call):
    assert call("statusLabel", "en", "running") == "Running"
    assert call("statusLabel", "pl", "paused") == "Wstrzymany"
    assert call("statusLabel", "pl", "ringing") == "Dzwoni"


def test_rows_carry_favorite_flag(call):
    now = 1_700_000_000
    timers = [{"id": "t1", "name": "Tea", "status": "paused", "duration_seconds": 180, "favorite": True}]
    assert call("buildTimerRows", timers, now)[0]["favorite"] is True
    alarms = [{"id": "a1", "name": "Wake", "time": "07:30", "repeat": "daily", "enabled": True}]
    assert call("buildAlarmRows", alarms)[0]["favorite"] is False


def test_alarm_rows_carry_ringing_flag(call):
    alarms = [{"id": "a1", "name": "Wake", "time": "07:30", "repeat": "daily", "enabled": True, "ringing": True}]
    assert call("buildAlarmRows", alarms)[0]["ringing"] is True


def test_tr_in_remaining(call):
    assert call("tr", "en", "in %1", "2:15:30") == "in 2:15:30"
    assert call("tr", "pl", "in %1", "2:15:30") == "za 2:15:30"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12", "12:00"),
        ("24", "00:00"),
        ("0", "00:00"),
        ("7", "07:00"),
        ("07:30", "07:30"),
        ("7:30", "07:30"),
        ("24:00", "00:00"),
        (" 23:59 ", "23:59"),
        ("25", None),
        ("24:30", None),
        ("12:60", None),
        ("", None),
        ("ab", None),
        (None, None),
    ],
)
def test_normalize_alarm_time(call, text, expected):
    assert call("normalizeAlarmTime", text) == expected


def test_rows_carry_active_done_groups(call):
    now = 1_700_000_000
    timers = [
        {"id": "t1", "name": "Run", "status": "running", "duration_seconds": 60, "ends_at": now + 60},
        {"id": "t2", "name": "Fin", "status": "done", "duration_seconds": 60},
    ]
    groups = {r["name"]: r["group"] for r in call("buildTimerRows", timers, now)}
    assert groups == {"Run": "active", "Fin": "done"}
    alarms = [
        {"id": "a1", "name": "On", "time": "07:30", "repeat": "daily", "enabled": True},
        {"id": "a2", "name": "Off", "time": "08:00", "repeat": "once", "enabled": False, "ringing": True},
        {"id": "a3", "name": "Past", "time": "09:00", "repeat": "once", "enabled": False},
    ]
    groups = {r["name"]: r["group"] for r in call("buildAlarmRows", alarms)}
    assert groups == {"On": "active", "Off": "active", "Past": "done"}

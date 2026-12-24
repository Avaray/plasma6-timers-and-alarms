"""HTTP API integration tests against a real loopback server."""

import json
import threading
import urllib.error
import urllib.request

import pytest
from timers_and_alarms.server import make_server


@pytest.fixture()
def server(app):
    httpd = make_server("127.0.0.1", 0, app)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}", app
    httpd.shutdown()


def call(base, method, path, payload=None, expect_error=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode("utf-8"))
        if expect_error is None:
            raise AssertionError(f"{method} {path} -> {exc.code}: {body}") from exc
        assert exc.code == expect_error
        return exc.code, body


def test_create_and_pause_timer(server, clock):
    base, app = server
    status, timer = call(base, "POST", "/timers", {"name": "Pasta", "duration": "10m"})
    assert status == 201 and timer["status"] == "running" and timer["duration_seconds"] == 600
    clock.advance(120)
    status, timer = call(base, "POST", f"/timers/{timer['id']}/pause", {})
    assert status == 200 and timer["status"] == "paused" and timer["remaining_seconds"] == 480
    status, timer = call(base, "POST", f"/timers/{timer['id']}/resume", {})
    assert timer["status"] == "running"
    status, _ = call(base, "POST", f"/timers/{timer['id']}/pause", {})
    assert status == 200


def test_invalid_timer_payloads(server):
    base, _app = server
    call(base, "POST", "/timers", {"duration": "10x"}, expect_error=400)
    call(base, "POST", "/timers", {}, expect_error=400)
    call(base, "POST", "/timers/nope/pause", {}, expect_error=404)
    call(base, "GET", "/nope", expect_error=404)


def test_timer_fires_through_tick_once(server, clock):
    base, app = server
    _, timer = call(base, "POST", "/timers", {"name": "Tea", "duration_seconds": 30})
    clock.advance(29)
    assert app.tick_once() == []
    clock.advance(1)
    events = app.tick_once()
    assert len(events) == 1 and events[0].item_id == timer["id"]
    assert [e.item_id for e in app.events] == [timer["id"]]
    assert app.state.timers[0].status == "ringing"


def test_alarm_create_toggle_patch(server, clock):
    base, _app = server
    status, alarm = call(
        base,
        "POST",
        "/alarms",
        {"name": "Wake", "time": "07:30", "repeat": "weekdays"},
    )
    assert status == 201 and alarm["enabled"] is True
    status, alarm = call(base, "POST", f"/alarms/{alarm['id']}/toggle", {})
    assert alarm["enabled"] is False
    status, alarm = call(base, "PATCH", f"/alarms/{alarm['id']}", {"name": "Wake up", "enabled": True})
    assert alarm["enabled"] is True and alarm["name"] == "Wake up"
    call(base, "POST", "/alarms", {"time": "25:00"}, expect_error=400)
    call(base, "POST", "/alarms", {"time": "07:30", "repeat": "sometimes"}, expect_error=400)


def test_missing_or_blank_name_is_generated(server):
    base, _app = server
    _, timer = call(base, "POST", "/timers", {"duration": "10m"})
    _, timer2 = call(base, "POST", "/timers", {"name": "   ", "duration": "10m"})
    _, alarm = call(base, "POST", "/alarms", {"time": "07:30"})
    for item in (timer, timer2, alarm):
        words = item["name"].split(" ")
        assert len(words) == 2 and all(w[:1].isupper() and w[1:].islower() for w in words), item["name"]
    # Clearing the name in an edit generates a new one instead of "".
    _, patched = call(base, "PATCH", f"/timers/{timer['id']}", {"name": " "})
    assert patched["name"] and patched["name"] != " "
    _, patched_alarm = call(base, "PATCH", f"/alarms/{alarm['id']}", {"name": ""})
    assert patched_alarm["name"]


def test_alarm_bare_hour_time(server):
    base, _app = server
    _, alarm = call(base, "POST", "/alarms", {"name": "Noon", "time": "12"})
    assert alarm["time"] == "12:00"
    _, alarm = call(base, "POST", "/alarms", {"name": "Midnight", "time": "24"})
    assert alarm["time"] == "00:00"
    _, alarm = call(base, "POST", "/alarms", {"name": "Seven", "time": "7"})
    assert alarm["time"] == "07:00"
    call(base, "POST", "/alarms", {"time": "25"}, expect_error=400)
    call(base, "POST", "/alarms", {"time": "24:30"}, expect_error=400)
    # Patching with a bare hour normalizes too.
    _, alarm = call(base, "PATCH", f"/alarms/{alarm['id']}", {"time": "9"})
    assert alarm["time"] == "09:00"


def test_settings_validation(server):
    base, _app = server
    status, settings = call(base, "POST", "/settings", {"volume_percent": 55})
    assert status == 200 and settings["volume_percent"] == 55
    call(base, "POST", "/settings", {"volume_percent": 500}, expect_error=400)
    call(base, "POST", "/settings", {"unknown_key": 1}, expect_error=400)


def test_summary(server, clock):
    base, _app = server
    call(base, "POST", "/timers", {"name": "A", "duration_seconds": 300})
    call(base, "POST", "/timers", {"name": "B", "duration_seconds": 60})
    call(base, "POST", "/alarms", {"time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    status, summary = call(base, "GET", "/summary")
    assert status == 200
    assert summary["next_timer"]["name"] == "B"
    assert summary["active_timers"] == 2 and summary["active_alarms"] == 1
    assert summary["next_alarm"] is not None


def test_preset_start_and_reorder(server):
    base, _app = server
    _, p1 = call(base, "POST", "/presets", {"name": "Tea", "duration_seconds": 180})
    _, p2 = call(base, "POST", "/presets", {"name": "Pasta", "duration_seconds": 600})
    status, timer = call(base, "POST", f"/presets/{p1['id']}/start", {})
    assert status == 201 and timer["duration_seconds"] == 180 and timer["name"] == "Tea"
    status, state = call(base, "GET", "/state")
    assert status == 200
    call(base, "POST", "/presets/reorder", {"ids": [p2["id"], p1["id"]]})
    _, state = call(base, "GET", "/state")
    assert [p["id"] for p in state["state"]["presets"]] == [p2["id"], p1["id"]]


def test_export_import_replace_merge_and_invalid(server, store):
    base, app = server
    call(base, "POST", "/timers", {"name": "Keep", "duration_seconds": 60})
    _, document = call(base, "GET", "/export")
    assert document["format"] == "timers-and-alarms" and document["version"] == 1

    # Malformed import must not change anything.
    call(base, "POST", "/import", {"document": {"format": "nope"}, "mode": "replace"}, expect_error=400)
    _, state = call(base, "GET", "/state")
    assert len(state["state"]["timers"]) == 1

    # Merge appends with fresh ids.
    status, _ = call(base, "POST", "/import", {"document": document, "mode": "merge"})
    assert status == 200
    _, state = call(base, "GET", "/state")
    names = sorted(t["name"] for t in state["state"]["timers"])
    assert names == ["Keep", "Keep"]
    ids = {t["id"] for t in state["state"]["timers"]}
    assert len(ids) == 2

    # Replace backs up first, then swaps state.
    call(base, "POST", "/timers", {"name": "Extra", "duration_seconds": 5})
    status, _ = call(base, "POST", "/import", {"document": document, "mode": "replace"})
    assert status == 200
    _, state = call(base, "GET", "/state")
    assert [t["name"] for t in state["state"]["timers"]] == ["Keep"]
    assert list(store.backups_dir.glob("state-*.json"))


def test_import_fills_missing_names_and_normalizes_times(server):
    base, _app = server
    _, document = call(base, "GET", "/export")
    document["state"]["timers"] = [{"id": "t1", "name": "", "duration_seconds": 60}]
    document["state"]["alarms"] = [{"id": "a1", "name": "  ", "time": "12"}]
    status, _ = call(base, "POST", "/import", {"document": document, "mode": "replace"})
    assert status == 200
    _, state = call(base, "GET", "/state")
    timer = state["state"]["timers"][0]
    alarm = state["state"]["alarms"][0]
    assert len(timer["name"].split(" ")) == 2
    assert len(alarm["name"].split(" ")) == 2
    assert alarm["time"] == "12:00"


def test_fill_missing_names_for_legacy_state(app):
    from timers_and_alarms.model import Alarm, Timer

    app.state.timers.append(Timer(id="t1", name="", duration_seconds=60))
    app.state.alarms.append(Alarm(id="a1", name="  ", time="15:20"))
    assert app.fill_missing_names() is True
    assert len(app.state.timers[0].name.split(" ")) == 2
    assert len(app.state.alarms[0].name.split(" ")) == 2
    assert app.fill_missing_names() is False


def test_sound_test_missing_sound_rejected(server):
    base, _app = server
    call(base, "POST", "/sound/test", {"sound": "definitely-not-a-real-sound"}, expect_error=400)


def test_state_enriches_alarm_next_at(server, clock):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    base, _app = server
    warsaw = ZoneInfo("Europe/Warsaw")
    clock.now = datetime(2026, 12, 24, 10, 0, tzinfo=warsaw).timestamp()
    call(base, "POST", "/alarms", {"time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    _, payload = call(base, "GET", "/state")
    alarm = payload["state"]["alarms"][0]
    expected = datetime(2026, 12, 25, 7, 30, tzinfo=warsaw).timestamp()
    assert alarm["next_at"] == expected
    call(base, "POST", f"/alarms/{alarm['id']}/toggle", {})
    _, payload = call(base, "GET", "/state")
    assert payload["state"]["alarms"][0]["next_at"] is None


def test_sounds_listing(server, tmp_path, monkeypatch):
    import timers_and_alarms.store as store_module

    sounds_dir = tmp_path / "sounds"
    sounds_dir.mkdir()
    (sounds_dir / "bell.wav").write_bytes(b"RIFF")
    (sounds_dir / "beep.wav").write_bytes(b"RIFF")
    (sounds_dir / "notes.txt").write_text("x", encoding="utf-8")
    monkeypatch.setenv("TIMERS_AND_ALARMS_SOUNDS_DIR", str(sounds_dir))
    monkeypatch.setattr(store_module, "sounds_dirs", lambda: [sounds_dir])
    base, _app = server
    status, payload = call(base, "GET", "/sounds")
    assert status == 200
    assert payload["sounds"] == ["beep", "bell"]


def test_export_import_file_roundtrip(server, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    base, _app = server
    call(base, "POST", "/timers", {"name": "FileTimer", "duration_seconds": 60})
    target = tmp_path / "out" / "export.json"
    status, payload = call(base, "POST", "/export-file", {"path": str(target)})
    assert status == 200 and payload["path"] == str(target) and target.exists()

    call(base, "POST", "/timers", {"name": "Temp", "duration_seconds": 5})
    status, _ = call(base, "POST", "/import-file", {"path": str(target), "mode": "replace"})
    assert status == 200
    _, state = call(base, "GET", "/state")
    assert [t["name"] for t in state["state"]["timers"]] == ["FileTimer"]
    call(base, "POST", "/import-file", {"path": str(tmp_path / "missing.json")}, expect_error=404)


def test_export_file_outside_home_rejected(server, tmp_path):
    base, _app = server
    call(base, "POST", "/export-file", {"path": "/etc/timers-export.json"}, expect_error=400)
    call(base, "POST", "/import-file", {"path": "/etc/passwd"}, expect_error=400)


def test_timer_subtract_time(server, clock):
    base, app = server
    _, timer = call(base, "POST", "/timers", {"name": "Long", "duration_seconds": 600})
    status, timer = call(base, "POST", f"/timers/{timer['id']}/extend", {"duration_seconds": -300})
    assert status == 200
    assert timer["duration_seconds"] == 300
    assert timer["ends_at"] == clock.now + 300


def test_timer_subtract_beyond_deadline_fires(server, clock):
    base, app = server
    _, timer = call(base, "POST", "/timers", {"name": "Short", "duration_seconds": 60})
    call(base, "POST", f"/timers/{timer['id']}/extend", {"duration_seconds": -120})
    events = app.tick_once()
    assert len(events) == 1 and events[0].item_id == timer["id"]
    assert app.state.timers[0].status == "ringing"


def test_paused_timer_subtract_clamps_to_zero(server, clock):
    base, app = server
    _, timer = call(base, "POST", "/timers", {"name": "Paused", "duration_seconds": 60})
    call(base, "POST", f"/timers/{timer['id']}/pause", {})
    _, timer = call(base, "POST", f"/timers/{timer['id']}/extend", {"duration_seconds": -9999})
    assert timer["remaining_seconds"] == 0


def test_timer_favorite_syncs_preset(server):
    base, _app = server
    _, timer = call(base, "POST", "/timers", {"name": "Tea", "duration_seconds": 180})
    status, timer = call(base, "PATCH", f"/timers/{timer['id']}", {"favorite": True})
    assert status == 200 and timer["favorite"] is True
    _, payload = call(base, "GET", "/state")
    presets = payload["state"]["presets"]
    assert len(presets) == 1 and presets[0]["name"] == "Tea" and presets[0]["duration_seconds"] == 180
    _, timer = call(base, "PATCH", f"/timers/{timer['id']}", {"favorite": False})
    assert timer["favorite"] is False
    _, payload = call(base, "GET", "/state")
    assert payload["state"]["presets"] == []


def test_alarm_favorite_flag_and_negative_snooze(server, clock):
    base, app = server
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    _, alarm = call(base, "PATCH", f"/alarms/{alarm['id']}", {"favorite": True})
    assert alarm["favorite"] is True
    call(base, "POST", f"/alarms/{alarm['id']}/extend", {"duration_seconds": -60})
    events = app.tick_once()
    assert len(events) == 1 and events[0].kind == "alarm"


def test_alarm_ringing_until_notification_acknowledged(server, clock):
    base, app = server
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    call(base, "POST", f"/alarms/{alarm['id']}/extend", {"duration_seconds": -60})
    events = app.tick_once()
    assert len(events) == 1
    _, payload = call(base, "GET", "/summary")
    assert payload["ringing_alarms"] == 1
    assert app.state.alarms[0].ringing is True
    # Clicking/dismissing the notification acknowledges the alarm.
    app.handle_action(events[0], None, [])
    assert app.state.alarms[0].ringing is False
    _, payload = call(base, "GET", "/summary")
    assert payload["ringing_alarms"] == 0


def test_timer_notification_click_stops_ringing(server, clock):
    base, app = server
    _, timer = call(base, "POST", "/timers", {"name": "Short", "duration_seconds": 60})
    call(base, "POST", f"/timers/{timer['id']}/extend", {"duration_seconds": -120})
    events = app.tick_once()
    assert app.state.timers[0].status == "ringing"
    app.handle_action(events[0], None, [])
    assert app.state.timers[0].status == "done"


def test_alarm_row_action_acknowledges_ringing(server, clock):
    base, app = server
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    call(base, "POST", f"/alarms/{alarm['id']}/extend", {"duration_seconds": -60})
    app.tick_once()
    assert app.state.alarms[0].ringing is True
    _, alarm = call(base, "POST", f"/alarms/{alarm['id']}/extend", {"duration_seconds": 300})
    assert alarm["ringing"] is False


def test_notification_default_action_acknowledges_alarm(server, clock):
    base, app = server
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    call(base, "POST", f"/alarms/{alarm['id']}/extend", {"duration_seconds": -60})
    events = app.tick_once()
    assert app.state.alarms[0].ringing is True
    # Body click on the notification arrives as the "default" action.
    app.handle_action(events[0], "default", [])
    assert app.state.alarms[0].ringing is False


def test_alarm_acknowledge_action_clears_ringing(server, clock):
    base, app = server
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily", "timezone": "Europe/Warsaw"})
    call(base, "POST", f"/alarms/{alarm['id']}/extend", {"duration_seconds": -60})
    app.tick_once()
    assert app.state.alarms[0].ringing is True
    _, alarm = call(base, "POST", f"/alarms/{alarm['id']}/acknowledge", {})
    assert alarm["ringing"] is False


def test_ui_sounds_on_add_and_delete(server):
    base, app = server
    played = []

    class Recorder:
        def play_async(self, sound, **kwargs):
            played.append((sound, kwargs.get("repeats")))

        def stop(self):
            pass

    app.player = Recorder()
    app.settings["ui_add_sound"] = "ding.wav"
    app.settings["ui_delete_sound"] = "pop.wav"
    _, timer = call(base, "POST", "/timers", {"name": "Tea", "duration_seconds": 180})
    assert played == [("ding.wav", 1)]
    call(base, "DELETE", f"/timers/{timer['id']}")
    assert played == [("ding.wav", 1), ("pop.wav", 1)]
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily"})
    assert played[-1] == ("ding.wav", 1)
    call(base, "DELETE", f"/alarms/{alarm['id']}")
    assert played[-1] == ("pop.wav", 1)


def test_ui_sounds_silent_by_default(server):
    base, app = server
    played = []

    class Recorder:
        def play_async(self, sound, **kwargs):
            played.append(sound)

        def stop(self):
            pass

    app.player = Recorder()
    # No explicit settings: the test fixture defaults must stay silent.
    _, timer = call(base, "POST", "/timers", {"name": "Tea", "duration_seconds": 180})
    call(base, "DELETE", f"/timers/{timer['id']}")
    assert played == []


def test_ui_sounds_disabled_by_setting(server):
    base, app = server
    played = []

    class Recorder:
        def play_async(self, sound, **kwargs):
            played.append(sound)

        def stop(self):
            pass

    app.player = Recorder()
    app.settings["ui_add_sound"] = "ding.wav"
    app.settings["ui_delete_sound"] = "pop.wav"
    app.settings["ui_sounds_enabled"] = False
    _, timer = call(base, "POST", "/timers", {"name": "Tea", "duration_seconds": 180})
    call(base, "DELETE", f"/timers/{timer['id']}")
    _, alarm = call(base, "POST", "/alarms", {"name": "Wake", "time": "07:30", "repeat": "daily"})
    call(base, "DELETE", f"/alarms/{alarm['id']}")
    assert played == []
    # Re-enabling restores the feedback sounds.
    app.settings["ui_sounds_enabled"] = True
    _, timer = call(base, "POST", "/timers", {"name": "Tea", "duration_seconds": 180})
    assert played == ["ding.wav"]

"""Tests for atomic persistence, backup recovery and settings validation."""

import pytest
from timers_and_alarms.model import State, Timer
from timers_and_alarms.store import validate_settings


def test_state_roundtrip_and_no_temp_files(store):
    state = State(timers=[Timer(id="t1", name="Pasta", duration_seconds=600, ends_at=123.0, created_at=1.0)])
    store.save_state(state)
    loaded = store.load_state()
    assert loaded.timers[0].name == "Pasta"
    assert loaded.timers[0].ends_at == 123.0
    leftovers = [p.name for p in store.state_dir.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_corrupt_state_recovers_from_backup(store):
    store.save_state(State(timers=[Timer(id="t1", name="A", duration_seconds=60, created_at=1.0)]))
    store.save_state(State(timers=[Timer(id="t2", name="B", duration_seconds=60, created_at=2.0)]))
    # .bak now holds the first save; corrupt the main file.
    store.state_path.write_text("{ not json", encoding="utf-8")
    loaded = store.load_state()
    assert loaded.timers[0].id == "t1"  # previous good copy


def test_corrupt_state_and_backup_raises(store):
    store.save_state(State())
    store.state_path.write_text("{ broken", encoding="utf-8")
    store.state_path.with_suffix(".json.bak").write_text("{ also broken", encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt"):
        store.load_state()


def test_unknown_schema_is_refused(store):
    store.state_path.parent.mkdir(parents=True, exist_ok=True)
    store.state_path.write_text('{"schema": 99, "timers": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="schema"):
        store.load_state()


def test_backup_state_rotation_keeps_last_10(store):
    store.save_state(State())
    store.backups_dir.mkdir(parents=True, exist_ok=True)
    for i in range(12):
        (store.backups_dir / f"state-20260101-0000{i:02d}.json").write_text("{}", encoding="utf-8")
    created = store.backup_state()
    assert created is not None and created.exists()
    remaining = sorted(store.backups_dir.glob("state-*.json"))
    assert len(remaining) == 10


def test_settings_roundtrip_and_defaults(store):
    assert store.load_settings()["port"] == 8788
    store.save_settings({**store.load_settings(), "volume_percent": 42})
    assert store.load_settings()["volume_percent"] == 42


def test_validate_settings_rejects_bad_values():
    base = {"volume_percent": 80, "missed_policy": "immediate", "language": "en", "port": 8788, "default_timer_sound": "beep", "default_alarm_sound": "beep", "ring_repeats": 10, "max_ring_seconds": 60, "fade_in": False, "fade_in_seconds": 3, "missed_limit_minutes": 15}
    assert validate_settings({"volume_percent": 10}, base)["volume_percent"] == 10
    assert validate_settings({"ui_sounds_enabled": False}, base)["ui_sounds_enabled"] is False
    for bad in ({"nope": 1}, {"volume_percent": 101}, {"missed_policy": "sometimes"}, {"language": "de"}, {"fade_in": "yes"}, {"ui_sounds_enabled": "yes"}, {"port": 0}):
        with pytest.raises(ValueError):
            validate_settings(bad, base)

"""Atomic JSON persistence for state and settings.

Writes go to a temporary file in the same directory, are fsync()ed and
rename()d over the target, so a crash can never leave a half-written
document. The previous good copy is kept as ``<name>.bak``; if the main
file is corrupt at load time, the backup is used and the incident logged.
``backup_state()`` snapshots the state into ``backups/`` (last 10 kept),
used before import-replace.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import tempfile
import time
from pathlib import Path

from .model import DEFAULT_SETTINGS, State

log = logging.getLogger(__name__)


def config_dir() -> Path:
    override = os.environ.get("TIMERS_AND_ALARMS_CONFIG_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "timers-and-alarms"


def state_dir() -> Path:
    override = os.environ.get("TIMERS_AND_ALARMS_STATE_DIR")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "share")
    return base / "timers-and-alarms"


def sounds_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("TIMERS_AND_ALARMS_SOUNDS_DIR")
    if env:
        dirs.append(Path(env))
    dirs.append(state_dir() / "sounds")
    repo_package = Path(__file__).resolve().parents[2] / "package" / "contents" / "sounds"
    dirs.append(repo_package)
    return dirs


def list_sounds() -> list[str]:
    """Available built-in sound names (unique .wav stems, sorted)."""
    names: set[str] = set()
    for directory in sounds_dirs():
        if directory.is_dir():
            for path in directory.glob("*.wav"):
                names.add(path.stem)
    return sorted(names)


def resolve_sound(name: str) -> Path:
    """Resolve a sound name/path: absolute paths pass through, bare names
    are looked up in the known sound directories with a ``.wav`` suffix."""
    candidate = Path(name)
    if candidate.is_absolute():
        if candidate.exists():
            return candidate
        raise FileNotFoundError(f"sound not found: {name}")
    for directory in sounds_dirs():
        for suffix in ("", ".wav"):
            path = directory / f"{name}{suffix}"
            if path.exists():
                return path
    raise FileNotFoundError(f"sound not found: {name}")


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def _read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


class Store:
    def __init__(self, cfg_dir: Path | None = None, st_dir: Path | None = None):
        self.config_dir = cfg_dir or config_dir()
        self.state_dir = st_dir or state_dir()
        self.state_path = self.state_dir / "state.json"
        self.settings_path = self.config_dir / "config.json"
        self.backups_dir = self.state_dir / "backups"

    # -- state ---------------------------------------------------------------

    def load_state(self) -> State:
        if not self.state_path.exists():
            return State()
        try:
            return State.from_dict(_read_json(self.state_path))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            backup = self.state_path.with_suffix(".json.bak")
            if backup.exists():
                try:
                    state = State.from_dict(_read_json(backup))
                    log.warning("state file corrupt (%s); recovered from %s", exc, backup)
                    return state
                except (OSError, ValueError, KeyError, TypeError) as backup_exc:
                    log.error("state backup also unreadable: %s", backup_exc)
            raise ValueError(f"state file is corrupt and no usable backup exists: {exc}") from exc

    def save_state(self, state: State) -> None:
        if self.state_path.exists():
            shutil.copyfile(self.state_path, self.state_path.with_suffix(".json.bak"))
        _atomic_write_json(self.state_path, state.to_dict())

    def backup_state(self) -> Path | None:
        if not self.state_path.exists():
            return None
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = self.backups_dir / f"state-{stamp}.json"
        shutil.copyfile(self.state_path, target)
        backups = sorted(self.backups_dir.glob("state-*.json"))
        for old in backups[:-10]:
            old.unlink(missing_ok=True)
        return target

    # -- settings --------------------------------------------------------------

    def load_settings(self) -> dict:
        settings = dict(DEFAULT_SETTINGS)
        if self.settings_path.exists():
            try:
                stored = _read_json(self.settings_path)
            except (OSError, ValueError) as exc:
                log.warning("settings file unreadable (%s); using defaults", exc)
                return settings
            for key in DEFAULT_SETTINGS:
                if key in stored:
                    settings[key] = stored[key]
        return settings

    def save_settings(self, settings: dict) -> None:
        _atomic_write_json(self.settings_path, settings)


def validate_settings(raw: dict, base: dict) -> dict:
    """Merge `raw` into `base`, validating every known key."""
    settings = dict(base)
    if not isinstance(raw, dict):
        raise ValueError("settings must be an object")
    for key, value in raw.items():
        if key not in DEFAULT_SETTINGS:
            raise ValueError(f"unknown setting: {key}")
        settings[key] = _validate_setting(key, value)
    return settings


def _validate_setting(key: str, value: object):
    if key in ("default_timer_sound", "default_alarm_sound"):
        if not isinstance(value, str) or not value:
            raise ValueError(f"{key} must be a non-empty string")
        return value
    if key in ("ui_add_sound", "ui_delete_sound"):
        if not isinstance(value, str):
            raise ValueError(f"{key} must be a string")
        return value
    if key == "volume_percent":
        return _int_in_range(key, value, 0, 100)
    if key == "ring_repeats":
        return _int_in_range(key, value, 0, 10000)
    if key == "max_ring_seconds":
        return _int_in_range(key, value, 1, 3600)
    if key in ("fade_in", "ui_sounds_enabled"):
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be a boolean")
        return value
    if key == "fade_in_seconds":
        return _int_in_range(key, value, 0, 60)
    if key == "missed_policy":
        if value not in ("immediate", "within_limit", "silent"):
            raise ValueError("missed_policy must be immediate, within_limit or silent")
        return value
    if key == "missed_limit_minutes":
        return _int_in_range(key, value, 0, 100000)
    if key == "language":
        if value not in ("en", "pl"):
            raise ValueError("language must be en or pl")
        return value
    if key == "port":
        return _int_in_range(key, value, 1, 65535)
    return value


def _int_in_range(key: str, value: object, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a number")
    number = int(value)
    if not low <= number <= high:
        raise ValueError(f"{key} must be between {low} and {high}")
    return number

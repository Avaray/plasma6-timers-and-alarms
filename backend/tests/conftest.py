"""Shared test fixtures: fake clock, temporary store, App factory."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from timers_and_alarms.model import DEFAULT_SETTINGS, State
from timers_and_alarms.server import App
from timers_and_alarms.store import Store


class FakeClock:
    def __init__(self, start: float = 1_700_000_000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


@pytest.fixture()
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture()
def store(tmp_path) -> Store:
    return Store(cfg_dir=tmp_path / "config", st_dir=tmp_path / "state")


@pytest.fixture()
def state() -> State:
    return State()


@pytest.fixture()
def settings() -> dict:
    # Tests must never emit audio: silence the UI add/delete sounds
    # (their product defaults play chrono-fretless-t2.wav). Tests that
    # exercise UI sounds stub the player and set them explicitly.
    return {**DEFAULT_SETTINGS, "ui_add_sound": "", "ui_delete_sound": ""}


@pytest.fixture()
def app(store, state, settings, clock):
    events = []
    application = App(store, state, settings, clock, notify_enabled=False, on_event=events.append)
    application.events = events  # convenience for assertions
    return application

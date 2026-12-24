"""Sound chain + fade-in rendering and notify-send wrapper tests."""

import array
import subprocess
import wave

import pytest
from timers_and_alarms import notify as notify_module
from timers_and_alarms import sound as sound_module
from timers_and_alarms.sound import SoundError, render_fade_in


def write_wav(path, seconds=1.0, rate=8000):
    frames = array.array("h", [12000] * int(rate * seconds))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames.tobytes())
    return path


def read_wav(path):
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        frames = array.array("h")
        frames.frombytes(handle.readframes(handle.getnframes()))
    return rate, frames


def test_fade_in_ramp_starts_at_zero_and_reaches_full(tmp_path):
    source = write_wav(tmp_path / "in.wav", seconds=2.0)
    dest = tmp_path / "out.wav"
    render_fade_in(source, dest, ramp_seconds=1.0)
    rate, samples = read_wav(dest)
    assert len(samples) == 16000
    assert samples[0] == 0
    assert samples[rate - 1] == pytest.approx(12000, abs=2)  # end of ramp ~= full
    assert samples[-1] == 12000  # after ramp: untouched
    # Gain grows monotonically through the ramp.
    assert 0 < samples[rate // 4] < samples[rate // 2] < samples[3 * rate // 4]


def test_fade_in_zero_ramp_copies(tmp_path):
    source = write_wav(tmp_path / "in.wav")
    dest = tmp_path / "out.wav"
    render_fade_in(source, dest, ramp_seconds=0)
    assert dest.read_bytes() == source.read_bytes()


def test_player_chain_prefers_paplay_then_pw_play(monkeypatch, tmp_path):
    path = write_wav(tmp_path / "x.wav")
    monkeypatch.setattr(sound_module.shutil, "which", lambda name: "/usr/bin/paplay")
    assert sound_module._player_command(path, 50)[0] == "paplay"
    monkeypatch.setattr(sound_module.shutil, "which", lambda name: "/usr/bin/pw-play" if name == "pw-play" else None)
    assert sound_module._player_command(path, 50)[0] == "pw-play"
    monkeypatch.setattr(sound_module.shutil, "which", lambda name: None)
    with pytest.raises(SoundError):
        sound_module._player_command(path, 50)


def _force_subprocess(monkeypatch):
    def no_dbus(*_args, **_kwargs):
        raise notify_module.NotifyError("no dbus")

    monkeypatch.setattr(notify_module, "_send_via_dbus", no_dbus)


def test_notify_missing_binary_raises_clear_error(monkeypatch):
    _force_subprocess(monkeypatch)

    def raising_run(*_args, **_kwargs):
        raise FileNotFoundError("no notify-send")

    monkeypatch.setattr(notify_module.subprocess, "run", raising_run)
    with pytest.raises(notify_module.NotifyError, match="notify-send"):
        notify_module.send("Summary", "Body", [("stop", "Stop")])


def test_notify_returns_chosen_action(monkeypatch):
    _force_subprocess(monkeypatch)
    captured = {}

    class Result:
        stdout = "ext1\n"
        returncode = 0

    def fake_run(command, **kwargs):
        captured["command"] = command
        return Result()

    monkeypatch.setattr(notify_module.subprocess, "run", fake_run)
    chosen = notify_module.send("Tea", "Timer finished", [("stop", "Stop"), ("ext1", "+1 min")])
    assert chosen == "ext1"
    assert "--action=ext1=+1 min" in captured["command"]
    assert "--wait" in captured["command"]
    assert "--app-name=Timers and Alarms" in captured["command"]
    assert "--icon=io.github.avaray.timersandalarms-symbolic" in captured["command"]


def test_notify_wait_timeout_returns_none(monkeypatch):
    _force_subprocess(monkeypatch)

    def timing_out_run(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("notify-send", 5)

    monkeypatch.setattr(notify_module.subprocess, "run", timing_out_run)
    assert notify_module.send("Tea", "Timer finished", [("stop", "Stop")], timeout_seconds=5) is None


def test_notify_prefers_dbus(monkeypatch):
    monkeypatch.setattr(notify_module, "_send_via_dbus", lambda *a, **k: "ext1")

    def no_subprocess(*_args, **_kwargs):
        raise AssertionError("subprocess fallback must not run")

    monkeypatch.setattr(notify_module.subprocess, "run", no_subprocess)
    assert notify_module.send("Tea", "Timer finished", [("stop", "Stop")]) == "ext1"

"""Sound playback: paplay/pw-play/aplay chain, volume, fade-in.

Failures raise SoundError; callers log them and carry on — a broken
player must never break scheduling. Fade-in is rendered into a temporary
WAV (gain ramp over the first seconds) because players cannot ramp
volume mid-stream.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

from .store import resolve_sound

log = logging.getLogger(__name__)


class SoundError(RuntimeError):
    pass


def render_fade_in(source: Path, dest: Path, ramp_seconds: float) -> Path:
    """Write `dest` as `source` with a 0→1 gain ramp over the first seconds."""
    with wave.open(str(source), "rb") as src:
        params = src.getparams()
        frames = src.readframes(src.getnframes())
    if ramp_seconds <= 0 or params.framerate <= 0:
        shutil.copyfile(source, dest)
        return dest
    sample_width = params.sampwidth
    if sample_width != 2:
        shutil.copyfile(source, dest)
        return dest
    import array

    samples = array.array("h")
    samples.frombytes(frames)
    if params.nchannels > 1:
        samples = samples[:: params.nchannels]  # mono mixdown is enough for the ramp copy
    ramp_frames = int(params.framerate * ramp_seconds)
    out = array.array("h", bytes(2 * len(samples)))
    for i, value in enumerate(samples):
        gain = 1.0 if i >= ramp_frames else i / max(1, ramp_frames)
        out[i] = int(value * gain)
    with wave.open(str(dest), "wb") as dst:
        dst.setnchannels(1)
        dst.setsampwidth(2)
        dst.setframerate(params.framerate)
        dst.writeframes(out.tobytes())
    return dest


def _player_command(path: Path, volume_percent: int) -> list[str]:
    volume = max(0, min(100, volume_percent))
    if shutil.which("paplay"):
        return ["paplay", f"--volume={round(volume / 100 * 65536)}", str(path)]
    if shutil.which("pw-play"):
        return ["pw-play", f"--volume={volume / 100:.2f}", str(path)]
    if shutil.which("aplay"):
        return ["aplay", "-q", str(path)]
    raise SoundError("no sound player available (paplay, pw-play or aplay)")


class SoundPlayer:
    """One sound at a time: a new play_async supersedes the previous
    playback. Superseding bumps a generation counter (under a lock, so
    checking the generation and spawning the player process are atomic
    with respect to stop()); a superseded worker thread can therefore
    never respawn its process and overlap the new sound.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._generation = 0
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None

    def _is_current(self, generation: int) -> bool:
        with self._lock:
            return generation == self._generation

    def _terminate_process(self, proc: subprocess.Popen | None) -> None:
        if proc is not None and proc.poll() is None:
            proc.terminate()

    def play_async(self, sound: str, *, volume_percent: int, repeats: int, max_seconds: float, fade_in: bool = False, fade_in_seconds: float = 3) -> None:
        with self._lock:
            self._generation += 1
            generation = self._generation
            proc = self._process
        self._terminate_process(proc)
        self._thread = threading.Thread(
            target=self._play_loop,
            args=(sound, generation),
            kwargs={
                "volume_percent": volume_percent,
                "repeats": repeats,
                "max_seconds": max_seconds,
                "fade_in": fade_in,
                "fade_in_seconds": fade_in_seconds,
            },
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._generation += 1
            proc = self._process
        self._terminate_process(proc)

    def _play_loop(self, sound: str, generation: int, *, volume_percent: int, repeats: int, max_seconds: float, fade_in: bool, fade_in_seconds: float) -> None:
        try:
            path = resolve_sound(sound)
        except FileNotFoundError as exc:
            log.warning("sound unavailable: %s", exc)
            return
        playable = path
        tmp_dir = None
        proc: subprocess.Popen | None = None
        if fade_in:
            try:
                tmp_dir = tempfile.TemporaryDirectory(prefix="timers-fade-")
                playable = render_fade_in(path, Path(tmp_dir.name) / path.name, fade_in_seconds)
            except (OSError, wave.Error) as exc:
                log.warning("fade-in render failed (%s); playing original", exc)
                playable = path
        try:
            if not self._is_current(generation):
                return
            deadline = time.monotonic() + max(0.1, max_seconds)
            played = 0
            while self._is_current(generation) and time.monotonic() < deadline:
                if repeats > 0 and played >= repeats:
                    break
                try:
                    command = _player_command(playable, volume_percent)
                except SoundError as exc:
                    log.warning("sound playback failed: %s", exc)
                    return
                # Wait for a superseded process to actually exit before
                # spawning ours (terminate() is asynchronous): sounds
                # must never overlap, not even briefly.
                with self._lock:
                    previous = self._process
                if previous is not None and previous is not proc and previous.poll() is None:
                    previous.terminate()
                    wait_deadline = time.monotonic() + 1.0
                    while previous.poll() is None and time.monotonic() < wait_deadline:
                        time.sleep(0.01)
                with self._lock:
                    if generation != self._generation:
                        return
                    try:
                        proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except OSError as exc:
                        log.warning("sound playback failed: %s", exc)
                        return
                    self._process = proc
                while proc.poll() is None:
                    if not self._is_current(generation) or time.monotonic() >= deadline:
                        proc.terminate()
                        break
                    time.sleep(0.05)
                played += 1
        finally:
            with self._lock:
                if self._process is proc:
                    self._process = None
            self._terminate_process(proc)
            if tmp_dir is not None:
                tmp_dir.cleanup()

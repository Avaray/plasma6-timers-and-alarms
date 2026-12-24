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
    """Plays queued rings on a worker thread; one sound at a time."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._process: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None

    def play_async(self, sound: str, *, volume_percent: int, repeats: int, max_seconds: float, fade_in: bool = False, fade_in_seconds: float = 3) -> None:
        self.stop()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._play_loop,
            args=(sound,),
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
        self._stop.set()
        proc = self._process
        if proc is not None and proc.poll() is None:
            proc.terminate()

    def _play_loop(self, sound: str, *, volume_percent: int, repeats: int, max_seconds: float, fade_in: bool, fade_in_seconds: float) -> None:
        try:
            path = resolve_sound(sound)
        except FileNotFoundError as exc:
            log.warning("sound unavailable: %s", exc)
            return
        playable = path
        tmp_dir = None
        if fade_in:
            try:
                tmp_dir = tempfile.TemporaryDirectory(prefix="timers-fade-")
                playable = render_fade_in(path, Path(tmp_dir.name) / path.name, fade_in_seconds)
            except (OSError, wave.Error) as exc:
                log.warning("fade-in render failed (%s); playing original", exc)
                playable = path
        try:
            deadline = time.monotonic() + max(0.1, max_seconds)
            played = 0
            while not self._stop.is_set() and time.monotonic() < deadline:
                if repeats > 0 and played >= repeats:
                    break
                try:
                    command = _player_command(playable, volume_percent)
                    self._process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except (SoundError, OSError) as exc:
                    log.warning("sound playback failed: %s", exc)
                    return
                while self._process.poll() is None:
                    if self._stop.is_set() or time.monotonic() >= deadline:
                        self._process.terminate()
                        break
                    time.sleep(0.05)
                played += 1
        finally:
            if self._process is not None and self._process.poll() is None:
                self._process.terminate()
            if tmp_dir is not None:
                tmp_dir.cleanup()

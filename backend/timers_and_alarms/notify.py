"""System notifications via `notify-send --wait`.

One KDE notification per firing, with *Stop* and extend actions. The
chosen action key is printed to stdout by notify-send. This keeps the
backend stdlib-only (no D-Bus main loop needed just to receive
ActionInvoked) while KDE renders and answers the notification natively.
"""

from __future__ import annotations

import logging
import subprocess

log = logging.getLogger(__name__)


class NotifyError(RuntimeError):
    pass


def send(summary: str, body: str, actions: list[tuple[str, str]], timeout_ms: int = 0) -> str | None:
    """Show a notification; return the chosen action key or None.

    `timeout_ms` 0 means the notification does not expire on its own
    (ringing items stay until dismissed or acted on).
    """
    command = [
        "notify-send",
        "--wait",
        f"--expire-time={timeout_ms}",
        "--app-name=Timers and Alarms",
        # Symbolic stopwatch from the icon theme: KDE tints symbolic
        # icons to match the theme; our currentColor SVG renders black
        # in notifications (app icons are not mask-tinted there).
        "--icon=chronometer-symbolic",
    ]
    for key, label in actions:
        command.append(f"--action={key}={label}")
    command += [summary, body]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=None, check=False)
    except FileNotFoundError as exc:
        raise NotifyError("notify-send is not available") from exc
    except OSError as exc:
        raise NotifyError(f"notify-send failed: {exc}") from exc
    chosen = result.stdout.strip().splitlines()
    return chosen[0].strip() if chosen and chosen[0].strip() else None

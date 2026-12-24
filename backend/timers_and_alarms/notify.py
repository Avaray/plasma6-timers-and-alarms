"""System notifications.

Primary path: a direct ``org.freedesktop.Notifications`` D-Bus call via
Gio. We get the notification id back and listen for ``ActionInvoked`` /
``NotificationClosed`` ourselves, so dismissing or closing the
notification acknowledges the firing immediately. (The
``notify-send --wait`` subprocess sometimes never returns when KDE
closes the notification — orphaned clients were observed leaving
firings unacknowledged until a client-side timeout killed them.)

Fallback: ``notify-send --wait`` subprocess, used when Gio or the
session bus is unavailable. The chosen action key is printed to stdout
by notify-send. This keeps the backend stdlib-only apart from the
optional Gio binding.
"""

from __future__ import annotations

import contextlib
import logging
import subprocess
import time

log = logging.getLogger(__name__)

APP_NAME = "Timers and Alarms"
ICON_NAME = "io.github.avaray.timersandalarms-symbolic"


class NotifyError(RuntimeError):
    pass


def send(summary: str, body: str, actions: list[tuple[str, str]], timeout_ms: int = 0, timeout_seconds: float | None = None) -> str | None:
    """Show a notification; return the chosen action key or None.

    `timeout_ms` 0 means the notification does not expire on its own
    (ringing items stay until dismissed or acted on). `timeout_seconds`
    caps how long this call waits anyway; on timeout the notification
    is closed and None (dismissed/acknowledged) is returned.
    """
    try:
        return _send_via_dbus(summary, body, actions, timeout_seconds)
    except NotifyError:
        return _send_via_subprocess(summary, body, actions, timeout_ms, timeout_seconds)
    except Exception:
        # _send_via_dbus converts post-Notify failures to None itself, so
        # reaching here means nothing was shown yet.
        log.exception("D-Bus notification failed unexpectedly; falling back to notify-send")
        return _send_via_subprocess(summary, body, actions, timeout_ms, timeout_seconds)


def _send_via_dbus(summary: str, body: str, actions: list[tuple[str, str]], timeout_seconds: float | None) -> str | None:
    try:
        from gi.repository import Gio, GLib
    except ImportError as exc:
        raise NotifyError(f"Gio unavailable: {exc}") from exc

    # Own main context for this thread: signal delivery happens on the
    # thread-default context, and we pump it manually below.
    context = GLib.MainContext()
    context.push_thread_default()
    connection = None
    subs: list[int] = []
    notification_id = 0
    try:
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except Exception as exc:
            raise NotifyError(f"no session bus: {exc}") from exc

        state: dict = {"action": None, "done": False, "id": 0}

        def on_action_invoked(_conn, _sender, _path, _iface, _signal, parameters, _data):
            if parameters.get_child_value(0).get_uint32() == state["id"]:
                state["action"] = parameters.get_child_value(1).get_string()
                state["done"] = True

        def on_notification_closed(_conn, _sender, _path, _iface, _signal, parameters, _data):
            if parameters.get_child_value(0).get_uint32() == state["id"]:
                state["done"] = True

        subs = [
            connection.signal_subscribe(
                "org.freedesktop.Notifications", "org.freedesktop.Notifications",
                "ActionInvoked", "/org/freedesktop/Notifications", None,
                Gio.DBusSignalFlags.NONE, on_action_invoked, None,
            ),
            connection.signal_subscribe(
                "org.freedesktop.Notifications", "org.freedesktop.Notifications",
                "NotificationClosed", "/org/freedesktop/Notifications", None,
                Gio.DBusSignalFlags.NONE, on_notification_closed, None,
            ),
        ]

        flat_actions: list[str] = []
        for key, label in actions:
            flat_actions += [key, label]
        try:
            result = connection.call_sync(
                "org.freedesktop.Notifications",
                "/org/freedesktop/Notifications",
                "org.freedesktop.Notifications",
                "Notify",
                GLib.Variant("(susssasa{sv}i)", (APP_NAME, 0, ICON_NAME, summary, body, flat_actions, {}, -1)),
                None,
                Gio.DBusCallFlags.NONE,
                10000,
                None,
            )
        except Exception as exc:
            raise NotifyError(f"D-Bus Notify failed: {exc}") from exc
        notification_id = result.get_child_value(0).get_uint32()
        state["id"] = notification_id
        log.info("notification shown id=%s summary=%r", notification_id, summary)

        try:
            deadline = time.monotonic() + timeout_seconds if timeout_seconds else None
            while not state["done"]:
                while context.pending():
                    context.iteration(False)
                if state["done"]:
                    break
                if deadline is not None and time.monotonic() >= deadline:
                    log.warning("notification id=%s wait timed out; treating as dismissed", notification_id)
                    break
                time.sleep(0.01)
        except Exception:
            log.exception("notification wait failed for id=%s; treating as dismissed", notification_id)
            return None
        log.info("notification resolved id=%s action=%r", notification_id, state["action"])
        return state["action"]
    finally:
        if connection is not None:
            for sub_id in subs:
                with contextlib.suppress(Exception):
                    connection.signal_unsubscribe(sub_id)
            if notification_id:
                # Already closed by the server (action/dismiss) — fine.
                with contextlib.suppress(Exception):
                    connection.call_sync(
                        "org.freedesktop.Notifications",
                        "/org/freedesktop/Notifications",
                        "org.freedesktop.Notifications",
                        "CloseNotification",
                        GLib.Variant("(u)", (notification_id,)),
                        None,
                        Gio.DBusCallFlags.NONE,
                        5000,
                        None,
                    )
        context.pop_thread_default()


def _send_via_subprocess(summary: str, body: str, actions: list[tuple[str, str]], timeout_ms: int = 0, timeout_seconds: float | None = None) -> str | None:
    command = [
        "notify-send",
        "--wait",
        f"--expire-time={timeout_ms}",
        f"--app-name={APP_NAME}",
        f"--icon={ICON_NAME}",
    ]
    for key, label in actions:
        command.append(f"--action={key}={label}")
    command += [summary, body]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout_seconds, check=False)
    except subprocess.TimeoutExpired:
        log.warning("notification wait timed out; treating as dismissed")
        return None
    except FileNotFoundError as exc:
        raise NotifyError("notify-send is not available") from exc
    except OSError as exc:
        raise NotifyError(f"notify-send failed: {exc}") from exc
    chosen = result.stdout.strip().splitlines()
    return chosen[0].strip() if chosen and chosen[0].strip() else None

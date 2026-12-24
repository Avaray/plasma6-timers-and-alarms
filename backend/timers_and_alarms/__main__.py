"""Entry point: `serve` runs the backend; other subcommands are the CLI.

The CLI talks to the same HTTP API as the widget. There is deliberately
no file-only mode: if the backend is down, the CLI says so instead of
maintaining a second, divergent state.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

from .model import DEFAULT_SETTINGS, now_epoch
from .server import App, make_server
from .store import Store

DEFAULT_BASE_URL = "http://127.0.0.1:8788"


def base_url() -> str:
    return os.environ.get("TIMERS_AND_ALARMS_URL", DEFAULT_BASE_URL).rstrip("/")


def _request(method: str, path: str, payload: dict | None = None) -> dict:
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(base_url() + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read().decode("utf-8")).get("error", str(exc))
        except (ValueError, UnicodeDecodeError):
            message = str(exc)
        raise SystemExit(f"error: {message}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"error: backend is not reachable at {base_url()} ({exc.reason}). Start it with: timers-and-alarms serve") from exc


def _resolve(kind: str, prefix: str) -> str:
    state = _request("GET", "/state")["state"]
    items = state["timers"] if kind == "timer" else state["alarms"]
    exact = [i for i in items if i["id"] == prefix]
    if exact:
        return exact[0]["id"]
    matches = [i for i in items if i["id"].startswith(prefix)]
    if len(matches) == 1:
        return matches[0]["id"]
    if not matches:
        raise SystemExit(f"error: no {kind} with id {prefix!r}")
    raise SystemExit(f"error: ambiguous {kind} id prefix: {prefix!r}")


def _resolve_any(prefix: str) -> tuple[str, str]:
    """Resolve an id/prefix against timers and alarms (flat CLI commands)."""
    state = _request("GET", "/state")["state"]
    found = []
    for kind, items in (("timer", state["timers"]), ("alarm", state["alarms"])):
        for item in items:
            if item["id"] == prefix:
                return kind, item["id"]
            if item["id"].startswith(prefix):
                found.append((kind, item["id"]))
    if len(found) == 1:
        return found[0]
    if not found:
        raise SystemExit(f"error: no timer or alarm with id {prefix!r}")
    raise SystemExit(f"error: ambiguous id prefix: {prefix!r}")


def _fmt_remaining(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _cmd_list(_args) -> int:
    state = _request("GET", "/state")["state"]
    now = now_epoch()
    if state["timers"]:
        print("Timers:")
        for timer in state["timers"]:
            line = f"  {timer['id']}  {timer['status']}"
            if timer["status"] == "running" and timer["ends_at"]:
                line += f"  {_fmt_remaining(timer['ends_at'] - now)} left"
            elif timer["status"] == "paused" and timer["remaining_seconds"]:
                line += f"  {_fmt_remaining(timer['remaining_seconds'])} left (paused)"
            if timer["name"]:
                line += f"  {timer['name']}"
            print(line)
    if state["alarms"]:
        print("Alarms:")
        for alarm in state["alarms"]:
            state_word = "on " if alarm["enabled"] else "off"
            when = (alarm["date"] + " " if alarm.get("date") else "") + alarm["time"]
            repeat = alarm["repeat"] if alarm["repeat"] != "custom" else f"custom({','.join(str(d) for d in alarm['weekdays'])})"
            line = f"  {alarm['id']}  {state_word} {when}  {repeat}"
            if alarm["name"]:
                line += f"  {alarm['name']}"
            print(line)
    if not state["timers"] and not state["alarms"]:
        print("No timers or alarms.")
    return 0


def _cmd_timer_add(args) -> int:
    payload = {"duration": args.duration, "name": args.name or ""}
    if args.sound:
        payload["sound"] = args.sound
    created = _request("POST", "/timers", payload)
    print(created["id"])
    return 0


def _cmd_alarm_add(args) -> int:
    date_value = None
    time_value = args.when
    if " " in args.when:
        date_value, time_value = args.when.split(" ", 1)
    payload = {
        "time": time_value,
        "date": date_value,
        "name": args.name or "",
        "repeat": args.repeat or "once",
    }
    if args.weekdays:
        names = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
        try:
            payload["weekdays"] = [names[d.strip().lower()] for d in args.weekdays.split(",") if d.strip()]
        except KeyError as exc:
            raise SystemExit(f"error: unknown weekday: {exc.args[0]!r}") from exc
        payload["repeat"] = "custom"
    if args.sound:
        payload["sound"] = args.sound
    created = _request("POST", "/alarms", payload)
    print(created["id"])
    return 0


def _cmd_action(kind: str, action: str, args) -> int:
    item_id = _resolve(kind, args.id)
    payload = {}
    if action == "extend":
        payload = {"duration": args.duration}
    result = _request("POST", f"/{'timers' if kind == 'timer' else 'alarms'}/{item_id}/{action}", payload)
    print(result.get("id", item_id))
    return 0


def _cmd_remove(kind: str, args) -> int:
    item_id = _resolve(kind, args.id)
    _request("DELETE", f"/{'timers' if kind == 'timer' else 'alarms'}/{item_id}")
    return 0


def _cmd_export(args) -> int:
    document = _request("GET", "/export")
    Path(args.path).write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def _cmd_import(args) -> int:
    try:
        document = json.loads(Path(args.path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"error: cannot read import file: {exc}") from exc
    _request("POST", "/import", {"document": document, "mode": args.mode})
    return 0


def serve() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    store = Store()
    settings = store.load_settings()
    try:
        state = store.load_state()
    except ValueError as exc:
        logging.error("%s", exc)
        return 1
    app = App(store, state, settings, now_epoch)
    if app.fill_missing_names():  # legacy items stored before names were required
        app.save_state()
    port = int(settings.get("port", DEFAULT_SETTINGS["port"]))
    try:
        server = make_server("127.0.0.1", port, app)
    except OSError as exc:
        logging.error("cannot bind 127.0.0.1:%s: %s", port, exc)
        return 1
    stop = threading.Event()

    def _handle_signal(_signum, _frame):
        # serve_forever() blocks the main thread, so shutdown must come from
        # another thread; otherwise systemd has to SIGKILL us after 90 s.
        stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    def _loop():
        while not stop.is_set():
            try:
                app.tick_once()
            except Exception:  # scheduler loop must survive any single failure
                logging.exception("scheduler tick failed")
            stop.wait(0.25)

    thread = threading.Thread(target=_loop, daemon=True)
    logging.info("timers-and-alarms backend listening on 127.0.0.1:%s", port)
    thread.start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.shutdown()
        app.player.stop()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="timers-and-alarms",
        description="Timers and alarms backend and CLI (shared state with the widget).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="run the backend service (used by systemd)")
    sub.add_parser("list", help="list timers and alarms")

    timer = sub.add_parser("timer", help="manage timers")
    timer_sub = timer.add_subparsers(dest="timer_command", required=True)
    add = timer_sub.add_parser("add", help="start a timer, e.g. `timer add 10m --name Pasta`")
    add.add_argument("duration", help="duration: 90s, 10m, 2h, 1h30m")
    add.add_argument("--name", default="", help="timer name; empty generates a random two-word name")
    add.add_argument("--sound", default="")

    alarm = sub.add_parser("alarm", help="manage alarms")
    alarm_sub = alarm.add_subparsers(dest="alarm_command", required=True)
    aadd = alarm_sub.add_parser("add", help='add an alarm, e.g. `alarm add "2026-12-25 07:30"`')
    aadd.add_argument("when", help='"YYYY-MM-DD HH:MM", "HH:MM" or bare hour "HH" (e.g. 12)')
    aadd.add_argument("--name", default="", help="alarm name; empty generates a random two-word name")
    aadd.add_argument("--sound", default="")
    aadd.add_argument("--repeat", default="once", choices=["once", "daily", "weekdays", "weekends"])
    aadd.add_argument("--weekdays", default="", help="comma list: mon,tue,wed,thu,fri,sat,sun")

    for action in ("pause", "resume", "enable", "disable", "remove"):
        p = sub.add_parser(action, help=f"{action} a timer or alarm by id (prefix allowed)")
        p.add_argument("id")
        p.set_defaults(action=action)
    ext = sub.add_parser("extend", help="extend a timer or snooze an alarm by a duration")
    ext.add_argument("id")
    ext.add_argument("duration")
    ext.set_defaults(action="extend")

    sub.add_parser("stop-sound", help="stop a currently ringing sound")

    exp = sub.add_parser("export", help="export state+settings to a JSON file")
    exp.add_argument("path")
    imp = sub.add_parser("import", help="import a file previously written by `export`")
    imp.add_argument("path")
    imp.add_argument("--mode", choices=["replace", "merge"], default="replace")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "serve":
        return serve()
    if args.command == "list":
        return _cmd_list(args)
    if args.command == "timer":
        return _cmd_timer_add(args)
    if args.command == "alarm":
        return _cmd_alarm_add(args)
    if args.command == "stop-sound":
        _request("POST", "/stop-sound", {})
        return 0
    if args.command == "export":
        return _cmd_export(args)
    if args.command == "import":
        return _cmd_import(args)
    # Flat id commands: pause/resume/enable/disable/extend/remove.
    # The id is resolved against both lists (ids are globally unique).
    if args.action in ("pause", "resume"):
        item_id = _resolve("timer", args.id)
        _request("POST", f"/timers/{item_id}/{args.action}", {})
        return 0
    kind, item_id = _resolve_any(args.id)
    if args.action == "remove":
        return _cmd_remove(kind, argparse.Namespace(id=item_id))
    if args.action == "extend":
        return _cmd_action(kind, "extend", argparse.Namespace(id=item_id, duration=args.duration))
    # enable/disable: toggle only when the current state differs
    state = _request("GET", "/state")["state"]
    if kind == "alarm":
        alarm = next(a for a in state["alarms"] if a["id"] == item_id)
        if alarm["enabled"] != (args.action == "enable"):
            _request("POST", f"/alarms/{item_id}/toggle", {})
    else:
        timer = next(t for t in state["timers"] if t["id"] == item_id)
        if (timer["status"] == "disabled") != (args.action == "disable"):
            _request("POST", f"/timers/{item_id}/toggle", {})
    return 0


if __name__ == "__main__":
    sys.exit(main())

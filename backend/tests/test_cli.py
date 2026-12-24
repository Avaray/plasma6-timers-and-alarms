"""CLI smoke tests against a real loopback server (subprocess)."""

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from timers_and_alarms.server import make_server

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture()
def cli_env(app):
    httpd = make_server("127.0.0.1", 0, app)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND)
    env["TIMERS_AND_ALARMS_URL"] = f"http://127.0.0.1:{port}"
    yield env
    httpd.shutdown()


def run_cli(env, *args):
    return subprocess.run(
        [sys.executable, "-m", "timers_and_alarms", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
    )


def test_cli_timer_lifecycle(cli_env):
    added = run_cli(cli_env, "timer", "add", "10m", "--name", "Pasta")
    assert added.returncode == 0, added.stderr
    timer_id = added.stdout.strip()
    assert timer_id

    listed = run_cli(cli_env, "list")
    assert listed.returncode == 0 and "Pasta" in listed.stdout

    paused = run_cli(cli_env, "pause", timer_id[:4])
    assert paused.returncode == 0, paused.stderr
    listed = run_cli(cli_env, "list")
    assert "paused" in listed.stdout

    removed = run_cli(cli_env, "remove", timer_id[:4])
    assert removed.returncode == 0, removed.stderr
    listed = run_cli(cli_env, "list")
    assert "Pasta" not in listed.stdout


def test_cli_alarm_add_and_export_import(cli_env, tmp_path):
    added = run_cli(cli_env, "alarm", "add", "07:30", "--name", "Wake", "--weekdays", "mon,tue,wed,thu,fri")
    assert added.returncode == 0, added.stderr
    listed = run_cli(cli_env, "list")
    assert "Wake" in listed.stdout and "custom" in listed.stdout

    export_path = tmp_path / "settings.json"
    exported = run_cli(cli_env, "export", str(export_path))
    assert exported.returncode == 0 and export_path.exists()

    imported = run_cli(cli_env, "import", str(export_path), "--mode", "merge")
    assert imported.returncode == 0, imported.stderr
    listed = run_cli(cli_env, "list")
    assert listed.stdout.count("Wake") == 2


def test_cli_alarm_bare_hour_and_generated_name(cli_env):
    added = run_cli(cli_env, "alarm", "add", "12")
    assert added.returncode == 0, added.stderr
    listed = run_cli(cli_env, "list")
    assert listed.returncode == 0, listed.stderr
    line = [x for x in listed.stdout.splitlines() if added.stdout.strip() in x][0]
    assert "12:00" in line
    words = line.rsplit("  ", 1)[-1].split(" ")
    assert len(words) == 2 and all(w[:1].isupper() for w in words), listed.stdout

    added = run_cli(cli_env, "timer", "add", "90s")
    assert added.returncode == 0, added.stderr
    listed = run_cli(cli_env, "list")
    line = [x for x in listed.stdout.splitlines() if added.stdout.strip() in x][0]
    words = line.rsplit("  ", 1)[-1].split(" ")
    assert len(words) == 2 and all(w[:1].isupper() for w in words), listed.stdout


def test_cli_backend_down_is_clear_error():
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND)
    env["TIMERS_AND_ALARMS_URL"] = "http://127.0.0.1:9"
    result = run_cli(env, "list")
    assert result.returncode != 0
    assert "not reachable" in result.stderr

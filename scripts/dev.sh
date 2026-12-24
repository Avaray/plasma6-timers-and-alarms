#!/bin/sh
# Development tasks for timers-and-alarms (mirrors the sibling project).
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PY="$ROOT/backend/.venv/bin/python"

usage() {
    cat <<'EOF'
Usage: scripts/dev.sh <command> [args]

  setup           create backend/.venv and install pytest + ruff
  test [...]      run backend tests (arguments go to pytest)
  lint            ruff check + format check
  fmt             ruff format (apply)
  widget-test     headless QML/JS tests (arrives with the widget UI stage)
  widget-install  install or upgrade the Plasma widget (kpackagetool6)
  serve [...]     run the backend in the foreground (arguments pass through)
EOF
}

need_widget() {
    command -v kpackagetool6 >/dev/null 2>&1 || {
        echo "Missing kpackagetool6 (part of KDE Plasma 6)." >&2
        exit 1
    }
}

case "${1:-help}" in
setup)
    python3 -m venv "$ROOT/backend/.venv"
    "$ROOT/backend/.venv/bin/pip" install pytest ruff
    echo "Done. backend/.venv is ready."
    ;;
test)
    shift
    [ -x "$PY" ] || { echo "Missing backend/.venv. Run: scripts/dev.sh setup" >&2; exit 1; }
    PYTHONPATH="$ROOT/backend" "$PY" -m pytest "$ROOT/backend/tests" "$@"
    ;;
lint)
    [ -x "$ROOT/backend/.venv/bin/ruff" ] || { echo "Missing ruff. Run: scripts/dev.sh setup" >&2; exit 1; }
    "$ROOT/backend/.venv/bin/ruff" check "$ROOT/backend/timers_and_alarms" "$ROOT/backend/tests"
    "$ROOT/backend/.venv/bin/ruff" format --check "$ROOT/backend/timers_and_alarms" "$ROOT/backend/tests"
    ;;
fmt)
    [ -x "$ROOT/backend/.venv/bin/ruff" ] || { echo "Missing ruff. Run: scripts/dev.sh setup" >&2; exit 1; }
    "$ROOT/backend/.venv/bin/ruff" format "$ROOT/backend/timers_and_alarms" "$ROOT/backend/tests"
    ;;
widget-test)
    echo "Widget tests arrive with the widget UI stage (docs/PROJECT.md, Roadmap)."
    ;;
widget-install)
    need_widget
    kpackagetool6 --type Plasma/Applet --upgrade "$ROOT/package" \
        || kpackagetool6 --type Plasma/Applet --install "$ROOT/package"
    cat <<'MSG'

Installed. If changes are not visible, restart Plasma:
  systemctl --user restart plasma-plasmashell.service
MSG
    ;;
serve)
    shift
    PYTHONPATH="$ROOT/backend" python3 -m timers_and_alarms serve "$@"
    ;;
help | -h | --help)
    usage
    ;;
*)
    echo "Unknown command: $1" >&2
    usage >&2
    exit 1
    ;;
esac

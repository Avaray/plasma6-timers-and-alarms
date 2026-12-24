#!/bin/sh
# Install the backend/CLI, the systemd --user service and the Plasma widget.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SHARE="${XDG_DATA_HOME:-$HOME/.local/share}/timers-and-alarms"
BIN_DIR="$HOME/.local/bin"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

command -v kpackagetool6 >/dev/null 2>&1 || {
    echo "Missing kpackagetool6 (part of KDE Plasma 6)." >&2
    exit 1
}
command -v python3 >/dev/null 2>&1 || {
    echo "Missing python3." >&2
    exit 1
}
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || {
    echo "Python >= 3.11 is required." >&2
    exit 1
}

echo "[1/3] Backend + CLI -> $SHARE/backend, $BIN_DIR/timers-and-alarms"
mkdir -p "$SHARE/backend" "$SHARE/sounds" "$BIN_DIR"
rm -rf "$SHARE/backend/timers_and_alarms"
cp -r "$ROOT/backend/timers_and_alarms" "$SHARE/backend/timers_and_alarms"
cp "$ROOT/package/contents/sounds/"*.wav "$SHARE/sounds/" 2>/dev/null || true
cat > "$BIN_DIR/timers-and-alarms" <<EOF
#!/bin/sh
PYTHONPATH="$SHARE/backend\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m timers_and_alarms "\$@"
EOF
chmod +x "$BIN_DIR/timers-and-alarms"

echo "[2/3] systemd --user service"
mkdir -p "$UNIT_DIR"
cp "$ROOT/systemd/timers-and-alarms.service" "$UNIT_DIR/timers-and-alarms.service"
systemctl --user daemon-reload
systemctl --user enable --now timers-and-alarms.service

echo "[3/3] Plasma widget"
kpackagetool6 --type Plasma/Applet --upgrade "$ROOT/package" \
    || kpackagetool6 --type Plasma/Applet --install "$ROOT/package"

cat <<'MSG'

Installed. Add the "Timers and Alarms" widget to a panel, or enable it in
the system tray entries ("Configure system tray" -> "Entries").

First checks:
  timers-and-alarms list
  systemctl --user status timers-and-alarms.service
MSG

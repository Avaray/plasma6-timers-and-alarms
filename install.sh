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

command -v notify-send >/dev/null 2>&1 || echo "Warning: notify-send not found - notifications will be unavailable." >&2
command -v paplay >/dev/null 2>&1 || command -v pw-play >/dev/null 2>&1 || command -v aplay >/dev/null 2>&1 || echo "Warning: no sound player (paplay/pw-play/aplay) found - sounds will be unavailable." >&2

echo "[1/3] Backend + CLI -> $SHARE/backend, $BIN_DIR/timers-and-alarms"
mkdir -p "$SHARE/backend" "$SHARE/sounds" "$BIN_DIR"
rm -rf "$SHARE/backend/timers_and_alarms"
cp -r "$ROOT/backend/timers_and_alarms" "$SHARE/backend/timers_and_alarms"
# Sounds dir is installer-managed: replace wholesale so renamed/removed
# sounds do not linger in the sound pickers of upgraded installs.
rm -f "$SHARE/sounds/"*.wav
cp "$ROOT/package/contents/sounds/"*.wav "$SHARE/sounds/" 2>/dev/null || true
mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
cp "$ROOT/package/contents/icons/io.github.avaray.timersandalarms.svg" \
    "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps/io.github.avaray.timersandalarms.svg"
# Theme-aware variants: Breeze light/dark text colors, picked up by the
# current theme for notifications and the About page (hicolor above is
# the fallback for other themes).
for variant in breeze breeze-dark; do
    mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/icons/$variant/apps/scalable"
done
sed 's/#4A6FA5/#31363b/' "$ROOT/package/contents/icons/io.github.avaray.timersandalarms.svg" \
    > "${XDG_DATA_HOME:-$HOME/.local/share}/icons/breeze/apps/scalable/io.github.avaray.timersandalarms.svg"
sed 's/#4A6FA5/#fcfcfc/' "$ROOT/package/contents/icons/io.github.avaray.timersandalarms.svg" \
    > "${XDG_DATA_HOME:-$HOME/.local/share}/icons/breeze-dark/apps/scalable/io.github.avaray.timersandalarms.svg"
# Symbolic variant for notifications: KDE tints symbolic icons to the
# theme, while the app icon above renders our currentColor SVG black.
mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/symbolic/apps"
cp "$ROOT/package/contents/icons/io.github.avaray.timersandalarms-symbolic.svg" \
    "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/symbolic/apps/io.github.avaray.timersandalarms-symbolic.svg"
command -v gtk-update-icon-cache >/dev/null 2>&1 \
    && gtk-update-icon-cache -f "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" >/dev/null 2>&1 || true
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

# Verify the backend actually answers before declaring success.
if ! python3 - <<'PYEOF'
import json, pathlib, sys, time, urllib.request
config = pathlib.Path.home() / ".config" / "timers-and-alarms" / "config.json"
port = 8788
try:
    port = int(json.loads(config.read_text()).get("port", port))
except Exception:
    pass
deadline = time.time() + 5
while time.time() < deadline:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/summary", timeout=1) as response:
            if response.status == 200:
                print(f"Backend health check OK (127.0.0.1:{port}).")
                sys.exit(0)
    except Exception:
        time.sleep(0.5)
print("Backend did not respond on port", port, file=sys.stderr)
sys.exit(1)
PYEOF
then
    echo "Error: timers-and-alarms backend failed to start. Logs: journalctl --user -u timers-and-alarms.service" >&2
    exit 1
fi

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

#!/bin/sh
# Remove the service, backend/CLI and the widget. User data is kept by
# default; pass --purge-data to remove it too.
set -eu

SHARE="${XDG_DATA_HOME:-$HOME/.local/share}/timers-and-alarms"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/timers-and-alarms"
UNIT="$HOME/.config/systemd/user/timers-and-alarms.service"

systemctl --user disable --now timers-and-alarms.service 2>/dev/null || true
rm -f "$UNIT"
systemctl --user daemon-reload 2>/dev/null || true
rm -f "$HOME/.local/bin/timers-and-alarms"
rm -rf "$SHARE/backend" "$SHARE/sounds"
rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/icons/breeze/apps/scalable/io.github.avaray.timersandalarms.svg" \
      "${XDG_DATA_HOME:-$HOME/.local/share}/icons/breeze-dark/apps/scalable/io.github.avaray.timersandalarms.svg" \
      "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps/io.github.avaray.timersandalarms.svg" \
      "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/symbolic/apps/io.github.avaray.timersandalarms-symbolic.svg" \
      "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/actions/"timers-*-symbolic.svg

if command -v kpackagetool6 >/dev/null 2>&1; then
    kpackagetool6 --type Plasma/Applet --remove io.github.avaray.timersandalarms || true
fi

if [ "${1:-}" = "--purge-data" ]; then
    rm -rf "$SHARE" "$CONFIG_DIR"
    echo "User data removed: $SHARE, $CONFIG_DIR"
else
    echo "User data kept:    $SHARE (state, backups)"
    echo "                   $CONFIG_DIR (settings)"
    echo "Re-run with --purge-data to remove it as well."
fi
echo "Uninstalled."

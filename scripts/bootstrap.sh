#!/usr/bin/env bash
# One-command installation (curl | bash):
#   curl -fsSL https://raw.githubusercontent.com/Avaray/plasma6-timers-and-alarms/main/scripts/bootstrap.sh | bash
#
# The installation can also be pointed elsewhere without editing the file:
#   TIMERS_AND_ALARMS_REPO_URL=https://github.com/<owner>/<repo>.git bash bootstrap.sh
#
# The script clones the repo to ~/PROJECTS/plasma6-timers-and-alarms (an existing repo is updated
# via `git pull --ff-only`), then runs install.sh from that tree. The target
# directory is changed by TIMERS_AND_ALARMS_HOME.
set -euo pipefail

REPO_URL="${TIMERS_AND_ALARMS_REPO_URL:-https://github.com/Avaray/plasma6-timers-and-alarms.git}"
INSTALL_DIR="${TIMERS_AND_ALARMS_HOME:-$HOME/PROJECTS/plasma6-timers-and-alarms}"

command -v git >/dev/null 2>&1 || {
  echo "Missing 'git' command. Install git and run the installation again." >&2
  exit 1
}

if [[ -d "$INSTALL_DIR/.git" ]]; then
  echo "Updating existing repository: $INSTALL_DIR"
  git -C "$INSTALL_DIR" pull --ff-only
elif [[ -e "$INSTALL_DIR" && -n "$(ls -A "$INSTALL_DIR" 2>/dev/null)" ]]; then
  echo "Directory $INSTALL_DIR exists and is not a git repository. Abort or set a different TIMERS_AND_ALARMS_HOME." >&2
  exit 1
else
  mkdir -p "$(dirname "$INSTALL_DIR")"
  echo "Downloading repository to: $INSTALL_DIR"
  git clone "$REPO_URL" "$INSTALL_DIR"
fi

# install.sh is non-interactive (it only prints progress), so exec-ing it
# at the end is safe even when this script arrived via `curl | bash`.
exec "$INSTALL_DIR/install.sh" "$@"

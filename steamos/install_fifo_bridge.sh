#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE="${1:-cloudpc}"

mkdir -p "$HOME/.local/bin" "$HOME/.aws" "$HOME/.config/systemd/user"
cp -f "$SCRIPT_DIR/aws_creds_fifo.sh" "$SCRIPT_DIR/aws_profiles_fifo.sh" "$HOME/.local/bin/"
chmod +x "$HOME/.local/bin/aws_creds_fifo.sh" "$HOME/.local/bin/aws_profiles_fifo.sh"
cp -f "$SCRIPT_DIR/aws-profiles-fifo.service" "$SCRIPT_DIR/aws-creds-fifo@.service" "$HOME/.config/systemd/user/"

export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
systemctl --user daemon-reload
systemctl --user enable --now aws-profiles-fifo.service "aws-creds-fifo@${PROFILE}.service"
echo "Installed & started FIFO bridge for profile: $PROFILE"

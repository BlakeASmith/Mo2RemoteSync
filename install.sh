#!/usr/bin/env bash
set -euo pipefail
REPO_RAW="https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main"
MO2_ROOT="${1:-/home/deck/Games/The Midnight Ride}"
PROFILE="${2:-cloudpc}"

mkdir -p "$MO2_ROOT/plugins" "$HOME/.local/bin" "$HOME/.aws" "$HOME/.config/systemd/user"

echo "Downloading MO2 plugin -> $MO2_ROOT/plugins/mo2_cloud_sync.py"
curl -fsSL "$REPO_RAW/mo2_cloud_sync.py" -o "$MO2_ROOT/plugins/mo2_cloud_sync.py"

echo "Installing SteamOS FIFO bridge..."
curl -fsSL "$REPO_RAW/steamos/aws_creds_fifo.sh" -o "$HOME/.local/bin/aws_creds_fifo.sh"
curl -fsSL "$REPO_RAW/steamos/aws_profiles_fifo.sh" -o "$HOME/.local/bin/aws_profiles_fifo.sh"
chmod +x "$HOME/.local/bin/aws_creds_fifo.sh" "$HOME/.local/bin/aws_profiles_fifo.sh"

curl -fsSL "$REPO_RAW/steamos/aws-profiles-fifo.service" -o "$HOME/.config/systemd/user/aws-profiles-fifo.service"
curl -fsSL "$REPO_RAW/steamos/aws-creds-fifo@.service" -o "$HOME/.config/systemd/user/aws-creds-fifo@.service"

export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
systemctl --user daemon-reload
systemctl --user enable --now aws-profiles-fifo.service "aws-creds-fifo@${PROFILE}.service"

echo "Done. Restart MO2 and open Tools -> Simple Cloud Sync."

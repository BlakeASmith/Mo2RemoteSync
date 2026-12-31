#!/usr/bin/env bash
set -euo pipefail
REPO_RAW="https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main"
MO2_ROOT="${1:-/home/deck/Games/The Midnight Ride}"

# 1. Discover available AWS profiles from ~/.aws/config
mapfile -t PROFILES < <(aws configure list-profiles 2>/dev/null || true)
PROFILE=""
if [ "${#PROFILES[@]}" -eq 1 ]; then
  PROFILE="${PROFILES[0]}"
  echo "Using only available AWS profile: $PROFILE"
elif [ "${#PROFILES[@]}" -gt 1 ]; then
  echo "Available AWS profiles:"
  for i in "${!PROFILES[@]}"; do
    echo "  $((i+1))) ${PROFILES[$i]}"
  done
  read -r -p "Select profile [1-${#PROFILES[@]}]: " CHOICE </dev/tty
  if [[ "$CHOICE" =~ ^[0-9]+$ ]] && [ "$CHOICE" -ge 1 ] && [ "$CHOICE" -le "${#PROFILES[@]}" ]; then
    PROFILE="${PROFILES[$((CHOICE-1))]}"
  else
    echo "Invalid selection." >&2
    exit 1
  fi
else
  echo "No AWS profiles found in ~/.aws/config (profiles FIFO will still be enabled)."
fi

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
systemctl --user enable --now aws-profiles-fifo.service
if [ -n "$PROFILE" ]; then
  systemctl --user enable --now "aws-creds-fifo@${PROFILE}.service"
  echo "Enabled FIFO creds bridge for profile: $PROFILE"
fi

echo "Done. Restart MO2 and open Tools -> Simple Cloud Sync."

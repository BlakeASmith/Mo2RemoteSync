#!/usr/bin/env bash
set -euo pipefail
REPO_RAW="https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main"
MO2_ROOT="${1:-}"

# 1. Auto-detect ModOrganizer.exe if no path passed
if [ -z "$MO2_ROOT" ]; then
  if [ -f "$PWD/ModOrganizer.exe" ]; then
    MO2_ROOT="$PWD"
  else
    mapfile -t FOUND_MO2 < <(find "$HOME/Games" "$HOME" -maxdepth 4 -type f -name "ModOrganizer.exe" -printf "%h\n" 2>/dev/null | awk '!seen[$0]++')
    if [ "${#FOUND_MO2[@]}" -eq 1 ]; then
      MO2_ROOT="${FOUND_MO2[0]}"
      echo "Detected MO2 instance: $MO2_ROOT"
    elif [ "${#FOUND_MO2[@]}" -gt 1 ]; then
      echo "Multiple MO2 instances found:"
      for i in "${!FOUND_MO2[@]}"; do
        echo "  $((i+1))) ${FOUND_MO2[$i]}"
      done
      read -r -p "Select MO2 folder [1-${#FOUND_MO2[@]}]: " MCHOICE </dev/tty
      if [[ "$MCHOICE" =~ ^[0-9]+$ ]] && [ "$MCHOICE" -ge 1 ] && [ "$MCHOICE" -le "${#FOUND_MO2[@]}" ]; then
        MO2_ROOT="${FOUND_MO2[$((MCHOICE-1))]}"
      else
        echo "Invalid selection." >&2
        exit 1
      fi
    else
      read -r -p "Enter path to your MO2 folder (containing ModOrganizer.exe): " MO2_ROOT </dev/tty
    fi
  fi
fi

MO2_ROOT="${MO2_ROOT%\"}"
MO2_ROOT="${MO2_ROOT#\"}"
if [ ! -f "$MO2_ROOT/ModOrganizer.exe" ]; then
  echo "ModOrganizer.exe not found in: $MO2_ROOT" >&2
  exit 1
fi

# 2. Discover available AWS profiles from ~/.aws/config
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

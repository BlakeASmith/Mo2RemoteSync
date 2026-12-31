#!/usr/bin/env bash
PROFILE="${1:-$(aws configure list-profiles 2>/dev/null | head -n 1)}"
FIFO="$HOME/.aws/${PROFILE}_creds.fifo"
[ -p "$FIFO" ] || { rm -f "$FIFO"; mkfifo -m 600 "$FIFO"; }
while true; do
  aws configure export-credentials --profile "$PROFILE" --format process > "$FIFO" 2>/dev/null || true
done

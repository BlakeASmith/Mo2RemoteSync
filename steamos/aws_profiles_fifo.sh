#!/usr/bin/env bash
FIFO="$HOME/.aws/aws_profiles.fifo"
[ -p "$FIFO" ] || { rm -f "$FIFO"; mkfifo -m 600 "$FIFO"; }
while true; do
  python3 - <<'PY' > "$FIFO" 2>/dev/null || true
import configparser, json, os
cfg = os.path.expanduser("~/.aws/config")
out = []
if os.path.isfile(cfg):
    cp = configparser.ConfigParser()
    cp.read(cfg, encoding="utf-8")
    for sec in cp.sections():
        name = sec[8:].strip() if sec.startswith("profile ") else sec.strip()
        if not name: continue
        out.append({
            "name": name,
            "config_path": cfg,
            "region": cp.get(sec, "region", fallback="us-west-2").strip(),
            "has_credential_process": cp.has_option(sec, "credential_process"),
        })
print(json.dumps(out))
PY
done

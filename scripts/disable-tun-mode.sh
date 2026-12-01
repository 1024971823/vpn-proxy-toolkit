#!/usr/bin/env bash
set -euo pipefail
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 - <<'PY'
from pathlib import Path
p = Path.home() / 'wireguard-vpn/mihomo/config.yaml'
s = p.read_text()
s = s.replace('tun:\n  enable: true', 'tun:\n  enable: false', 1)
p.write_text(s)
PY
systemctl --user restart mihomo-vpn.service
sleep 2
systemctl --user is-active mihomo-vpn.service

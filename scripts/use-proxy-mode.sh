#!/usr/bin/env bash
set -euo pipefail

nmcli connection modify wg0 connection.autoconnect no >/dev/null 2>&1 || true
if nmcli -t -f NAME connection show --active | grep -qx 'wg0'; then
  nmcli connection down wg0 >/dev/null
fi
systemctl --user disable --now wireproxy-vpn.service >/dev/null 2>&1 || true
# Proxy-port mode: disable TUN if it was enabled, while keeping 7890/7891 listeners.
python3 - <<'PY2'
from pathlib import Path
cfg = Path.home() / 'wireguard-vpn/mihomo/config.yaml'
if cfg.exists():
    text = cfg.read_text()
    text = text.replace('tun:\n  enable: true', 'tun:\n  enable: false', 1)
    cfg.write_text(text)
PY2
systemctl --user enable --now mihomo-vpn.service
sleep 1
"$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/test-proxy.sh"

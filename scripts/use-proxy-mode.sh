#!/usr/bin/env bash
set -euo pipefail

nmcli connection modify wg0 connection.autoconnect no >/dev/null 2>&1 || true
if nmcli -t -f NAME connection show --active | grep -qx 'wg0'; then
  nmcli connection down wg0 >/dev/null
fi
systemctl --user disable --now wireproxy-vpn.service >/dev/null 2>&1 || true
systemctl --user enable --now mihomo-vpn.service
sleep 1
"$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/test-proxy.sh"

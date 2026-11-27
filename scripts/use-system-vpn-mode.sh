#!/usr/bin/env bash
set -euo pipefail

systemctl --user disable --now wireproxy-vpn.service >/dev/null 2>&1 || true
systemctl --user disable --now mihomo-vpn.service >/dev/null 2>&1 || true
nmcli connection modify wg0 connection.autoconnect yes >/dev/null
nmcli connection up wg0
sleep 1
ip="$(env -u http_proxy -u https_proxy -u all_proxy -u ALL_PROXY curl -4 -sS --noproxy '*' --max-time 15 https://ifconfig.me 2>/dev/null || true)"
if [[ "$ip" == "35.212.220.184" ]]; then
  echo "system VPN mode OK: $ip"
else
  echo "system VPN mode test failed: ${ip:-no response}" >&2
  exit 1
fi

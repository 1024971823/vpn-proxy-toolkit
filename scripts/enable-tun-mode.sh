#!/usr/bin/env bash
set -euo pipefail
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$BASE_DIR/render_mihomo_config.py" >/dev/null
GETCAP_BIN="$(command -v getcap || echo /usr/sbin/getcap)"
if ! "$GETCAP_BIN" "$HOME/.local/bin/mihomo" 2>/dev/null | grep -q cap_net_admin; then
  echo "需要授权给 mihomo 创建 TUN 网卡的能力…"
  SETCAP_BIN="$(command -v setcap)"
  pkexec "$SETCAP_BIN" 'cap_net_admin,cap_net_bind_service,cap_net_raw=+ep' "$HOME/.local/bin/mihomo"
fi
systemctl --user restart mihomo-vpn.service
sleep 2
systemctl --user is-active mihomo-vpn.service

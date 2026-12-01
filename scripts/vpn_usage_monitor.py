#!/usr/bin/env python3
"""WireGuard/Google Cloud VPN usage monitor for Waybar.

This is an estimator, not an official Google Billing data source. It measures
VM network egress plus WireGuard peer counters from the VPN server and keeps a
monthly accumulation across counter resets as far as possible.
"""

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path.home() / "wireguard-vpn"
STATE_FILE = BASE_DIR / "vpn-usage-state.json"
CONFIG_FILE = BASE_DIR / "vpn-usage-config.json"
SERVER = os.environ.get("VPN_SERVER_SSH", "user@your-vps-ip")
SSH_KEY = Path.home() / ".ssh" / "id_ed25519"
SSH_CONTROL_PATH = str(Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "wgvpn-usage-ssh.sock")
PACIFIC = ZoneInfo("America/Los_Angeles")
GIB = 1024 ** 3

DEFAULT_CONFIG = {
    "free_tier_gib": 200,
    "overage_price_per_gib_usd": 0.085,
    "static_ip_price_per_hour_usd": 0.005,
    "notify_thresholds_percent": [80, 90, 100],
    "manual_credit_balance_usd": None,
    "credit_balance_set_at": None,
    "credit_extra_cost_basis_usd": 0.0,
}


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_time(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else dict(default)
    except Exception:
        return dict(default)


def atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def load_config():
    cfg = read_json(CONFIG_FILE, DEFAULT_CONFIG)
    changed = False
    for key, value in DEFAULT_CONFIG.items():
        if key not in cfg:
            cfg[key] = value
            changed = True
    if changed or not CONFIG_FILE.exists():
        atomic_write_json(CONFIG_FILE, cfg)
    return cfg


def pacific_now():
    return datetime.now(timezone.utc).astimezone(PACIFIC)


def current_month_key():
    return pacific_now().strftime("%Y-%m")


def month_bounds(key):
    year, month = map(int, key.split("-"))
    start = datetime(year, month, 1, tzinfo=PACIFIC)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=PACIFIC)
    else:
        end = datetime(year, month + 1, 1, tzinfo=PACIFIC)
    return start, end


def fetch_server_sample():
    remote = r'''
boot_id=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
up=$(awk '{print int($1)}' /proc/uptime 2>/dev/null)
now=$(date +%s)
iface=$(ip -o -4 route show to default 2>/dev/null | awk '{print $5; exit}')
tx=0
rx=0
if [ -n "$iface" ] && [ -r "/sys/class/net/$iface/statistics/tx_bytes" ]; then
  tx=$(cat "/sys/class/net/$iface/statistics/tx_bytes" 2>/dev/null || echo 0)
  rx=$(cat "/sys/class/net/$iface/statistics/rx_bytes" 2>/dev/null || echo 0)
fi
wg=$(sudo -n wg show wg0 transfer 2>/dev/null | awk '{rx+=$2; tx+=$3} END {printf "%d %d", rx+0, tx+0}')
set -- $wg
wg_rx=${1:-0}
wg_tx=${2:-0}
hy2_rx=0
hy2_tx=0
stats_secret=$(sudo -n cat /etc/hysteria/stats-secret 2>/dev/null)
if [ -n "$stats_secret" ]; then
  stats=$(curl -fsS -m 3 -H "Authorization: $stats_secret" http://127.0.0.1:9999/traffic 2>/dev/null || true)
  if [ -n "$stats" ]; then
    hy2=$(printf '%s' "$stats" | python3 -c 'import sys,json; d=json.load(sys.stdin); print(sum(int(v.get("rx",0)) for v in d.values()), sum(int(v.get("tx",0)) for v in d.values()))' 2>/dev/null || true)
    set -- $hy2
    hy2_rx=${1:-0}
    hy2_tx=${2:-0}
  fi
fi
printf 'BOOT_ID=%s\nBOOT_EPOCH=%s\nIFACE=%s\nNIC_RX=%s\nNIC_TX=%s\nWG_RX=%s\nWG_TX=%s\nHY2_RX=%s\nHY2_TX=%s\n' \
  "$boot_id" "$((now-up))" "$iface" "$rx" "$tx" "$wg_rx" "$wg_tx" "$hy2_rx" "$hy2_tx"
'''
    cmd = [
        "ssh", "-i", str(SSH_KEY),
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=5",
        "-o", "ServerAliveInterval=3",
        "-o", "ServerAliveCountMax=1",
        "-o", "ControlMaster=auto",
        "-o", "ControlPersist=90",
        "-o", f"ControlPath={SSH_CONTROL_PATH}",
        SERVER,
        remote,
    ]
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=9)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "SSH failed").strip()[:240])
    values = {}
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return {
        "boot_id": values.get("BOOT_ID", ""),
        "boot_epoch": int(values.get("BOOT_EPOCH") or 0),
        "iface": values.get("IFACE") or "unknown",
        "nic_rx": int(values.get("NIC_RX") or 0),
        "nic_tx": int(values.get("NIC_TX") or 0),
        "wg_rx": int(values.get("WG_RX") or 0),
        "wg_tx": int(values.get("WG_TX") or 0),
        "hy2_rx": int(values.get("HY2_RX") or 0),
        "hy2_tx": int(values.get("HY2_TX") or 0),
    }


def empty_month_state(key):
    return {
        "version": 1,
        "month_key": key,
        "first_tracked_at": iso_now(),
        "updated_at": None,
        "iface": "unknown",
        "boot_id": "",
        "nic_tx_bytes": 0,
        "wg_rx_bytes": 0,
        "wg_tx_bytes": 0,
        "last_raw_nic_tx": 0,
        "last_raw_wg_rx": 0,
        "last_raw_wg_tx": 0,
        "counter_reset_count": 0,
        "month_boundary_note": "当月跨月边界附近的少量流量可能按保守口径计入新月。",
        "notifications": {},
        "last_notified_cost_bucket": 0,
        "last_error": None,
    }


def counter_delta(current, previous):
    if previous is None or previous <= 0:
        return None
    if current >= previous:
        return current - previous
    return current


def update_state(sample):
    key = current_month_key()
    state = read_json(STATE_FILE, empty_month_state(key))
    is_new_month = state.get("month_key") != key

    if is_new_month:
        old = state if state.get("month_key") else {}
        carried_nic = 0
        carried_wg_rx = 0
        carried_wg_tx = 0
        if old.get("boot_id") == sample["boot_id"]:
            for old_key, new_value, attr in [
                ("last_raw_nic_tx", sample["nic_tx"], "nic"),
                ("last_raw_wg_rx", sample["wg_rx"], "wg_rx"),
                ("last_raw_wg_tx", sample["wg_tx"], "wg_tx"),
            ]:
                delta = counter_delta(new_value, int(old.get(old_key) or 0))
                if delta is not None:
                    if attr == "nic":
                        carried_nic = delta
                    elif attr == "wg_rx":
                        carried_wg_rx = delta
                    else:
                        carried_wg_tx = delta
        state = empty_month_state(key)
        state["nic_tx_bytes"] = carried_nic
        state["wg_rx_bytes"] = carried_wg_rx
        state["wg_tx_bytes"] = carried_wg_tx
    else:
        first_ever = not state.get("updated_at")
        same_boot = state.get("boot_id") == sample["boot_id"] and state.get("boot_id")
        if first_ever:
            month_start, _ = month_bounds(key)
            booted_this_month = sample["boot_epoch"] >= int(month_start.timestamp())
            state["nic_tx_bytes"] = sample["nic_tx"] if booted_this_month else 0
            state["wg_rx_bytes"] = sample["wg_rx"] if booted_this_month else 0
            state["wg_tx_bytes"] = sample["wg_tx"] if booted_this_month else 0
            if not booted_this_month:
                state["month_boundary_note"] = "监控开始前的当月历史流量无法完整重建，当前为保守估算。"
        elif same_boot:
            for raw_key, total_key, current in [
                ("last_raw_nic_tx", "nic_tx_bytes", sample["nic_tx"]),
                ("last_raw_wg_rx", "wg_rx_bytes", sample["wg_rx"]),
                ("last_raw_wg_tx", "wg_tx_bytes", sample["wg_tx"]),
            ]:
                delta = counter_delta(current, int(state.get(raw_key) or 0))
                if delta is not None:
                    state[total_key] = int(state.get(total_key) or 0) + delta
        else:
            state["nic_tx_bytes"] = int(state.get("nic_tx_bytes") or 0) + sample["nic_tx"]
            state["wg_rx_bytes"] = int(state.get("wg_rx_bytes") or 0) + sample["wg_rx"]
            state["wg_tx_bytes"] = int(state.get("wg_tx_bytes") or 0) + sample["wg_tx"]
            state["counter_reset_count"] = int(state.get("counter_reset_count") or 0) + 1

    state["boot_id"] = sample["boot_id"]
    state["iface"] = sample["iface"]
    state["last_raw_nic_tx"] = sample["nic_tx"]
    state["last_raw_wg_rx"] = sample["wg_rx"]
    state["last_raw_wg_tx"] = sample["wg_tx"]
    state["updated_at"] = iso_now()
    state["last_error"] = None
    atomic_write_json(STATE_FILE, state)
    return state

def compute_metrics(state, cfg):
    free_gib = float(cfg.get("free_tier_gib") or 200)
    free_bytes = free_gib * GIB
    nic_bytes = int(state.get("nic_tx_bytes") or 0)
    usage_gib = nic_bytes / GIB
    percent = (nic_bytes / free_bytes * 100) if free_bytes else 0
    extra_gib = max(0.0, usage_gib - free_gib)
    extra_cost = extra_gib * float(cfg.get("overage_price_per_gib_usd") or 0.085)
    month_start, next_month = month_bounds(state.get("month_key") or current_month_key())
    local_reset = next_month.astimezone()
    ip_hourly = float(cfg.get("static_ip_price_per_hour_usd") or 0.005)
    projected_ip_cost = ip_hourly * 24 * 30.4

    remaining = None
    credit_note = "未录入赠金余额"
    balance = cfg.get("manual_credit_balance_usd")
    set_at = parse_time(cfg.get("credit_balance_set_at"))
    if balance is not None and set_at:
        now = datetime.now(timezone.utc)
        if set_at.tzinfo is None:
            set_at = set_at.replace(tzinfo=timezone.utc)
        hours_since = max(0.0, (now - set_at).total_seconds() / 3600)
        ip_cost_since = hours_since * ip_hourly
        basis = float(cfg.get("credit_extra_cost_basis_usd") or 0.0)
        added_overage = max(0.0, extra_cost - basis)
        remaining = float(balance) - ip_cost_since - added_overage
        credit_note = "按录入余额减去此后静态 IP 与超量流量估算"

    return {
        "usage_gib": usage_gib,
        "wg_rx_gib": int(state.get("wg_rx_bytes") or 0) / GIB,
        "wg_tx_gib": int(state.get("wg_tx_bytes") or 0) / GIB,
        "free_gib": free_gib,
        "percent": percent,
        "extra_gib": extra_gib,
        "extra_cost": extra_cost,
        "projected_ip_cost": projected_ip_cost,
        "reset_pt": next_month,
        "reset_local": local_reset,
        "remaining_credit": remaining,
        "credit_note": credit_note,
    }


def notify(title, body, critical=False):
    try:
        import gi
        gi.require_version("Notify", "0.7")
        from gi.repository import Notify
        if not Notify.is_initted():
            Notify.init("wireguard-vpn-usage")
        notification = Notify.Notification.new(title, body, "dialog-warning" if critical else "network-vpn")
        notification.set_urgency(Notify.Urgency.CRITICAL if critical else Notify.Urgency.NORMAL)
        notification.show()
    except Exception:
        pass


def maybe_notify(state, cfg, metrics):
    notifications = state.setdefault("notifications", {})
    percent = metrics["percent"]
    for threshold in cfg.get("notify_thresholds_percent") or [80, 90, 100]:
        try:
            threshold = float(threshold)
        except Exception:
            continue
        key = str(int(threshold))
        if percent >= threshold and key not in notifications:
            notify(
                f"VPN 流量已达到 {int(threshold)}%",
                f"本月估算已用 {metrics['usage_gib']:.2f}/{metrics['free_gib']:.0f} GiB。",
                critical=threshold >= 100,
            )
            notifications[key] = iso_now()
    if percent >= 100:
        bucket = int(metrics["extra_cost"])
        if bucket >= 1 and bucket > int(state.get("last_notified_cost_bucket") or 0):
            notify(
                "VPN 已超出免费流量",
                f"超出 {metrics['extra_gib']:.2f} GiB，估算额外费用 ${metrics['extra_cost']:.2f}。",
                critical=True,
            )
            state["last_notified_cost_bucket"] = bucket
    atomic_write_json(STATE_FILE, state)


def fmt_time(dt):
    return dt.strftime("%Y-%m-%d %H:%M %Z")


def build_tooltip(state, metrics, error=None):
    updated = parse_time(state.get("updated_at"))
    updated_local = updated.astimezone().strftime("%H:%M:%S") if updated else "无"
    lines = [
        f"计费出口流量估算：{metrics['usage_gib']:.3f} / {metrics['free_gib']:.0f} GiB（{metrics['percent']:.1f}%）",
        f"WireGuard 客户端流量参考：接收 {metrics['wg_rx_gib']:.3f} GiB，发送 {metrics['wg_tx_gib']:.3f} GiB",
        f"重置：{fmt_time(metrics['reset_pt'])}（本机 {metrics['reset_local'].strftime('%Y-%m-%d %H:%M')}）",
        f"超出免费额：{metrics['extra_gib']:.3f} GiB，估算额外费用 ${metrics['extra_cost']:.2f}",
        f"静态 IP 30 天估算：约 ${metrics['projected_ip_cost']:.2f}（无论是否超流量）",
    ]
    if metrics["remaining_credit"] is None:
        lines.append("剩余赠金：未录入；运行 vpn_usage_monitor.py --set-credit <美元>")
        lines.append("赠金每月发放 $10，可累积；每笔 12 个月有效，具体发放日以 Google Developer Benefits 页面为准。")
    else:
        lines.append(f"剩余赠金估算：${metrics['remaining_credit']:.2f}（{metrics['credit_note']}）")
    lines.extend([
        f"接口：{state.get('iface', 'unknown')}；更新：{updated_local}",
        "口径：VM 网卡出站字节，接近 Google 计费出口；非官方账单，Google Billing 有延迟。",
    ])
    if int(state.get("counter_reset_count") or 0):
        lines.append("注意：检测到服务器重启/计数器重置，重置前少量流量可能无法完全统计。")
    if error:
        lines.append(f"当前刷新失败，显示上次缓存：{error}")
    return "\n".join(lines)


def output_waybar(state, cfg, error=None):
    metrics = compute_metrics(state, cfg)
    credit_suffix = ""
    if metrics["remaining_credit"] is not None:
        credit_suffix = f" ${metrics['remaining_credit']:.2f}"
    if error:
        css_class = "error"
        text = "VPN !"
    elif metrics["percent"] >= 100:
        css_class = "critical"
        text = f"VPN {metrics['usage_gib']:.1f}G +${metrics['extra_cost']:.2f}{credit_suffix}"
    elif metrics["percent"] >= 80:
        css_class = "warning"
        text = f"VPN {metrics['usage_gib']:.1f}/{metrics['free_gib']:.0f}G{credit_suffix}"
    else:
        css_class = "ok"
        text = f"VPN {metrics['usage_gib']:.1f}/{metrics['free_gib']:.0f}G{credit_suffix}"
    print(json.dumps({
        "text": text,
        "tooltip": build_tooltip(state, metrics, error),
        "class": css_class,
        "percentage": min(100, int(metrics["percent"])),
    }, ensure_ascii=False))


def print_report(state, cfg):
    metrics = compute_metrics(state, cfg)
    print(build_tooltip(state, metrics))


def refresh():
    sample = fetch_server_sample()
    return update_state(sample)


def main():
    cfg = load_config()
    args = sys.argv[1:]
    if args and args[0] == "--set-credit" and len(args) == 2:
        state = refresh()
        metrics = compute_metrics(state, cfg)
        cfg["manual_credit_balance_usd"] = float(args[1])
        cfg["credit_balance_set_at"] = iso_now()
        cfg["credit_extra_cost_basis_usd"] = metrics["extra_cost"]
        atomic_write_json(CONFIG_FILE, cfg)
        print(f"已录入赠金余额 ${float(args[1]):.2f}；之后状态栏将显示估算剩余赠金。")
        return 0

    error = None
    try:
        state = refresh()
    except Exception as exc:
        error = str(exc)
        key = current_month_key()
        state = read_json(STATE_FILE, empty_month_state(key))
        state["last_error"] = error

    if args and args[0] == "--report":
        if error:
            print("刷新失败：" + error)
        print_report(state, cfg)
        return 0 if not error else 1

    if not error:
        maybe_notify(state, cfg, compute_metrics(state, cfg))
    output_waybar(state, cfg, error)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

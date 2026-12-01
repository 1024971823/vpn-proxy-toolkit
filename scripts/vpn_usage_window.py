#!/usr/bin/env python3
"""Small GTK popup showing WireGuard VPN quota and estimated credit state."""

import math
import re
import subprocess
import time
import sys
import threading
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, PangoCairo

BASE_DIR = Path.home() / "wireguard-vpn"
sys.path.insert(0, str(BASE_DIR))
import vpn_usage_monitor as mon  # noqa: E402

APP_ID = "vpn.usage"
GREEN = (0.62, 0.91, 0.45)
YELLOW = (1.0, 0.83, 0.35)
RED = (1.0, 0.33, 0.28)
FG = (0.91, 0.91, 0.91)
DIM = (0.62, 0.65, 0.67)
TRACK = (0.18, 0.20, 0.22)


def load_data():
    cfg = mon.load_config()
    state = mon.read_json(mon.STATE_FILE, mon.empty_month_state(mon.current_month_key()))
    metrics = mon.compute_metrics(state, cfg)
    return state, cfg, metrics


def usage_color(percent):
    if percent >= 100:
        return RED
    if percent >= 80:
        return YELLOW
    return GREEN


def fmt_gib(value):
    if value >= 100:
        return f"{value:.1f}"
    if value >= 10:
        return f"{value:.2f}"
    return f"{value:.3f}"


def fmt_rate(bytes_per_sec):
    if bytes_per_sec is None:
        return "采样中…"
    mbps = bytes_per_sec * 8 / 1_000_000
    if mbps >= 100:
        return f"{mbps:.0f} Mbps"
    if mbps >= 10:
        return f"{mbps:.1f} Mbps"
    return f"{mbps:.2f} Mbps"


def ping_vps():
    host = mon.SERVER.split("@")[-1]
    cmd = ["ping", "-4", "-c", "4", "-i", "0.2", "-W", "1", host]
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=4)
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    loss_match = re.search(r"(\d+(?:\.\d+)?)% packet loss", out)
    rtt_match = re.search(r"=\s*[\d.]+/([\d.]+)/[\d.]+/[\d.]+\s*ms", out)
    return {
        "loss": float(loss_match.group(1)) if loss_match else None,
        "rtt": float(rtt_match.group(1)) if rtt_match else None,
    }


class VpnUsageWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(application=app, title="VPN 流量")
        self.set_default_size(400, 640)
        self.set_resizable(False)
        self.set_name("vpn-usage-window")
        self.set_border_width(18)
        self.refresh_error = None
        self.live = {"down": None, "up": None, "rtt": None, "loss": None, "error": None, "updated": None}
        self.live_prev = None
        self.live_thread = None
        self.state, self.cfg, self.metrics = load_data()

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.add(outer)

        title = Gtk.Label(label="WireGuard VPN")
        title.get_style_context().add_class("vpn-title")
        title.set_xalign(0)
        outer.pack_start(title, False, False, 0)

        self.ring = Gtk.DrawingArea()
        self.ring.set_size_request(240, 240)
        self.ring.connect("draw", self.draw_ring)
        ring_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        ring_wrap.set_halign(Gtk.Align.CENTER)
        ring_wrap.pack_start(self.ring, False, False, 0)
        outer.pack_start(ring_wrap, False, False, 0)

        self.rows = {}
        grid = Gtk.Grid(column_spacing=18, row_spacing=9)
        grid.set_column_homogeneous(False)
        grid.set_hexpand(True)
        outer.pack_start(grid, False, False, 0)
        for row, key in enumerate([
            "down", "up", "rtt", "loss", "remaining", "reset", "credit", "extra", "ip", "updated"
        ]):
            name = Gtk.Label()
            name.set_xalign(0)
            name.get_style_context().add_class("dim")
            value = Gtk.Label()
            value.set_xalign(1)
            value.set_halign(Gtk.Align.END)
            value.set_hexpand(True)
            value.get_style_context().add_class("value")
            grid.attach(name, 0, row, 1, 1)
            grid.attach(value, 1, row, 1, 1)
            self.rows[key] = (name, value)

        self.notice = Gtk.Label()
        self.notice.get_style_context().add_class("notice")
        self.notice.set_line_wrap(True)
        self.notice.set_max_width_chars(48)
        self.notice.set_xalign(0)
        outer.pack_start(self.notice, False, False, 0)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        self.refresh_button = Gtk.Button(label="刷新")
        self.refresh_button.connect("clicked", self.refresh_clicked)
        close_button = Gtk.Button(label="关闭")
        close_button.get_style_context().add_class("close-button")
        close_button.connect("clicked", lambda *_: self.close())
        buttons.pack_start(self.refresh_button, False, False, 0)
        buttons.pack_start(close_button, False, False, 0)
        outer.pack_start(buttons, False, False, 0)

        self.update_content()
        GLib.timeout_add(1000, self.periodic_update)
        GLib.timeout_add(4000, self.schedule_live_refresh)
        GLib.idle_add(self.schedule_live_refresh)

    def periodic_update(self):
        try:
            self.state, self.cfg, self.metrics = load_data()
            self.update_content()
        except Exception as exc:
            self.refresh_error = str(exc)
        return True

    def update_content(self):
        m = self.metrics
        remaining = max(0.0, m["free_gib"] - m["usage_gib"])
        percent = m["percent"]
        updated_at = mon.parse_time(self.state.get("updated_at"))
        updated_text = updated_at.astimezone().strftime("%H:%M:%S") if updated_at else "未知"
        live_updated = self.live.get("updated")
        rows = {
            "down": ("实时下行", fmt_rate(self.live.get("down"))),
            "up": ("实时上行", fmt_rate(self.live.get("up"))),
            "rtt": ("RTT", "未知" if self.live.get("rtt") is None else f"{self.live['rtt']:.0f} ms"),
            "loss": ("丢包率", "未知" if self.live.get("loss") is None else f"{self.live['loss']:.1f}%"),
            "remaining": ("免费额剩余", f"{fmt_gib(remaining)} GiB"),
            "reset": ("下次重置", m["reset_local"].strftime("%Y-%m-%d %H:%M %Z")),
            "credit": ("剩余赠金", "未录入" if m["remaining_credit"] is None else f"${m['remaining_credit']:.2f}"),
            "extra": ("超量费用", f"+${m['extra_cost']:.2f}"),
            "ip": ("静态 IP", f"约 ${m['projected_ip_cost']:.2f}/月"),
            "updated": ("更新时间", f"配额 {updated_text}" + (f" / 实时 {live_updated}" if live_updated else "")),
        }
        for key, (name_text, value_text) in rows.items():
            self.rows[key][0].set_text(name_text)
            self.rows[key][1].set_text(value_text)

        if self.live.get("error"):
            note = f"实时采样失败，显示上次数据：{self.live['error']}"
        elif self.refresh_error:
            note = f"刷新失败，显示缓存数据：{self.refresh_error}"
        elif m["remaining_credit"] is None:
            note = "赠金余额未录入：在终端运行 vpn_usage_monitor.py --set-credit <美元>。"
        elif percent >= 100:
            note = "已超出 200GiB 免费额度；账单以 Google Cloud Billing 为准。"
        else:
            note = "估算值：统计 VPS 网卡出站流量，接近 Google 计费口径；官方账单有延迟。"
        self.notice.set_text(note)
        self.ring.queue_draw()

    def draw_centered_text(self, cr, cx, cy, text, size, color, bold=False):
        layout = PangoCairo.create_layout(cr)
        layout.set_text(text, -1)
        weight = "Bold" if bold else "Normal"
        layout.set_font_description(Pango.FontDescription(f"Noto Sans CJK SC {weight} {size}"))
        layout.set_alignment(Pango.Alignment.CENTER)
        width, height = layout.get_pixel_size()
        cr.set_source_rgb(*color)
        cr.move_to(cx - width / 2, cy - height / 2)
        PangoCairo.show_layout(cr, layout)

    def draw_ring(self, widget, cr):
        allocation = widget.get_allocation()
        width = allocation.width
        height = allocation.height
        cx = width / 2
        cy = height / 2
        radius = min(width, height) / 2 - 22
        line_width = 18
        percent = self.metrics["percent"]
        remaining_percent = max(0.0, 100.0 - percent)
        fraction = max(0.0, min(1.0, remaining_percent / 100.0))
        color = usage_color(percent)

        cr.set_line_width(line_width)
        cr.set_line_cap(1)  # CAIRO_LINE_CAP_ROUND
        cr.set_source_rgb(*TRACK)
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.stroke()

        if fraction > 0:
            start = -math.pi / 2
            end = start + 2 * math.pi * fraction
            cr.set_source_rgb(*color)
            cr.arc(cx, cy, radius, start, end)
            cr.stroke()

        used = fmt_gib(self.metrics["usage_gib"])
        self.draw_centered_text(cr, cx, cy - 18, f"{used} GiB", 23, FG, bold=True)
        self.draw_centered_text(cr, cx, cy + 18, f"已用 {percent:.1f}%", 12, color, bold=True)
        self.draw_centered_text(cr, cx, cy + 43, f"剩余 {remaining_percent:.1f}%", 10, DIM)
        return False


    def schedule_live_refresh(self):
        if self.live_thread and self.live_thread.is_alive():
            return True
        self.live_thread = threading.Thread(target=self.live_worker, daemon=True)
        self.live_thread.start()
        return True

    def live_worker(self):
        result = {"down": None, "up": None, "rtt": None, "loss": None, "error": None}
        try:
            sample = mon.fetch_server_sample()
            now = time.time()
            previous = self.live_prev
            if previous and previous.get("boot_id") == sample.get("boot_id"):
                dt = now - float(previous.get("time") or 0)
                if dt > 0.5:
                    vpn_tx = int(sample.get("hy2_rx") or 0) + int(sample.get("wg_tx") or 0)
                    vpn_rx = int(sample.get("hy2_tx") or 0) + int(sample.get("wg_rx") or 0)
                    old_tx = int(previous.get("vpn_tx") or 0)
                    old_rx = int(previous.get("vpn_rx") or 0)
                    result["down"] = max(0, vpn_tx - old_tx) / dt
                    result["up"] = max(0, vpn_rx - old_rx) / dt
            self.live_prev = {
                "time": now,
                "boot_id": sample.get("boot_id"),
                "vpn_rx": int(sample.get("hy2_tx") or 0) + int(sample.get("wg_rx") or 0),
                "vpn_tx": int(sample.get("hy2_rx") or 0) + int(sample.get("wg_tx") or 0),
            }
        except Exception as exc:
            result["error"] = str(exc)[:140]
        try:
            result.update(ping_vps())
        except Exception:
            pass
        GLib.idle_add(self.live_done, result)

    def live_done(self, result):
        now = time.strftime("%H:%M:%S")
        if result.get("error"):
            result["down"] = self.live.get("down")
            result["up"] = self.live.get("up")
        result["updated"] = now
        self.live = result
        self.update_content()
        return False

    def refresh_clicked(self, _button):
        self.refresh_button.set_sensitive(False)
        self.refresh_button.set_label("刷新中…")

        def worker():
            error = None
            try:
                mon.refresh()
            except Exception as exc:
                error = str(exc)[:160]
            GLib.idle_add(self.refresh_done, error)

        threading.Thread(target=worker, daemon=True).start()

    def refresh_done(self, error):
        self.refresh_error = error
        self.state, self.cfg, self.metrics = load_data()
        self.update_content()
        self.refresh_button.set_sensitive(True)
        self.refresh_button.set_label("刷新")
        return False


class VpnUsageApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None
        self.connect("activate", self.on_activate)

    def on_activate(self, app):
        if self.window is None:
            self.window = VpnUsageWindow(app)
            self.window.connect("destroy", self.on_window_destroy)
            self.window.show_all()
        self.window.present()

    def on_window_destroy(self, *_args):
        self.window = None


def install_css():
    css = b"""
#vpn-usage-window {
    background-color: #0b0d10;
    color: #e8e8e8;
}
#vpn-usage-window label {
    color: #e8e8e8;
    font-family: "Noto Sans CJK SC", "Noto Sans", sans-serif;
}
.vpn-title {
    font-size: 20px;
    font-weight: 700;
    color: #edf500;
    margin-bottom: 2px;
}
.dim {
    color: #9fa3a7;
    font-size: 13px;
}
.value {
    color: #e8e8e8;
    font-size: 13px;
    font-weight: 600;
}
.notice {
    color: #9fa3a7;
    font-size: 11px;
    margin-top: 2px;
}
button {
    background: #1b1e22;
    color: #e8e8e8;
    border: 1px solid #3f3f46;
    border-radius: 4px;
    padding: 6px 14px;
}
button:hover {
    background: #272b30;
}
.close-button {
    color: #edf500;
}
"""
    provider = Gtk.CssProvider()
    provider.load_from_data(css)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


def main():
    GLib.set_prgname("vpn-usage-window")
    install_css()
    app = VpnUsageApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())

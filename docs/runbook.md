# Deployment Runbook

## Architecture

Local applications connect to mihomo at `127.0.0.1:7890` HTTP or `127.0.0.1:7891` SOCKS5. mihomo sends domestic/Feishu/Steam traffic direct and foreign traffic through the `AUTO` fallback group:

1. Hysteria2 over UDP to the VPS
2. WireGuard fallback if Hysteria2 fails

## Deployment sequence

1. Create a small Ubuntu VM, preferably `e2-micro` in a free-tier eligible region.
2. Open only required firewall ports: SSH, WireGuard UDP, Hysteria2 UDP.
3. Harden SSH: key-only login, disable root/password login, enable fail2ban.
4. Install WireGuard on the VPS, create server and client key pairs locally or on the VPS, configure `wg0`, enable IPv4 forwarding and NAT.
5. Install Hysteria2 from a verified GitHub release checksum. Generate a random password and self-signed certificate. Keep the private key only on the VPS.
6. Install mihomo locally. Generate config from `templates/mihomo/config.yaml.template` or adapt `scripts/render_mihomo_config.py`.
7. Pin the Hysteria2 certificate with both CA verification and SHA256 fingerprint. Do not use unauthenticated `skip-cert-verify` as the only protection.
8. Start mihomo as a user service. Run `scripts/test-proxy.sh`.
9. Optionally install the Waybar monitor for egress usage.

## Performance guidance

- Prefer Hysteria2 for high-loss/high-RTT international links.
- Keep WireGuard as fallback, not necessarily primary.
- Enable server BBR/fq and increase UDP buffers using `templates/systemd/99-vpn-performance.conf`.
- Do not assume UDP 443 is faster. Test it; in this deployment it was less reliable than a high UDP port.
- Set Hysteria2 bandwidth conservatively; `10 Mbps up / 30 Mbps down` is a reasonable initial value for a small VPS.

## DNS/routing rule

Use `GEOIP,CN,DIRECT,no-resolve` rather than plain `GEOIP,CN,DIRECT`. Without `no-resolve`, poisoned DNS answers can incorrectly send foreign domains direct.

## Secret hygiene

Generated secrets stay in local private directories. Never commit rendered configs or client configs.

## Optional Waybar usage monitor

Copy `scripts/vpn_usage_monitor.py` and `scripts/vpn_usage_window.py` to the target machine. Set `VPN_SERVER_SSH=user@vps-ip` or adapt the server variable. Add `templates/waybar/config-snippet.jsonc` to Waybar. Record current Google Cloud credit manually with:

```bash
./vpn_usage_monitor.py --set-credit <actual-usd-balance>
```

## Real-time traffic monitoring

Enable Hysteria2 `trafficStats` bound to `127.0.0.1:9999` only. The GTK window samples Hysteria2 plus WireGuard counters over SSH about every four seconds while open, and displays real upload/download rate, RTT, and ICMP packet loss. Hysteria2 statistics use client-oriented rx/tx direction; validate direction with a real download before relying on labels.

## TUN global mode

TUN mode captures applications even when they do not support HTTP/SOCKS proxy settings, while preserving rule-based direct/proxy routing. Use `scripts/enable-tun-mode.sh`; it renders the config, grants mihomo `cap_net_admin`, `cap_net_bind_service`, and `cap_net_raw` through polkit, then restarts the user service. Use `scripts/disable-tun-mode.sh` or `scripts/use-proxy-mode.sh` to return to port-only mode.

The generated TUN config excludes the VPS endpoint and private LAN ranges from tunnel routing. This prevents proxy self-looping and preserves LAN access. DNS uses fake-ip so foreign domains are not incorrectly sent direct because of poisoned local DNS answers.

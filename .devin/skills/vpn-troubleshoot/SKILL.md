---
name: vpn-troubleshoot
description: Diagnose mihomo, WireGuard, Hysteria2, DNS, routing, and proxy connectivity issues
triggers:
  - user
  - model
---

Troubleshoot this proxy deployment systematically.

First establish which layer fails:
- local proxy listener on 7890/7891
- mihomo service and logs
- Hysteria2 service/listener on VPS
- WireGuard handshake and peer endpoint
- GCP firewall
- local network path, RTT, packet loss, hotspot/carrier quality

Important known issue: if foreign domains unexpectedly match `GEOIP/cn` and go DIRECT, suspect poisoned local DNS. Prefer `GEOIP,CN,DIRECT,no-resolve` and confirm logs show foreign domains hitting `AUTO`.

Do not treat a successful `ifconfig.me` response as proof of full health; also test a sustained download and common foreign sites. Conversely, ICMP loss is only a clue, not proof of TCP/QUIC failure.

Preserve domestic direct connectivity while testing foreign proxy changes.

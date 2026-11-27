---
name: vpn-optimize
description: Measure and optimize VPN/proxy speed using controlled comparisons rather than guesswork
triggers:
  - user
  - model
---

Optimize VPN/proxy performance carefully.

Always measure before and after. Use the same remote file, repeated alternating trials, and a direct/control measurement where possible.

Check in order:
1. Local access network: Wi-Fi signal, hotspot versus wired/broadband, RTT and packet loss to VPS.
2. VPS upstream speed and CPU/memory. Small VPS upstream being fast does not mean client-to-VPS path is fast.
3. Protocol behavior: Hysteria2 is usually better than TCP-over-WireGuard on high-loss international links.
4. mihomo TCP stack and MTU only as secondary tuning for WireGuard fallback.
5. Server sysctl: BBR/fq and larger UDP buffers are low-risk.
6. Test UDP 443 versus high UDP ports empirically. Do not assume UDP 443 is better; revert if real browsing is unstable.
7. Keep Hysteria2 bandwidth targets conservative. Excessive brutal bandwidth can increase loss and instability.

Never claim optimization succeeded without post-change measurements.

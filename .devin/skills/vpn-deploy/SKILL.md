---
name: vpn-deploy
description: Deploy or reproduce the WireGuard + Hysteria2 + mihomo rule-proxy toolkit on a new machine
triggers:
  - user
  - model
---

Deploy this VPN proxy toolkit without exposing secrets.

Workflow:
1. Read `config.example.env` and ask the user for missing non-secret deployment values.
2. Never print or commit private keys, generated passwords, client configs, or server private keys.
3. Create or verify the VPS: Ubuntu, SSH key auth, WireGuard UDP port, Hysteria2 UDP port.
4. Harden SSH and install fail2ban.
5. Configure WireGuard first and verify handshake plus exit IP.
6. Install Hysteria2 from a checksummed official release; generate random password and server certificate.
7. Configure mihomo locally using `scripts/render_mihomo_config.py`; keep Hysteria2 primary and WireGuard fallback.
8. Use CA verification plus certificate fingerprint pinning. Avoid relying on unauthenticated skip-cert-verify.
9. Run `scripts/test-proxy.sh`; expected result: foreign traffic exits through VPS, domestic/Feishu direct.
10. Document any deviations in the target project rather than weakening security defaults.

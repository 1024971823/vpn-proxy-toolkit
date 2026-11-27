# VPN Proxy Toolkit

Reusable template for building a low-cost Google Cloud VPN/proxy setup:

- WireGuard VPS as the reliable fallback tunnel
- Hysteria2 over UDP as the primary high-loss international transport
- mihomo/Clash Meta local rule-based proxy on `127.0.0.1:7890/7891`
- China/Feishu/Steam direct rules, foreign traffic through VPS
- Optional Waybar usage monitor for Google Cloud egress quota
- Hardened, secret-free templates suitable for committing to git

This repository intentionally contains **no private keys, passwords, generated client configs, or server certificates**. Generate those locally during deployment.

## Layout

- `docs/runbook.md` — full deployment and maintenance workflow
- `templates/` — sanitized config/service templates
- `scripts/` — helper scripts for rendering, testing, packaging, and switching modes
- `.devin/skills/` — Devin CLI skills for deploying, optimizing, and troubleshooting

## Quick start

1. Copy `config.example.env` to `.env` and fill in non-secret parameters.
2. Follow `docs/runbook.md`.
3. Use `/vpn-deploy`, `/vpn-optimize`, or `/vpn-troubleshoot` in Devin after copying `.devin/skills` into the target project or keeping them in this repo.

## Security rule

Never commit generated files containing secrets, including WireGuard private keys, Hysteria2 passwords, mihomo rendered `config.yaml`, server private keys, or client QR/config files.

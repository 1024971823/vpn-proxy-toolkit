#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
name="vpn-proxy-toolkit-$(date +%Y%m%d-%H%M%S).tar.gz"
tar --exclude='./dist' --exclude='./.git' -czf "dist/$name" .
echo "dist/$name"

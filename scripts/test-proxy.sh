#!/usr/bin/env bash
set -euo pipefail

VPS_IP="35.212.220.184"
http_ip="$(env -u http_proxy -u https_proxy -u all_proxy -u ALL_PROXY curl -4 -sS --max-time 15 -x http://127.0.0.1:7890 https://ifconfig.me 2>/dev/null || true)"
socks_ip="$(env -u http_proxy -u https_proxy -u all_proxy -u ALL_PROXY curl -4 -sS --max-time 15 --socks5-hostname 127.0.0.1:7891 https://ifconfig.me 2>/dev/null || true)"
domestic_ip="$(env -u http_proxy -u https_proxy -u all_proxy -u ALL_PROXY curl -4 -sS --max-time 15 -x http://127.0.0.1:7890 http://ip.3322.net 2>/dev/null || true)"
feishu_code="$(env -u http_proxy -u https_proxy -u all_proxy -u ALL_PROXY curl -4 -sS --max-time 15 -x http://127.0.0.1:7890 -IL -o /dev/null -w '%{http_code}' https://www.feishu.cn 2>/dev/null || true)"

echo "HTTP    127.0.0.1:7890 -> ${http_ip:-no response}"
echo "SOCKS   127.0.0.1:7891 -> ${socks_ip:-no response}"
if [[ -n "$domestic_ip" && "$domestic_ip" != "$VPS_IP" ]]; then
  echo "DOMESTIC ip.3322.net       -> direct (not VPS)"
else
  echo "DOMESTIC ip.3322.net       -> ${domestic_ip:-no response}"
fi
echo "FEISHU  www.feishu.cn      -> HTTP ${feishu_code:-no response}"

if [[ "$http_ip" == "$VPS_IP" && "$socks_ip" == "$VPS_IP" && -n "$domestic_ip" && "$domestic_ip" != "$VPS_IP" && "$feishu_code" =~ ^(200|301|302|307|308)$ ]]; then
  echo "rule proxy mode OK"
else
  exit 1
fi

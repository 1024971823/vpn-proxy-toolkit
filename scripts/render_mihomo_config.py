#!/usr/bin/env python3
"""Render the local mihomo rule-proxy config from the existing WireGuard peer config."""

import configparser
import json
import os
from pathlib import Path

BASE_DIR = Path.home() / "wireguard-vpn"
WG_CONF = BASE_DIR / "mihomo-wireguard.conf"
HY2_PASSWORD_FILE = BASE_DIR / "hysteria2-password"
HY2_FINGERPRINT_FILE = BASE_DIR / "hysteria2-cert-fingerprint"
OUT_DIR = BASE_DIR / "mihomo"
OUT_CONF = OUT_DIR / "config.yaml"

FEISHU_DIRECT_DOMAINS = [
    "feishu.net",
    "feishu.cn",
    "larkoffice.com",
    "feishucdn.com",
    "zjurl.cn",
    "snssdk.com",
    "pstatp.com",
    "byteimg.com",
    "bytedance.net",
    "bytedance.com",
    "byted-static.com",
    "bytegoofy.com",
    "feishu-3rd-party-services.com",
    "bytehwm.com",
    "ttwebview.com",
    "bytegecko.com",
    "bytescm.com",
    "kundou.cn",
    "bytetos.com",
    "zijieapi.com",
    "byteeffecttos.com",
    "bytednsdoc.com",
    "bytedanceapi.com",
    "volcvideo.com",
    "feishuimg.com",
    "feishuapp.cn",
    "getfeishu.cn",
    "feishupkg.com",
    "feelgood.cn",
    "baseopendev.com",
    "bytedapm.com",
    "ibytedapm.com",
    "larkenterprise.com",
    "aiforce.cloud",
    "aiforce.run",
    "basevibepage.com",
    "doubao.com",
    "bytetcc.com",
    "douyinvod.com",
    "byteacctimg.com",
    "doubaocdn.com",
]

STEAM_DOWNLOAD_DIRECT_DOMAINS = [
    "steampipe-kr.akamaized.net",
    "steampipe-partner.akamaized.net",
    "steampipe.akamaized.net",
    "steamcontent.com",
    "csgo.wmsj.cn",
    "dota2.wmsj.cn",
    "wmsjsteam.com",
    "dl.steam.clngaa.com",
    "dl.steam.ksyna.com",
    "st.dl.bscstorage.net",
    "st.dl.eccdnx.com",
    "st.dl.pinyuncloud.com",
    "steampipe.steamcontent.tnkjmec.com",
    "steampowered.com.8686c.com",
    "steamstatic.com.8686c.com",
    "steamchina.com",
]


def q(value):
    return json.dumps(str(value), ensure_ascii=False)


def main():
    parser = configparser.ConfigParser()
    if not parser.read(WG_CONF):
        raise SystemExit(f"cannot read {WG_CONF}")
    private_key = parser["Interface"]["privatekey"]
    address = parser["Interface"]["address"].split("/", 1)[0]
    public_key = parser["Peer"]["publickey"]
    endpoint = parser["Peer"]["endpoint"]
    server, port = endpoint.rsplit(":", 1)

    hy2_password = HY2_PASSWORD_FILE.read_text(encoding="utf-8").strip() if HY2_PASSWORD_FILE.exists() else ""
    hy2_fingerprint = HY2_FINGERPRINT_FILE.read_text(encoding="utf-8").strip() if HY2_FINGERPRINT_FILE.exists() else ""
    use_hy2 = bool(hy2_password and hy2_fingerprint)

    lines = [
        "log-level: warning",
        "mode: rule",
        "ipv6: false",
        "allow-lan: false",
        "bind-address: 127.0.0.1",
        "port: 7890",
        "socks-port: 7891",
        "tcp-concurrent: true",
        "geodata-mode: false",
        "geodata-loader: memconservative",
        "geosite-matcher: succinct",
        "geo-auto-update: true",
        "geo-update-interval: 24",
        "geox-url:",
        "  geoip: \"https://cdn.jsdelivr.net/gh/MetaCubeX/meta-rules-dat@release/geoip.dat\"",
        "  geosite: \"https://cdn.jsdelivr.net/gh/MetaCubeX/meta-rules-dat@release/geosite.dat\"",
        "  mmdb: \"https://cdn.jsdelivr.net/gh/MetaCubeX/meta-rules-dat@release/geoip.metadb\"",
        "tun:",
        "  enable: false",
        "  stack: mixed",
        "  device: Mihomo",
        "  auto-route: true",
        "  auto-redirect: true",
        "  auto-detect-interface: true",
        "  strict-route: true",
        "  mtu: 9000",
        "  dns-hijack:",
        "    - any:53",
        "    - tcp://any:53",
        "  route-exclude-address:",
        f"    - {server}/32",
        "    - 10.0.0.0/8",
        "    - 172.16.0.0/12",
        "    - 192.168.0.0/16",
        "    - 169.254.0.0/16",
        "    - 127.0.0.0/8",
        "sniffer:",
        "  enable: true",
        "  sniff:",
        "    HTTP:",
        "      ports: [80, 8080-8880]",
        "      override-destination: true",
        "    TLS:",
        "      ports: [443, 8443]",
        "    QUIC:",
        "      ports: [443, 8443]",
        "dns:",
        "  enable: true",
        "  listen: 127.0.0.1:1053",
        "  ipv6: false",
        "  enhanced-mode: fake-ip",
        "  fake-ip-range: 198.18.0.1/16",
        "  fake-ip-filter:",
        "    - localhost",
        "    - +.local",
        "    - +.lan",
        "    - +.internal",
        "  cache-algorithm: arc",
        "  default-nameserver:",
        "    - 223.5.5.5",
        "    - 119.29.29.29",
        "  nameserver:",
        "    - https://dns.alidns.com/dns-query",
        "    - https://doh.pub/dns-query",
        "  direct-nameserver:",
        "    - https://dns.alidns.com/dns-query",
        "    - https://doh.pub/dns-query",
        "  proxy-server-nameserver:",
        "    - https://dns.alidns.com/dns-query",
        "    - https://doh.pub/dns-query",
        "proxies:",
        "  - name: WG-VPS",
        "    type: wireguard",
        f"    server: {q(server)}",
        f"    port: {int(port)}",
        f"    ip: {q(address)}",
        f"    private-key: {q(private_key)}",
        f"    public-key: {q(public_key)}",
        "    allowed-ips: ['0.0.0.0/0']",
        "    udp: true",
        "    persistent-keepalive: 25",
        "    mtu: 1380",
        "    ip-stack:",
        "      mode: gvisor",
        "    remote-dns-resolve: true",
        "    dns:",
        "      - 1.1.1.1",
        "      - 8.8.8.8",
    ]
    if use_hy2:
        lines.extend([
            "  - name: HY2",
            "    type: hysteria2",
            f"    server: {q(server)}",
            "    port: 51821",
            f"    password: {q(hy2_password)}",
            "    up: \"10 Mbps\"",
            "    down: \"30 Mbps\"",
            "    sni: \"www.microsoft.com\"",
            "    skip-cert-verify: false",
            f"    ca: {q(str(OUT_DIR / 'hysteria2-ca.crt'))}",
            f"    fingerprint: {q(hy2_fingerprint)}",
            "    alpn:",
            "      - h3",
        ])
        lines.extend([
            "proxy-groups:",
            "  - name: AUTO",
            "    type: fallback",
            "    proxies:",
            "      - HY2",
            "      - WG-VPS",
            "    url: \"http://www.gstatic.com/generate_204\"",
            "    interval: 300",
            "    timeout: 5000",
        ])
    lines.append("rules:")
    lines.extend([
        "  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
        "  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
        "  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
        "  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
        "  - IP-CIDR,169.254.0.0/16,DIRECT,no-resolve",
        "  - DOMAIN-SUFFIX,localhost,DIRECT",
        "  - DOMAIN-SUFFIX,local,DIRECT",
    ])

    for domain in FEISHU_DIRECT_DOMAINS:
        lines.append(f"  - DOMAIN-SUFFIX,{domain},DIRECT")
    lines.append("  - DOMAIN-KEYWORD,steampipe,DIRECT")
    lines.append("  - DOMAIN-KEYWORD,steamcontent,DIRECT")
    for domain in STEAM_DOWNLOAD_DIRECT_DOMAINS:
        lines.append(f"  - DOMAIN-SUFFIX,{domain},DIRECT")
    lines.extend([
        "  - DOMAIN-SUFFIX,cn,DIRECT",
        "  - GEOSITE,cn,DIRECT",
        "  - GEOIP,CN,DIRECT,no-resolve",
        "  - MATCH,AUTO" if use_hy2 else "  - MATCH,WG-VPS",
        "",
    ])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_CONF.write_text("\n".join(lines), encoding="utf-8")
    os.chmod(OUT_CONF, 0o600)
    print(f"wrote {OUT_CONF}")


if __name__ == "__main__":
    main()

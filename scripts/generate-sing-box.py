#!/usr/bin/env python3
"""Convert mihomo/shadowrocket lists into sing-box source rule-sets and write sing-box-AI.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIHOMO = ROOT / "rules" / "mihomo"
SHADOW = ROOT / "rules" / "shadowrocket"
OUT_DIR = ROOT / "rules" / "sing-box"


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def convert_mihomo_domain_list(src: Path) -> dict:
    domains: list[str] = []
    suffixes: list[str] = []
    for raw in src.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("+."):
            suffixes.append(line[2:])
        else:
            domains.append(line)
    rule: dict = {}
    if domains:
        rule["domain"] = domains
    if suffixes:
        rule["domain_suffix"] = suffixes
    return {"version": 1, "rules": [rule] if rule else []}


def wildcard_to_regex(pattern: str) -> str:
    # Shadowrocket DOMAIN-WILDCARD: * matches any run of chars.
    parts = pattern.split("*")
    return ".*".join(re.escape(p) for p in parts)


def convert_classical(src: Path, *, allow_wildcard: bool = False) -> tuple[dict, dict[str, int]]:
    domains: list[str] = []
    suffixes: list[str] = []
    keywords: list[str] = []
    regexes: list[str] = []
    cidrs: list[str] = []
    dropped: dict[str, int] = {}
    for raw in src.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        kind = parts[0].upper()
        if kind == "DOMAIN" and len(parts) >= 2:
            domains.append(parts[1])
        elif kind == "DOMAIN-SUFFIX" and len(parts) >= 2:
            suffixes.append(parts[1])
        elif kind == "DOMAIN-KEYWORD" and len(parts) >= 2:
            keywords.append(parts[1])
        elif kind == "DOMAIN-WILDCARD" and len(parts) >= 2:
            if allow_wildcard:
                regexes.append(wildcard_to_regex(parts[1]))
            else:
                dropped["DOMAIN-WILDCARD"] = dropped.get("DOMAIN-WILDCARD", 0) + 1
        elif kind in ("IP-CIDR", "IP-CIDR6") and len(parts) >= 2:
            cidrs.append(parts[1])
        elif kind in ("USER-AGENT", "IP-ASN"):
            dropped[kind] = dropped.get(kind, 0) + 1
        else:
            dropped[kind] = dropped.get(kind, 0) + 1
    rule: dict = {}
    if domains:
        rule["domain"] = domains
    if suffixes:
        rule["domain_suffix"] = suffixes
    if keywords:
        rule["domain_keyword"] = keywords
    if regexes:
        rule["domain_regex"] = regexes
    if cidrs:
        rule["ip_cidr"] = cidrs
    return {"version": 1, "rules": [rule] if rule else []}, dropped


def convert_ipcidr_list(src: Path) -> dict:
    cidrs: list[str] = []
    for raw in src.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # mihomo ipcidr text: bare CIDR, or IP-CIDR,x
        if "," in line:
            parts = [p.strip() for p in line.split(",")]
            if parts[0].upper() in ("IP-CIDR", "IP-CIDR6") and len(parts) >= 2:
                cidrs.append(parts[1])
            else:
                cidrs.append(parts[0])
        else:
            cidrs.append(line)
    return {"version": 1, "rules": [{"ip_cidr": cidrs}] if cidrs else []}


def build_cursor_ruleset() -> dict:
    base = convert_mihomo_domain_list(MIHOMO / "cursor.list")
    rule = base["rules"][0] if base["rules"] else {}
    domains = list(rule.get("domain", []))
    keywords = list(rule.get("domain_keyword", []))
    # Shadowrocket L2c extras missing from mihomo cursor.list
    if "auth.grokusercontent.com" not in domains:
        domains.append("auth.grokusercontent.com")
    if "api5.cursor.sh" not in keywords:
        keywords.append("api5.cursor.sh")
    # Also keep us-only.gcpp.cursor.sh explicit like Shadowrocket (cursor.sh suffix covers it)
    if "us-only.gcpp.cursor.sh" not in domains:
        domains.append("us-only.gcpp.cursor.sh")
    out_rule: dict = {}
    if domains:
        out_rule["domain"] = domains
    if rule.get("domain_suffix"):
        out_rule["domain_suffix"] = rule["domain_suffix"]
    if keywords:
        out_rule["domain_keyword"] = keywords
    return {"version": 1, "rules": [out_rule]}


def build_apple_intel_wildcard() -> dict:
    regexes = [
        wildcard_to_regex("*mask*.apple-dns.net"),
        wildcard_to_regex("*mask*.icloud.com"),
        wildcard_to_regex("*siri*.apple.com"),
    ]
    return {"version": 1, "rules": [{"domain_regex": regexes}]}


DOMESTIC_AI = [
    "deepseek.com",
    "doubao.com",
    "volces.com",
    "volcengineapi.com",
    "moonshot.cn",
    "kimi.com",
    "tongyi.aliyun.com",
    "dashscope.aliyuncs.com",
    "bailian.aliyun.com",
    "zhipuai.cn",
    "bigmodel.cn",
    "chatglm.cn",
    "yiyan.baidu.com",
    "qianfan.baidubce.com",
    "hunyuan.tencent.com",
    "minimaxi.com",
    "stepfun.com",
    "lingyiwanwu.com",
    "baichuan-ai.com",
    "xinghuo.xfyun.cn",
    "xfyun.cn",
    "siliconflow.cn",
    "modelscope.cn",
    "sensetime.com",
]

PRIVATE_CIDRS = [
    "10.0.0.0/8",
    "100.64.0.0/10",
    "127.0.0.0/8",
    "169.254.0.0/16",
    "172.16.0.0/12",
    "192.168.0.0/16",
]


def build_main_config() -> dict:
    rule_sets_meta = [
        ("ai-not-cn", "ai-not-cn.json"),
        ("openai", "openai.json"),
        ("anthropic", "anthropic.json"),
        ("google-gemini", "google-gemini.json"),
        ("aina", "aina.json"),
        ("apple-intelligence-wildcard", "apple-intelligence-wildcard.json"),
        ("cursor", "cursor.json"),
        ("google", "google.json"),
        ("youtube", "youtube.json"),
        ("telegram", "telegram.json"),
        ("github", "github.json"),
        ("microsoft", "microsoft.json"),
        ("apple", "apple.json"),
        ("cn", "cn.json"),
        ("private", "private.json"),
        ("geolocation-not-cn", "geolocation-not-cn.json"),
        ("geoip-cn", "geoip-cn.json"),
    ]

    route_rules = [
        {"action": "sniff"},
        {"protocol": "dns", "action": "hijack-dns"},
        # L0
        {"ip_cidr": PRIVATE_CIDRS, "outbound": "direct"},
        {"domain_suffix": ["ts.net", "local"], "outbound": "direct"},
        # L2a
        {"domain_suffix": DOMESTIC_AI, "outbound": "direct"},
        # L2b
        {"rule_set": "ai-not-cn", "outbound": "AI"},
        {"rule_set": "openai", "outbound": "AI"},
        {"rule_set": "anthropic", "outbound": "AI"},
        {"rule_set": "google-gemini", "outbound": "AI"},
        {"rule_set": "aina", "outbound": "AI"},
        {"rule_set": "apple-intelligence-wildcard", "outbound": "AI"},
        # L2c
        {"rule_set": "cursor", "outbound": "AI"},
        # L3
        {"rule_set": "google", "outbound": "节点选择"},
        {"rule_set": "youtube", "outbound": "节点选择"},
        {"rule_set": "telegram", "outbound": "节点选择"},
        {"rule_set": "github", "outbound": "节点选择"},
        {"rule_set": "microsoft", "outbound": "direct"},
        {"rule_set": "apple", "outbound": "direct"},
        # L4
        {"rule_set": "cn", "outbound": "direct"},
        {"rule_set": "geoip-cn", "outbound": "direct"},
    ]

    return {
        "log": {"level": "info", "timestamp": True},
        "dns": {
            "servers": [
                {
                    "type": "udp",
                    "tag": "dns-bootstrap",
                    "server": "223.5.5.5",
                },
                {
                    "type": "udp",
                    "tag": "dns-tailscale",
                    "server": "100.100.100.100",
                },
                {
                    "type": "https",
                    "tag": "dns-cn",
                    "server": "223.5.5.5",
                    "domain_resolver": "dns-bootstrap",
                },
                {
                    "type": "https",
                    "tag": "dns-cn-backup",
                    "server": "1.12.12.12",
                    "domain_resolver": "dns-bootstrap",
                },
                {
                    "type": "https",
                    "tag": "dns-foreign",
                    "server": "1.1.1.1",
                    "domain_resolver": "dns-bootstrap",
                },
                {
                    "type": "https",
                    "tag": "dns-foreign-backup",
                    "server": "8.8.8.8",
                    "domain_resolver": "dns-bootstrap",
                },
            ],
            "rules": [
                {"domain_suffix": "ts.net", "server": "dns-tailscale"},
                {"rule_set": ["private", "cn"], "server": "dns-cn"},
                {"rule_set": "geolocation-not-cn", "server": "dns-foreign"},
            ],
            "final": "dns-cn",
            "strategy": "ipv4_only",
        },
        "inbounds": [
            {
                "type": "mixed",
                "tag": "mixed-in",
                "listen": "127.0.0.1",
                "listen_port": 7890,
            }
        ],
        "outbounds": [
            {
                "type": "selector",
                "tag": "节点选择",
                "outbounds": ["自动测速", "direct"],
                "default": "自动测速",
            },
            {
                "type": "urltest",
                "tag": "自动测速",
                "outbounds": ["proxy-example"],
                "url": "http://www.gstatic.com/generate_204",
                "interval": "10m",
                "tolerance": 50,
            },
            {
                "type": "selector",
                "tag": "AI",
                "outbounds": ["ai"],
                "default": "ai",
            },
            {
                "type": "socks",
                "tag": "ai",
                "server": "127.0.0.1",
                "server_port": 1,
                "domain_resolver": "dns-bootstrap",
            },
            {
                "type": "socks",
                "tag": "proxy-example",
                "server": "127.0.0.1",
                "server_port": 1,
                "domain_resolver": "dns-bootstrap",
            },
            {"type": "direct", "tag": "direct"},
        ],
        "route": {
            "rules": route_rules,
            "rule_set": [
                {
                    "type": "local",
                    "tag": tag,
                    "format": "source",
                    "path": f"./rules/sing-box/{fname}",
                }
                for tag, fname in rule_sets_meta
            ],
            "final": "节点选择",
            "auto_detect_interface": True,
            "default_domain_resolver": "dns-cn",
        },
        "experimental": {
            "clash_api": {
                "external_controller": "127.0.0.1:9090",
                "default_mode": "rule",
            }
        },
    }


def count_shadowrocket_drops() -> dict[str, int]:
    dropped: dict[str, int] = {}
    for path in sorted(SHADOW.glob("*.list")):
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            kind = line.split(",", 1)[0].strip().upper()
            if kind in ("USER-AGENT", "IP-ASN"):
                dropped[kind] = dropped.get(kind, 0) + 1
    return dropped


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    mapping = {
        "ai-not-cn.json": MIHOMO / "category-ai-not-cn.list",
        "openai.json": MIHOMO / "openai.list",
        "anthropic.json": MIHOMO / "anthropic.list",
        "google-gemini.json": MIHOMO / "google-gemini.list",
        "google.json": MIHOMO / "google.list",
        "youtube.json": MIHOMO / "youtube.list",
        "telegram.json": MIHOMO / "telegram.list",
        "github.json": MIHOMO / "github.list",
        "microsoft.json": MIHOMO / "microsoft.list",
        "apple.json": MIHOMO / "apple.list",
        "cn.json": MIHOMO / "cn.list",
        "private.json": MIHOMO / "private.list",
        "geolocation-not-cn.json": MIHOMO / "geolocation-not-cn.list",
    }
    for fname, src in mapping.items():
        write_json(OUT_DIR / fname, convert_mihomo_domain_list(src))
        print(f"wrote {fname} from {src.name}")

    aina, aina_drop = convert_classical(MIHOMO / "AINA.txt")
    write_json(OUT_DIR / "aina.json", aina)
    print(f"wrote aina.json dropped={aina_drop}")

    write_json(OUT_DIR / "geoip-cn.json", convert_ipcidr_list(MIHOMO / "geoip-cn.list"))
    print("wrote geoip-cn.json")

    write_json(OUT_DIR / "cursor.json", build_cursor_ruleset())
    print("wrote cursor.json")

    write_json(OUT_DIR / "apple-intelligence-wildcard.json", build_apple_intel_wildcard())
    print("wrote apple-intelligence-wildcard.json")

    write_json(ROOT / "sing-box-AI.json", build_main_config())
    print("wrote sing-box-AI.json")

    drops = count_shadowrocket_drops()
    print("shadowrocket USER-AGENT/IP-ASN totals:", drops)

    # quick sanity
    cursor = json.loads((OUT_DIR / "cursor.json").read_text())
    c0 = cursor["rules"][0]
    assert "auth.grokusercontent.com" in c0["domain"]
    assert "api5.cursor.sh" in c0["domain_keyword"]
    wild = json.loads((OUT_DIR / "apple-intelligence-wildcard.json").read_text())
    assert len(wild["rules"][0]["domain_regex"]) == 3
    print("sanity ok")


if __name__ == "__main__":
    main()

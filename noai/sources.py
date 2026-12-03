"""Fetch and parse community sources."""
from __future__ import annotations

import urllib.request
from datetime import date

from .model import Entry, normalize_domain, is_valid_domain


def fetch_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "noai-blocklist/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_hosts(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        host = parts[1] if len(parts) >= 2 and parts[0] in ("0.0.0.0", "127.0.0.1", "::", "::1") else parts[0]
        host = normalize_domain(host)
        if is_valid_domain(host) and host not in ("localhost", "localhost.localdomain"):
            out.append(host)
    return out


def parse_domains(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("!") or not line:
            continue
        host = normalize_domain(line.lstrip("||").split("^")[0])
        if is_valid_domain(host):
            out.append(host)
    return out


def load_source(src: dict, cache: dict[str, str] | None = None) -> list[Entry]:
    if not src.get("enabled", True):
        return []
    text = (cache or {}).get(src["id"]) or fetch_text(src["url"])
    hosts = parse_hosts(text) if src.get("format") == "hosts" else parse_domains(text)
    today = date.today().isoformat()
    return [Entry(domain=h, vendor="community", type=src.get("type_default", "generated-content"),
                  tier="community", source=src["id"], added=today) for h in hosts]

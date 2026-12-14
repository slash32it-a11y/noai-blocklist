"""Data model and validation for block list entries."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from datetime import date
from typing import Iterable

TYPES = {
    "chat", "api", "image", "video", "voice", "music", "coding", "companion",
    "search", "writing", "meeting", "local", "platform", "embedded",
    "generated-content", "homework", "humanizer",
    # v0.2.0 (QA SB-09/10/11): grammar = grammar checkers only (the education profile allows them);
    # answer-site = answer/document libraries with AI added; proxy = web proxies;
    # cloud-browser = cloud browsers and cloud phones that run apps on a remote machine.
    "grammar", "answer-site", "proxy", "cloud-browser",
}
TIERS = ("core", "approved", "community", "candidate")

_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$")


def normalize_domain(d: str) -> str:
    d = d.strip().lower().rstrip(".")
    if d.startswith("*."):
        d = d[2:]
    return d


def is_valid_domain(d: str) -> bool:
    return bool(_DOMAIN_RE.match(d))


def parent_chain(d: str) -> list[str]:
    """example: a.b.c.com -> [a.b.c.com, b.c.com, c.com]"""
    parts = d.split(".")
    return [".".join(parts[i:]) for i in range(len(parts) - 1)]


@dataclass
class Entry:
    domain: str
    vendor: str
    type: str
    tier: str
    source: str
    added: str
    note: str = ""
    last_resolved: str | None = None

    def validate(self) -> list[str]:
        errs = []
        if not is_valid_domain(self.domain):
            errs.append(f"invalid domain: {self.domain!r}")
        if self.type not in TYPES:
            errs.append(f"{self.domain}: unknown type {self.type!r}")
        if self.tier not in TIERS:
            errs.append(f"{self.domain}: unknown tier {self.tier!r}")
        if not self.vendor:
            errs.append(f"{self.domain}: missing vendor")
        if not self.source:
            errs.append(f"{self.domain}: missing source")
        try:
            date.fromisoformat(str(self.added))
        except ValueError:
            errs.append(f"{self.domain}: bad added date {self.added!r}")
        return errs

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AppIds:
    """Per-platform app identifiers for a vendor."""
    vendor: str
    type: str
    tier: str
    verified: bool = True
    android: list[str] = field(default_factory=list)
    ios: list[str] = field(default_factory=list)
    windows_exe: list[str] = field(default_factory=list)
    windows_appx: list[str] = field(default_factory=list)
    macos_bundle: list[str] = field(default_factory=list)
    linux_paths: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def vendors_to_entries(vendors: Iterable[dict], tier: str) -> tuple[list[Entry], list[AppIds]]:
    entries, apps = [], []
    for v in vendors:
        for d in v.get("domains", []):
            entries.append(Entry(
                domain=normalize_domain(d),
                vendor=v["vendor"],
                type=v.get("type", "chat"),
                tier=tier,
                source=v.get("source", "manual"),
                added=str(v.get("added", date.today().isoformat())),
                note=v.get("note", ""),
            ))
        if any(v.get(k) for k in ("android", "ios", "windows_exe", "windows_appx", "macos_bundle", "linux_paths")):
            apps.append(AppIds(
                vendor=v["vendor"], type=v.get("type", "chat"), tier=tier,
                verified=bool(v.get("verified_ids", True)),
                android=v.get("android", []), ios=v.get("ios", []),
                windows_exe=v.get("windows_exe", []), windows_appx=v.get("windows_appx", []),
                macos_bundle=v.get("macos_bundle", []),
                linux_paths=v.get("linux_paths", []),
            ))
    return entries, apps

"""Candidate queue: new hosts wait here until a human approves or rejects them."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

CAND = Path("data/candidates.yaml")
APPROVED = Path("data/approved.yaml")
REJECTED = Path("data/rejected.yaml")


def _load(p: Path, key: str) -> list[dict]:
    if not p.exists():
        return []
    return (yaml.safe_load(p.read_text()) or {}).get(key, []) or []


def _save(p: Path, key: str, items: list[dict], header: str = "") -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(header + yaml.safe_dump({key: items}, sort_keys=False, allow_unicode=True))


def queue(domains: list[str], source: str, reason: str) -> int:
    existing = {c["domain"] for c in _load(CAND, "candidates")}
    rejected = {r["domain"] for r in _load(REJECTED, "rejected")}
    approved = {d for v in _load(APPROVED, "vendors") for d in v.get("domains", [])}
    new = [d for d in domains if d not in existing | rejected | approved]
    items = _load(CAND, "candidates") + [
        {"domain": d, "source": source, "reason": reason, "found": date.today().isoformat()} for d in new
    ]
    _save(CAND, "candidates", items, "# Review queue. Approve with: noai review approve <domain> --vendor X --type chat\n")
    return len(new)


def approve(domain: str, vendor: str, type_: str, note: str = "") -> None:
    cands = _load(CAND, "candidates")
    cands = [c for c in cands if c["domain"] != domain]
    _save(CAND, "candidates", cands, "# Review queue.\n")
    vendors = _load(APPROVED, "vendors")
    for v in vendors:
        if v["vendor"] == vendor and v.get("type") == type_:
            if domain not in v["domains"]:
                v["domains"].append(domain)
            break
    else:
        vendors.append({"vendor": vendor, "type": type_, "domains": [domain],
                        "source": "review", "added": date.today().isoformat(), "note": note})
    _save(APPROVED, "vendors", vendors, "# Human-approved additions. Tier: approved.\n")


def reject(domain: str, reason: str) -> None:
    cands = [c for c in _load(CAND, "candidates") if c["domain"] != domain]
    _save(CAND, "candidates", cands, "# Review queue.\n")
    rej = _load(REJECTED, "rejected")
    rej.append({"domain": domain, "reason": reason, "date": date.today().isoformat()})
    _save(REJECTED, "rejected", rej, "# Reviewed and rejected. Never re-queued.\n")


def pending() -> list[dict]:
    return _load(CAND, "candidates")

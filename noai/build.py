"""Assemble the list: load tiers, merge, enforce protected, dedupe, validate, export."""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from . import __version__
from .model import Entry, AppIds, vendors_to_entries, parent_chain, normalize_domain
from .sources import load_source
from .resolve import resolve_all, discover_siblings
from .review import queue
from .sign import sign, verify, KEY_DIR


class BuildError(Exception):
    pass


def load_yaml(p: str | Path) -> dict:
    return yaml.safe_load(Path(p).read_text()) or {}


def load_tiers(data_dir: Path) -> tuple[list[Entry], list[AppIds], dict]:
    core = load_yaml(data_dir / "core.yaml")
    approved = load_yaml(data_dir / "approved.yaml")
    e1, a1 = vendors_to_entries(core.get("vendors", []), "core")
    e2, a2 = vendors_to_entries(approved.get("vendors", []), "approved")
    extras = {"path_rules": core.get("path_rules", []), "os_policies": core.get("os_policies", {})}
    return e1 + e2, a1 + a2, extras


def load_protected(data_dir: Path) -> set[str]:
    return {normalize_domain(d) for d in load_yaml(data_dir / "protected.yaml").get("protected", [])}


def enforce_protected(entries: list[Entry], protected: set[str]) -> tuple[list[Entry], list[str]]:
    """Drop community entries that would block a protected host; fail hard on core/approved."""
    kept, violations, dropped = [], [], []
    for e in entries:
        hit = e.domain in protected or any(p in protected for p in parent_chain(e.domain)[1:] if p == e.domain)
        # A block entry matches a protected host when the entry IS the protected host or a parent of it.
        blocks_protected = e.domain in protected or any(
            prot == e.domain or prot.endswith("." + e.domain) for prot in protected
        )
        if blocks_protected:
            if e.tier in ("core", "approved"):
                violations.append(f"{e.tier} entry {e.domain} ({e.vendor}) would block a protected host")
            else:
                dropped.append(e.domain)
            continue
        kept.append(e)
    if violations:
        raise BuildError("; ".join(violations))
    return kept, dropped


def dedupe(entries: list[Entry]) -> list[Entry]:
    """Keep the highest tier per domain; drop subdomains already covered by a blocked parent of the same tier or higher."""
    rank = {"core": 0, "approved": 1, "community": 2, "candidate": 3}
    best: dict[str, Entry] = {}
    for e in entries:
        cur = best.get(e.domain)
        if cur is None or rank[e.tier] < rank[cur.tier]:
            best[e.domain] = e
    out = []
    for d, e in best.items():
        covered = any(p in best and rank[best[p].tier] <= rank[e.tier] for p in parent_chain(d)[1:])
        if not covered:
            out.append(e)
    return sorted(out, key=lambda x: (rank[x.tier], x.vendor.lower(), x.domain))


def build(config_path: str = "config.yaml", data_dir: str = "data", do_resolve: bool = False,
          fetch: bool = True, source_cache: dict | None = None) -> dict:
    cfg = load_yaml(config_path)
    ddir = Path(data_dir)
    entries, apps, extras = load_tiers(ddir)
    protected = load_protected(ddir)

    errs = [m for e in entries for m in e.validate()]
    if errs:
        raise BuildError("; ".join(errs[:10]))

    community: list[Entry] = []
    source_status = {}
    if fetch:
        for src in cfg.get("sources", []):
            try:
                got = load_source(src, source_cache)
                community += got
                source_status[src["id"]] = {"ok": True, "count": len(got)}
            except Exception as ex:  # network may be unavailable; never fail the build on a community source
                source_status[src["id"]] = {"ok": False, "error": str(ex)[:120]}

    core_domains = {e.domain for e in entries}
    # Community hosts that overlap a core vendor's parent are already covered; others stay community-tier.
    all_entries, dropped = enforce_protected(entries + community, protected)
    all_entries = dedupe(all_entries)

    resolution = {}
    discovered: list[str] = []
    if do_resolve:
        ce = [e.domain for e in all_entries if e.tier in ("core", "approved")]
        resolution = resolve_all(ce, cfg.get("resolve_timeout_s", 3))
        for e in all_entries:
            if resolution.get(e.domain):
                e.last_resolved = date.today().isoformat()
        discovered = discover_siblings(ce, cfg.get("discovery_prefixes", []), cfg.get("resolve_timeout_s", 3))
        # Skip anything already listed in core/approved or covered by a blocked parent.
        known = {e.domain for e in entries}
        discovered = [d for d in discovered
                      if d not in known and not any(p in known for p in parent_chain(d)[1:])]
        if discovered:
            queue(discovered, "discovery", "sibling host of a core domain resolved")

    by_tier = Counter(e.tier for e in all_entries)
    by_type = Counter(e.type for e in all_entries)
    payload = {
        "name": cfg.get("list_name", "NoAI block list"),
        "publisher": cfg.get("publisher", ""),
        "homepage": cfg.get("homepage", ""),
        "generator_version": __version__,
        "version": datetime.now(timezone.utc).strftime("%Y.%m.%d.%H%M"),
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profiles": cfg.get("profiles", {}),
        "counts": {"total": len(all_entries), "by_tier": dict(by_tier), "by_type": dict(by_type),
                   "vendors": len({e.vendor for e in all_entries if e.tier != "community"})},
        "sources": source_status,
        "protected_dropped": dropped,
        "entries": [e.to_dict() for e in all_entries],
        "apps": [a.to_dict() for a in apps],
        "path_rules": extras["path_rules"],
        "os_policies": extras["os_policies"],
        "discovered_pending_review": discovered,
    }
    return payload


def export(payload: dict, out_dir: str = "dist", sign_it: bool = True) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []

    signed = sign(payload) if sign_it and (KEY_DIR / "noai_signing.key").exists() else {"payload": payload, "signature": None}
    p = out / "blocklist.json"
    p.write_text(json.dumps(signed, indent=1, ensure_ascii=False))
    written.append(p)
    if signed["signature"] and not verify(signed):
        raise BuildError("signature failed to verify after signing")
    # Detached form for apps: exact canonical bytes + base64 signature. Apps verify the bytes
    # as downloaded, so no JSON canonicalisation is needed on the device.
    from .sign import canonical
    (out / "blocklist.payload.json").write_bytes(canonical(payload))
    (out / "blocklist.sig").write_text(signed["signature"]["sig"] if signed["signature"] else "")
    written += [out / "blocklist.payload.json", out / "blocklist.sig"]

    entries = payload["entries"]
    prof = payload["profiles"]
    for name, rules in prof.items():
        sel = [e for e in entries if e["tier"] in rules["tiers"] and e["type"] not in rules.get("exclude_types", [])]
        doms = sorted({e["domain"] for e in sel})
        hdr = (f"# {payload['name']} — profile {name} — v{payload['version']}\n"
               f"# {len(doms)} domains. Verify against blocklist.json signature before use.\n")
        (out / f"{name}.domains.txt").write_text(hdr + "\n".join(doms) + "\n")
        (out / f"{name}.hosts").write_text(hdr + "".join(f"0.0.0.0 {d}\n" for d in doms))
        # Pi-hole / AdGuard / NextDNS denylist (wildcard style)
        (out / f"{name}.adblock.txt").write_text(hdr.replace("#", "!") + "".join(f"||{d}^\n" for d in doms))
        written += [out / f"{name}.domains.txt", out / f"{name}.hosts", out / f"{name}.adblock.txt"]

    # Per-platform app lists
    apps = payload["apps"]
    plat = {
        "android_packages.txt": sorted({x for a in apps for x in a["android"]}),
        "ios_bundles.txt": sorted({x for a in apps for x in a["ios"]}),
        "windows_exes.txt": sorted({x for a in apps for x in a["windows_exe"]}),
        "windows_appx.txt": sorted({x for a in apps for x in a["windows_appx"]}),
        "macos_bundles.txt": sorted({x for a in apps for x in a["macos_bundle"]}),
        "linux_paths.txt": sorted({x for a in apps for x in a["linux_paths"]}),
    }
    for fn, items in plat.items():
        (out / fn).write_text("\n".join(items) + ("\n" if items else ""))
        written.append(out / fn)

    # Review report
    rep = out / "REPORT.md"
    c = payload["counts"]
    unverified = [a["vendor"] for a in apps if not a["verified"]]
    rep.write_text(
        f"# {payload['name']} v{payload['version']}\n\n"
        f"Published {payload['published_at']}\n\n"
        f"- Domains: {c['total']} (core {c['by_tier'].get('core',0)}, approved {c['by_tier'].get('approved',0)}, community {c['by_tier'].get('community',0)})\n"
        f"- Vendors (core+approved): {c['vendors']}\n"
        f"- By type: {', '.join(f'{k} {v}' for k, v in sorted(c['by_type'].items()))}\n"
        f"- Sources: {', '.join(f'{k} {'ok' if v['ok'] else 'FAILED'}' for k, v in payload['sources'].items()) or 'none'}\n"
        f"- Community entries dropped for touching a protected host: {len(payload['protected_dropped'])}\n"
        f"- App IDs still unverified (confirm on device): {', '.join(unverified) or 'none'}\n"
        f"- New hosts queued for review: {len(payload['discovered_pending_review'])}\n"
    )
    written.append(rep)
    return written

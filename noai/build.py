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
    extras = {"path_rules": check_path_rules(core.get("path_rules", [])), "os_policies": check_os_policies(core.get("os_policies", {}))}
    return e1 + e2, a1 + a2, extras


# Page rules (AI inside ordinary sites). The apps (Android Guard.kt, Windows BrowserListRules.cs, Apple FenceRules.swift,
# Dart blocklist.dart, the browser extension's rules.js) check every rule again and drop a bad one. The same check here
# stops a bad rule from being published at all: a pattern with a character outside printable ASCII would make Safari
# reject the whole iPhone content blocker, and a pattern of "/" or "/*" would block a whole site.
import re as _re
_VENDOR = _re.compile(r"^[A-Za-z0-9 .'&()+-]{1,60}$")
_HOST = _re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")
_PATTERN = _re.compile(r'^/[!-"$-~]+$')        # printable ASCII after the slash, no "#", no spaces
MAX_PATH_RULES = 300


def path_rule_problem(vendor, host, pattern) -> str | None:
    if not isinstance(vendor, str) or not _VENDOR.match(vendor):
        return f"vendor {vendor!r}: letters, digits, spaces and . ' & ( ) + - only, at most 60"
    if not isinstance(host, str) or host != host.lower() or len(host) > 253 or not _HOST.match(host):
        return f"host {host!r}: a lower-case host name"
    if not isinstance(pattern, str) or not (2 <= len(pattern) <= 200) or not _PATTERN.match(pattern) or pattern[1] == "*":
        return f"pattern {pattern!r} on {host}: starts with '/', 2-200 printable ASCII characters, no spaces or '#', not '/*' (that is the whole site)"
    return None


# v2026-12-13: the Windows service refuses the WHOLE list (400 bad_list, "Turn on blocking" fails) if any policy key is
# outside the places it allows. Keep this pattern identical to InputRules.PolicyRx/EdgeAiName in AIFence.Service.
_WIN_POLICY = _re.compile(r"^HK(?:LM|CU)\\SOFTWARE\\Policies\\Microsoft\\(?P<area>Windows\\WindowsAI|Windows\\WindowsCopilot|Office\\16\.0\\Common\\AI|Edge)\\(?P<name>[A-Za-z0-9]{1,64})$", _re.I)
# v0.31: keep identical to InputRules.ExactOnOffKeys in AIFence.Service.
_WIN_EXTRA = (
    r"HKLM\SOFTWARE\Policies\WindowsNotepad\DisableAIFeatures",
    r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Paint\DisableCocreator",
    r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Paint\DisableGenerativeFill",
    r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Paint\DisableImageCreator",
)
_EDGE_AI = _re.compile(r"copilot|hub|sidebar|compose|discover|genai|^ai", _re.I)


def check_os_policies(policies) -> dict:
    problems = []
    for p in (policies or {}).get("windows", []) or []:
        key, val = str(p.get("key", "")), p.get("value")
        m = _WIN_POLICY.match(key)
        if not m or (m.group("area").lower() == "edge" and not _EDGE_AI.search(m.group("name"))):
            problems.append(f"{key}: the Windows service only accepts keys under HKLM/HKCU\\SOFTWARE\\Policies\\Microsoft\\(Windows\\WindowsAI|Windows\\WindowsCopilot|Office\\16.0\\Common\\AI|Edge)")
        elif not ((isinstance(val, int) and not isinstance(val, bool) and 0 <= val <= 100) or (isinstance(val, str) and len(val) <= 64 and val.isprintable())):
            problems.append(f"{key}: value must be a number 0-100 or a short string")
    # v0.31: exact keys only 0.31+ services accept, in their own field (older apps never send it).
    exact = {k.lower() for k in _WIN_EXTRA}
    for p in (policies or {}).get("windows_extra", []) or []:
        key, val = str(p.get("key", "")), p.get("value")
        if key.lower() not in exact:
            problems.append(f"{key}: windows_extra takes only the exact Notepad and Paint keys the 0.31 service allows")
        elif not (isinstance(val, int) and not isinstance(val, bool) and val in (0, 1)):
            problems.append(f"{key}: value must be 0 or 1")
    if problems:
        raise BuildError("os_policies.windows: " + "; ".join(problems))
    return policies


def check_path_rules(rules) -> list:
    if not isinstance(rules, list):
        raise BuildError("path_rules must be a list")
    problems, count = [], 0
    for r in rules:
        if not isinstance(r, dict) or not isinstance(r.get("paths"), list):
            problems.append(f"bad path rule {r!r}: needs host, paths (a list) and vendor")
            continue
        for p in r["paths"]:
            count += 1
            why = path_rule_problem(r.get("vendor"), r.get("host"), p)
            if why:
                problems.append(why)
    if count > MAX_PATH_RULES:
        problems.append(f"{count} page rules: the apps read at most {MAX_PATH_RULES}")
    if problems:
        raise BuildError("path_rules: " + "; ".join(problems))
    return rules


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
        "license": "CC BY-NC-SA 4.0 — https://creativecommons.org/licenses/by-nc-sa/4.0/ — credit: NoAI block list by Slash32, https://aifence.ca",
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
               f"# {len(doms)} domains. Verify against blocklist.json signature before use.\n"
               f"# Licence: CC BY-NC-SA 4.0 (non-commercial, credit 'NoAI block list by Slash32, https://aifence.ca'). Commercial use: hello@aifence.ca\n")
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

    # Index page for the published site (GitHub Pages root)
    c = payload["counts"]
    files = [("blocklist.json", "Signed master list (JSON): entries, app IDs, path rules, OS policies"),
             ("blocklist.payload.json", "Canonical payload bytes (what the app verifies)"),
             ("blocklist.sig", "Ed25519 signature of the payload (base64)"),
             ("standard.domains.txt", "Standard profile, plain domains: NextDNS, DNSFilter, UniFi, Cloudflare Gateway"),
             ("standard.hosts", "Standard profile, hosts format: Pi-hole, AdGuard Home, Windows hosts"),
             ("standard.adblock.txt", "Standard profile, ||domain^ format: uBlock, AdGuard, NextDNS denylist"),
             ("education.domains.txt", "Education profile (grammar checkers allowed)"),
             ("strict.domains.txt", "Strict profile (adds community entries)"),
             ("android_packages.txt", "Android package IDs"), ("ios_bundles.txt", "iOS bundle IDs"),
             ("windows_exes.txt", "Windows executables"), ("windows_appx.txt", "Windows Store package families"),
             ("macos_bundles.txt", "macOS bundle IDs"), ("linux_paths.txt", "Linux binary paths"), ("REPORT.md", "Build report")]
    rows = "".join(f"<tr><td><a href='{f}'>{f}</a></td><td>{d}</td></tr>" for f, d in files if (out / f).exists())
    (out / "index.html").write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{payload['name']}</title>
<style>body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:860px;margin:40px auto;padding:0 20px;color:#14233A;line-height:1.5}}
h1{{letter-spacing:-.5px}} table{{border-collapse:collapse;width:100%}} td{{padding:8px 10px;border-bottom:1px solid #E3E8EF;vertical-align:top}}
code{{background:#F1F4F8;padding:2px 6px;border-radius:6px}} .m{{color:#5B6B82}} a{{color:#2F80ED}}</style></head><body>
<h1>{payload['name']}</h1>
<p class="m">Version <code>{payload['version']}</code> · published {payload['published_at']} · {c['total']} domains
(core {c['by_tier'].get('core',0)}, approved {c['by_tier'].get('approved',0)}, community {c['by_tier'].get('community',0)}) · {c['vendors']} vendors · by {payload.get('publisher','')}</p>
<p>A reviewed, signed list of AI chatbots, apps, API hosts and built-in assistants, for device-level blocking. Shared platform domains (google.com, microsoft.com) are never listed; only the exact AI hosts. Updated daily; new vendors are reviewed by a person before they ship.</p>
<h2>Files</h2><table>{rows}</table>
<h2>Use it</h2>
<ul><li><b>NextDNS:</b> Denylist → paste the contents of <code>standard.domains.txt</code> (or use the API).</li>
<li><b>Pi-hole / AdGuard Home:</b> add <code>standard.hosts</code> as a blocklist URL.</li>
<li><b>UniFi / Cloudflare Gateway / DNSFilter:</b> import <code>standard.domains.txt</code> as a custom category.</li>
<li><b>Apps:</b> fetch <code>blocklist.payload.json</code> and <code>blocklist.sig</code>, verify with the publisher's Ed25519 public key, then apply.</li></ul>
<p class="m">Licence: data <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/">CC BY-NC-SA 4.0</a> (free for homes, schools and internal use; commercial use needs a licence, hello@aifence.ca) · generator code MIT.</p>
<p class="m">Source and issues: <a href="https://github.com/slash32it-a11y/noai-blocklist">github.com/slash32it-a11y/noai-blocklist</a> · the open list behind <a href="https://aifence.ca">AI Fence</a> · <a href="https://slash32.ca">Slash32</a></p>
</body></html>""")
    written.append(out / "index.html")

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

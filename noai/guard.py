"""Guard for the unattended daily publish.

The daily job rebuilds the list so new hosts from the community sources reach devices without anyone pushing a
change. Nobody looks at that build, so it is published only when it is safe to:

* every community source answered (a source that is down would otherwise drop all its hosts from the list);
* nothing but community hosts changed (core, approved, apps, page rules, OS policies and profiles change only
  through a reviewed push to main);
* the change is small: a few hosts added or removed, not a list that doubled or emptied.

Anything else stops the job with an error, and a person publishes by hand ("Run workflow") after a look.
When nothing changed, nothing is published, so the list's version stays the date its content last changed.
"""
from __future__ import annotations

import json

# One day's change in the community hosts. More than this needs a person.
MAX_ADDED = 150
MAX_REMOVED = 50


def _community(payload: dict) -> set[str]:
    return {e["domain"] for e in payload.get("entries", []) if e.get("tier") == "community"}


def _reviewed(payload: dict) -> str:
    """Everything that only a reviewed push may change, in one comparable form."""
    entries = sorted(
        (json.dumps({k: v for k, v in e.items() if k != "last_resolved"}, sort_keys=True)
         for e in payload.get("entries", []) if e.get("tier") != "community"))
    return json.dumps({
        "entries": entries,
        "apps": payload.get("apps"),
        "path_rules": payload.get("path_rules"),
        "os_policies": payload.get("os_policies"),
        "profiles": payload.get("profiles"),
    }, sort_keys=True)


def sources_down(payload: dict) -> list[str]:
    """The community sources that did not answer for this build. A build made while one is down has none of that
    source's hosts, so publishing it drops them from every device (this happened on 27 Dec 2026: a push published
    while the source answered 503, and the list went out with no community hosts at all)."""
    return sorted(k for k, v in (payload.get("sources") or {}).items() if not v.get("ok"))


def check(new: dict, old: dict, max_added: int = MAX_ADDED, max_removed: int = MAX_REMOVED) -> tuple[str, str]:
    """Returns ("publish" | "skip" | "stop", why)."""
    failed = sources_down(new)
    if failed:
        return "stop", f"community source did not answer: {', '.join(failed)}"
    if not (new.get("sources") or {}) and _community(old):
        return "stop", "the build has no community sources but the published list has community hosts"
    if _reviewed(new) != _reviewed(old):
        return "stop", "core, approved, apps, rules or profiles differ from the published list (publish those with a push to main)"
    a, b = _community(new), _community(old)
    added, removed = sorted(a - b), sorted(b - a)
    if not added and not removed:
        return "skip", "no change"
    if len(added) > max_added:
        return "stop", f"{len(added)} hosts added in one day (limit {max_added}): {', '.join(added[:10])} …"
    if len(removed) > max_removed:
        return "stop", f"{len(removed)} hosts removed in one day (limit {max_removed}): {', '.join(removed[:10])} …"
    parts = []
    if added:
        parts.append(f"+{len(added)}: {', '.join(added[:20])}{' …' if len(added) > 20 else ''}")
    if removed:
        parts.append(f"-{len(removed)}: {', '.join(removed[:20])}{' …' if len(removed) > 20 else ''}")
    return "publish", "; ".join(parts)

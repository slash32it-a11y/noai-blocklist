"""Build safety tests. Run: python -m pytest -q"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from noai import build as b, sign  # noqa: E402
from noai.model import parent_chain  # noqa: E402


@pytest.fixture(scope="module")
def payload():
    return b.build(fetch=False)


def test_core_entries_validate(payload):
    assert payload["counts"]["by_tier"]["core"] > 50


def test_no_protected_host_blocked(payload):
    protected = b.load_protected(ROOT / "data")
    blocked = {e["domain"] for e in payload["entries"]}
    for prot in protected:
        assert prot not in blocked, f"protected {prot} is blocked"
        for parent in parent_chain(prot)[1:]:
            assert parent not in blocked, f"protected {prot} blocked via parent {parent}"


def test_no_duplicate_domains(payload):
    doms = [e["domain"] for e in payload["entries"]]
    assert len(doms) == len(set(doms))


def test_every_entry_has_provenance(payload):
    for e in payload["entries"]:
        assert e["vendor"] and e["source"] and e["added"] and e["type"], e


def test_core_only_from_known_shared_parents_is_specific(payload):
    """A core entry must never be a bare shared platform domain."""
    shared = {"google.com", "microsoft.com", "apple.com", "github.com", "adobe.com", "cloudflare.com"}
    for e in payload["entries"]:
        if e["tier"] == "core":
            assert e["domain"] not in shared


def test_core_violation_fails_build(tmp_path, monkeypatch):
    """If someone adds google.com to core, the build must refuse."""
    from noai.model import Entry
    bad = [Entry("google.com", "X", "chat", "core", "manual", "2026-12-02")]
    with pytest.raises(b.BuildError):
        b.enforce_protected(bad, {"google.com"})


def test_signature_roundtrip(tmp_path, payload):
    sign.KEY_DIR = tmp_path
    sign.keygen()
    signed = sign.sign(payload, tmp_path / "noai_signing.key")
    assert sign.verify(signed, tmp_path / "noai_signing.pub")
    signed["payload"]["entries"].append({"domain": "evil.example", "vendor": "x", "type": "chat",
                                         "tier": "core", "source": "x", "added": "2026-12-02", "note": "", "last_resolved": None})
    assert not sign.verify(signed, tmp_path / "noai_signing.pub")


def _profile(payload, name):
    p = payload["profiles"][name]
    return {e["domain"] for e in payload["entries"] if e["tier"] in p["tiers"] and e["type"] not in p["exclude_types"]}


def test_profiles_exclude_types(payload):
    edu = payload["profiles"]["education"]
    sel = [e for e in payload["entries"] if e["tier"] in edu["tiers"] and e["type"] not in edu["exclude_types"]]
    assert all(e["type"] != "grammar" for e in sel)
    assert any(e["domain"] == "chatgpt.com" for e in sel)


def test_education_blocks_essay_writers_and_chatbots(payload):
    """QA SB-10: only genuine grammar checkers stay open in education; Grammarly and QuillBot are blocked in standard."""
    edu, std, strict = _profile(payload, "education"), _profile(payload, "standard"), _profile(payload, "strict")
    for d in ("chatsonic.com", "myessaywriter.ai", "jasper.ai", "quillbot.com", "writesonic.com"):
        assert d in edu, d
    assert "grammarly.com" not in edu
    assert {"grammarly.com", "quillbot.com"} <= std and {"grammarly.com", "quillbot.com"} <= strict


def test_new_types_by_profile(payload):
    """QA SB-09/SB-11: proxies everywhere; answer sites and cloud browsers in education and strict, not standard."""
    edu, std, strict = _profile(payload, "education"), _profile(payload, "standard"), _profile(payload, "strict")
    assert "croxyproxy.com" in std and "croxyproxy.com" in edu and "croxyproxy.com" in strict
    for d in ("chegg.com", "now.gg", "browserling.com"):
        assert d not in std and d in edu and d in strict, d
    for d in ("brainly.com", "mathway.com", "muse.ai", "alexa.amazon.com", "hf.space"):
        assert d in std and d in edu, d


def test_amazon_shopping_never_blocked(payload):
    blocked = {e["domain"] for e in payload["entries"]}
    assert "amazon.com" not in blocked and "www.amazon.com" not in blocked
    assert "alexa.amazon.com" in blocked


def test_google_ai_shortcut_rule(payload):
    rules = [(r["host"], p) for r in payload["path_rules"] for p in r["paths"]]
    assert ("www.google.com", "/ai") in rules and ("www.google.com", "/aimode") in rules


def test_path_rules_checked():
    assert b.path_rule_problem("Microsoft Copilot", "bing.com", "/chat") is None
    assert b.path_rule_problem("Duck.ai", "duckduckgo.com", "/?q=*&ia=chat") is None
    assert b.path_rule_problem("X", "bing.com", "/") is not None            # whole site
    assert b.path_rule_problem("X", "bing.com", "/*x") is not None          # whole site
    assert b.path_rule_problem("X", "bing.com", "/caf\u00e9") is not None   # not ASCII (would break Safari)
    assert b.path_rule_problem("X", "bing.com", "/a b") is not None
    assert b.path_rule_problem("X", "bing.com", "/a#b") is not None
    assert b.path_rule_problem("X", "Bing.com", "/chat") is not None
    with pytest.raises(b.BuildError):
        b.check_path_rules([{"host": "bing.com", "paths": ["/ok", "/"], "vendor": "X"}])

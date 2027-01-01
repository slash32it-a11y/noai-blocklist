"""noai command line."""
from __future__ import annotations

import argparse
import json
import sys

from . import build as b, guard, review, sign


def main(argv=None):
    ap = argparse.ArgumentParser(prog="noai", description="AI Fence block list generator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    k = sub.add_parser("keygen", help="create the Ed25519 signing key pair in ./keys")
    k.add_argument("--force", action="store_true")

    bl = sub.add_parser("build", help="build, sign and export the list")
    bl.add_argument("--resolve", action="store_true", help="resolve hosts and discover siblings (needs DNS)")
    bl.add_argument("--no-fetch", action="store_true", help="skip community sources")
    bl.add_argument("--no-sign", action="store_true")
    bl.add_argument("--out", default="dist")

    v = sub.add_parser("verify", help="verify a signed blocklist.json")
    v.add_argument("path")

    g = sub.add_parser("guard", help="daily publish: is this build safe to publish without a person looking?")
    g.add_argument("new", help="the build's blocklist.payload.json")
    g.add_argument("old", nargs="?", help="the published blocklist.payload.json. Left out (a push or a manual run): "
                                          "only checks that every community source answered")

    r = sub.add_parser("review", help="manage the candidate queue")
    rs = r.add_subparsers(dest="rcmd", required=True)
    rs.add_parser("list")
    ra = rs.add_parser("approve")
    ra.add_argument("domain"); ra.add_argument("--vendor", required=True); ra.add_argument("--type", required=True)
    ra.add_argument("--note", default="")
    rr = rs.add_parser("reject")
    rr.add_argument("domain"); rr.add_argument("--reason", required=True)

    a = ap.parse_args(argv)

    if a.cmd == "keygen":
        priv, pub = sign.keygen(a.force)
        print(f"private key: {priv}\npublic key:  {pub}  (ship this one inside the app)")
    elif a.cmd == "build":
        payload = b.build(do_resolve=a.resolve, fetch=not a.no_fetch)
        files = b.export(payload, a.out, sign_it=not a.no_sign)
        c = payload["counts"]
        print(f"v{payload['version']}: {c['total']} domains "
              f"(core {c['by_tier'].get('core',0)}, approved {c['by_tier'].get('approved',0)}, "
              f"community {c['by_tier'].get('community',0)}), {c['vendors']} vendors")
        for f in files:
            print("  wrote", f)
        if payload["discovered_pending_review"]:
            print(f"  {len(payload['discovered_pending_review'])} new hosts queued in data/candidates.yaml")
    elif a.cmd == "verify":
        ok = sign.verify(json.load(open(a.path)))
        print("signature OK" if ok else "SIGNATURE INVALID")
        sys.exit(0 if ok else 1)
    elif a.cmd == "guard":
        if not a.old:
            down = guard.sources_down(json.load(open(a.new)))
            print(f"stop: community source did not answer: {', '.join(down)}. Nothing is published. Run it again later." if down
                  else "ok: every community source answered")
            sys.exit(1 if down else 0)
        verdict, why = guard.check(json.load(open(a.new)), json.load(open(a.old)))
        print(f"{verdict}: {why}")
        # exit 0 = publish, 3 = nothing changed, 1 = stopped for a person
        sys.exit({"publish": 0, "skip": 3}.get(verdict, 1))
    elif a.cmd == "review":
        if a.rcmd == "list":
            for c in review.pending():
                print(f"{c['domain']:40} {c['source']:12} {c['found']}  {c['reason']}")
        elif a.rcmd == "approve":
            review.approve(a.domain, a.vendor, a.type, a.note); print("approved", a.domain)
        elif a.rcmd == "reject":
            review.reject(a.domain, a.reason); print("rejected", a.domain)


if __name__ == "__main__":
    main()

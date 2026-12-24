# AI Fence block list generator

Produces a signed, versioned list of AI hosts, app IDs, path rules and OS policies that the AI Fence app (and any DNS filter) can apply. Built to stay current and defensible: every entry has a vendor, a type, a source and a date; shared platform domains can never be blocked; new hosts wait in a review queue until a person approves them.

## Layout

```
config.yaml            sources, profiles, discovery settings
data/core.yaml         hand-verified vendors (tier core)   ← you edit this
data/approved.yaml     human-approved additions (tier approved)
data/candidates.yaml   review queue (generated)
data/rejected.yaml     false positives, never re-queued
data/protected.yaml    hosts that must never be blocked; build fails if touched
keys/                  Ed25519 signing keys (private key never leaves the build machine)
dist/                  outputs
noai/                  generator code
tests/                 safety tests
```

## Quick start

```bash
pip install -r requirements.txt
python -m noai keygen                # once; ship keys/noai_signing.pub inside the app
python -m noai build                 # fetch community sources, merge, sign, export
python -m noai build --resolve       # also resolve hosts and discover sibling hosts (needs DNS)
python -m noai verify dist/blocklist.json
python -m pytest -q
```

## Outputs (dist/)

| File | Use |
| --- | --- |
| `blocklist.json` | Signed master list: entries, app IDs, path rules, OS policies, profiles. The app consumes this. |
| `standard.hosts`, `strict.hosts`, `education.hosts` | Hosts-file format for Pi-hole, AdGuard Home, Windows hosts |
| `*.domains.txt` | Plain domain list for NextDNS, DNSFilter, UniFi, Cloudflare Gateway |
| `*.adblock.txt` | `||domain^` format for AdGuard, uBlock, NextDNS denylist import |
| `android_packages.txt`, `ios_bundles.txt`, `windows_exes.txt`, `macos_bundles.txt`, `linux_paths.txt` | Per-platform app blocking |
| `REPORT.md` | What changed, what failed, what needs review |

## Tiers and profiles

- **core**: vendors verified by hand in `core.yaml`. Always blocked.
- **approved**: hosts promoted from the review queue.
- **community**: pulled from public AI block lists. Tagged; only the `strict` profile applies them.
- **candidate**: discovered but not yet reviewed. Never shipped.

Profiles (`standard`, `strict`, `education`) select tiers and can exclude types:

| Profile | Tiers | Leaves open (excluded types) |
| --- | --- | --- |
| standard | core, approved | `answer-site` (Chegg, Course Hero, Studocu), `cloud-browser` (now.gg, Browserling) |
| education | core, approved | `grammar` only (Grammarly); essay writers, paraphrasers (QuillBot) and chatbots are blocked |
| strict | core, approved, community | nothing |

## Keeping it legit

1. **Never block a shared parent.** `gemini.google.com` yes, `google.com` never. `data/protected.yaml` enforces this; a core violation fails the build, a community violation is dropped and reported.
2. **Provenance on every entry.** vendor, type, source, added date, last resolved date.
3. **Human review gate.** `build --resolve` queues newly discovered hosts in `data/candidates.yaml`. Promote with `python -m noai review approve host --vendor X --type chat`, or reject with a reason. Rejected hosts never come back.
4. **Unverified app IDs are flagged.** `verified_ids: false` on a vendor lists it in REPORT.md until confirmed on a real device.
5. **Signed output.** Devices verify the Ed25519 signature before applying a list; a tampered list is ignored.
6. **Dead-host pruning.** With `--resolve`, hosts that stop resolving are marked; drop them after `dead_after_days`.

## Weekly routine (15 minutes)

```bash
python -m noai build --resolve
python -m noai review list          # look at what discovery found
python -m noai review approve ...   # or reject ...
python -m noai build                # publish the final signed list
```

Automate the first and last steps with cron or GitHub Actions; keep the review step human.

## Adding a vendor

Add a block to `data/core.yaml`:

```yaml
  - vendor: NewBot
    type: chat
    domains: [newbot.ai, api.newbot.ai]
    android: [ai.newbot.app]
    verified_ids: false     # until checked on a device
    source: vendor-site
    added: 2026-12-10
```

Run the tests. If NewBot shares a domain with something on the protected list, the build will tell you.

## Licence

Generator code: MIT. List data: CC BY-NC-SA 4.0 — free for homes, schools, non-profits and internal company use with credit; commercial resale or bundling into a paid product needs a licence (hello@aifence.ca). See `LICENSE` and `DATA-LICENSE.md`.

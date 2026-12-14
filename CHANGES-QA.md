# Block list changes for QA findings SB-08 to SB-13 (2026-12-14)

Generator 0.1.0 -> **0.2.0** (`noai/__init__.py`), because there are four new entry types and new profile rules. The list version itself is the build timestamp (`YYYY.MM.DD.HHMM`) and goes up by itself on the next publish. A test build gave `2026.12.14.2111`.

Files changed: `data/core.yaml`, `data/protected.yaml`, `config.yaml`, `noai/model.py`, `noai/__init__.py`, `tests/test_build.py`, `README.md`. `os_policies` was not touched.

## New types and what each profile blocks

New types in `noai/model.py`:
- `grammar`: grammar checkers only.
- `answer-site`: answer and document libraries that have added AI.
- `proxy`: web proxies.
- `cloud-browser`: cloud browsers and cloud phones.

The apps read `profiles` from the signed list, and `exclude_types` works the same on Windows, Android and Dart. So the new types need no app change.

| Profile | Excludes | Blocks |
| --- | --- | --- |
| standard | `answer-site`, `cloud-browser` | Every AI tool, including Grammarly and QuillBot (owner decision), homework solvers, humanizers and web proxies |
| education | `grammar` | Everything standard blocks, plus answer sites and cloud browsers. Only Grammarly stays open. |
| strict | nothing | Everything, plus the community tier |

Domain counts from a test build with no community sources:
- Before: standard 376, education 350, strict 376.
- After: standard 417, education 423, strict 424.

The before and after numbers were each checked with a diff. No domain was removed from any profile.

## SB-10: the Education profile

- Before, education excluded type `writing`. That left 25 vendors open, among them Chatsonic, MyEssayWriter.ai, Jasper, Copy.ai, QuillBot, Rytr, Jenni, Sudowrite, Wordtune, Gamma and other slide generators, and ZeroGPT.
- Now education excludes only `grammar`:
  - Grammarly is the only vendor of type `grammar`.
  - Every `writing` vendor is now blocked in education.
- Chatsonic (`chatsonic.com`) is split off from Writesonic into its own vendor, type `chat`.
- QuillBot stays `writing`. It is a paraphraser first, so it is blocked in every profile, as the owner decided.
- Standard was already blocking Grammarly and QuillBot. That has not changed.
- No other grammar checker is listed yet. LanguageTool and ProWritingAid are open in every profile. If they are added later, they should be type `grammar`.

## Domains added

All are tier core, `added: 2026-12-14`. Each vendor's `source` field holds the link that proves it is an AI tool.

| Domain | Vendor / type | Proof |
| --- | --- | --- |
| muse.ai | Meta Muse / chat | https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/ ("rolling out ... on iOS, Android, and muse.ai") |
| liner.com | Liner (existing) / search | https://liner.com/en/features/research-agents ; Similarweb AI top 50 #32 |
| abacus.ai, chatllm.abacus.ai | Abacus.AI ChatLLM / chat | https://chatllm.abacus.ai/ (the subdomain is covered by its parent) |
| chatbotapp.ai | Chatbot App / chat | https://slashdot.org/software/p/Chatbot-App/ |
| chaton.ai | ChatOn (AIBY) / chat | https://www.similarweb.com/top-websites/ai-chatbots-and-tools (#47) |
| alexa.com, alexa.amazon.com | Alexa+ / chat | https://www.aboutamazon.com/news/devices/alexa-plus-web-ai-assistant ; Similarweb #45 |
| paperguide.ai | Paperguide / writing | https://paperguide.ai/ai-research-assistant/ |
| chatfai.com | ChatFAI / companion | https://similarlabs.com/p/chatfai |
| arvin.chat | Arvin / chat | https://toolradar.com/tools/arvin-ai.md |
| t3.chat | T3 Chat / chat | https://alternativeto.net/software/t3-chat/about |
| perchance.org | Perchance / image | https://www.geeksforgeeks.org/how-to-use-perchance-ai/ |
| hf.space | Hugging Face (existing) / platform | https://www.mintlify.com/gradio-app/gradio/features/sharing |
| gradio.live | Gradio share links / platform | same page ("https://07ff8706ab.gradio.live") |
| moonshot.ai | Kimi (Moonshot) (existing) / chat | https://en.wikipedia.org/wiki/Moonshot_AI |
| notebooklm.google | Google Gemini (existing) / chat | https://workspaceupdates.googleblog.com/2026/07/notebooklm-now-gemini-notebook.html |
| claudeusercontent.com | Anthropic (existing) / chat | https://pluto.security/learn/inside-claude-artifacts-how-your-agent-publishes-to-the-web/ |
| ai-hay.vn | AI Hay / chat | Similarweb AI top 50 #37 |
| reve.com | Reve / image | https://ai.g2.com/marketplace/tools/reve-image-reve |
| lovart.ai | Lovart / image | https://www.lovart.ai/es/features/ai-design-agent |
| sesame.com | Sesame / voice | https://sesame.com/research |
| hume.ai | Hume AI / voice | https://hume.ai/evi |
| jules.google | Google Jules / coding | https://blog.google/technology/google-labs/jules-now-available/ |
| stitch.withgoogle.com | Google Stitch / coding | https://developers.googleblog.com/en/stitch-a-new-way-to-design-uis/ |
| opal.withgoogle.com | Google Opal / coding | https://developers.googleblog.com/en/introducing-opal/ |
| studio.firebase.google.com, firebase.studio | Firebase Studio / coding | https://en.wikipedia.org/wiki/Firebase_Studio (shuts down 2027-03-22). firebase.studio is backed only by a site listing (webrate.org); drop it if you want first-party proof only. |
| kiro.dev | Kiro (AWS) / coding | https://kiro.dev/about/ |
| trae.ai | TRAE (ByteDance) / coding | https://slashdot.org/software/p/Trae/ |
| qoder.com | Qoder (Alibaba) / coding | https://www.alibabacloud.com/blog/introducing-qoder-agentic-coding-platform-for-real-software_603349 |
| mathsolver.microsoft.com | Microsoft Math Solver / homework | https://news.microsoft.com/en-in/microsoft-math-solver-ai-app/ |
| brainly.com | Brainly / homework | https://fast.io/resources/brainly-ai-review-2026/ |
| mathway.com | Mathway / homework | https://blaze.today/blog/mathway-alternatives/ |
| symbolab.com | Symbolab / homework | https://blaze.today/blog/symbolab-ai-math-solver-alternatives/ |
| magicschool.ai | MagicSchool / homework | https://www.techlearning.com/technology/ai/product-spotlight-magicstudent-by-magicschool-helps-students-build-ai-literacy-practice-responsible-use-and-grow-confidence |
| schoolai.com | SchoolAI / homework | https://www.uen.org/software/schoolAI.shtml |
| chegg.com | Chegg / answer-site | https://www.businesswire.com/news/home/20250407480473/en/ (Solution Scout) |
| coursehero.com | Course Hero / answer-site | https://coursehero.com/ai-homework-help |
| studocu.com | Studocu / answer-site | https://venturebeat.com/business/studocu-launches-free-ai-tutor-in-every-pocket-to-give-students-247-access-to-course-specific-learning |
| croxyproxy.com | CroxyProxy / proxy | https://sourceforge.net/software/product/CroxyProxy/ |
| proxysite.com, kproxy.com, 4everproxy.com | ProxySite, KProxy, 4everproxy / proxy | https://www.experte.com/proxy-server/web-proxy |
| proxyium.com | Proxyium / proxy | https://vpncentral.com/proxyium-free-web-proxy/ |
| browserling.com | Browserling / cloud-browser | https://www.browserling.com/online-browser |
| browser.lol | Browser.lol / cloud-browser | https://alternativeto.net/software/browser-lol/about |
| now.gg | now.gg / cloud-browser | https://androidauthority.com/what-is-now-gg-3449633 |
| cloudemulator.net | Redfinger / cloud-browser | https://gologin.com/blog/redfinger-android-cloud-review/ |

### Why each new item went in its category

- **Homework helpers:**
  - Brainly, Mathway, Symbolab and Microsoft Math Solver are AI solvers that give step-by-step answers, the same kind of tool as Photomath and Gauth. They go in `homework`, which is blocked in every profile.
  - MagicSchool and SchoolAI are AI tutors for students, so they also go in `homework`. A school that uses one of them has to allow it on its student devices.
- **Answer sites:** Chegg, Course Hero and Studocu are mostly libraries of human-written answers and class notes, with AI added on top. They go in the new `answer-site` type:
  - Blocked in education and strict.
  - Left open in standard, because blocking a whole library of human work goes beyond "block AI" for a home device.
- **Proxies (SB-11):** web proxies are blocked in every profile, standard included. A child has no use for one except getting round the filter, and they are the quickest bypass there is.
- **Cloud browsers and phones (SB-11):** these go in the new `cloud-browser` type:
  - Blocked in education and strict.
  - Left open in standard, because now.gg is mainly a games site that children use, and Browserling is a testing tool.
- **Alexa+:** only `alexa.com` and `alexa.amazon.com` are listed.
  - `amazon.com`, `www.amazon.com`, `amazon.ca` and `www.amazon.ca` were added to `protected.yaml`, so shopping and Amazon sign-in can never be blocked.
  - Side effect: Alexa device settings on the web, at alexa.amazon.com, stop working on that device.
- **Firebase Studio:** `firebase.google.com`, the Firebase console, was added to `protected.yaml`. Only `studio.firebase.google.com` is blocked.

## Skipped, and why

| Item | Reason |
| --- | --- |
| heypi.com | I could not confirm that it still serves Pi. `pi.ai` is already listed. |
| qianwen.com, tongyi.com | I could not confirm from a reliable source that these domains host Alibaba's consumer Qwen chat. `chat.qwen.ai` is already listed. |
| base44.app | It hosts apps that users build, and most are not AI tools. The `base44.com` builder is already blocked. |
| glean.com, harvey.ai, sierra.ai (Similarweb top 50) | These are enterprise products. sierra.ai runs support chat on retail sites, so blocking it could break shopping support. |
| hide.me, hidemyass.com proxies | These are VPN vendor sites, and only one page of each is a proxy. VPNs are handled by the app's VPN detection. |
| hidester.com | Top10VPN lists it as offline. |
| x.bluestacks.com | It streams games only. I could not confirm that it runs other apps. |
| puffin.com | Blocking the website by DNS does not stop the Puffin cloud browser. Android already blocks the app. |
| Meta Muse app IDs | Not confirmed. To be added after checking on a device. |
| Brainly regional sites (brainly.in, brainly.co.id, ...), Google `/ai` on other country domains | Not checked. Left for a follow-up. |

## SB-12: page rules for Google AI Mode

- On `www.google.com` I added `/aimode` and `/ai` next to the existing `udm=50` rules.
  - 9to5Google (5 Sept 2025) says google.com/ai opens AI Mode: https://9to5google.com/2025/09/05/google-ai-mode-new-link/
  - Matching is by prefix, so `/ai` also covers `/aimode` and any other Google page whose path starts with `/ai`. I know of no ordinary Google page like that.
- I added the same four rules for `www.google.ca`. I have not confirmed that google.ca/ai serves AI Mode. If it does not, the rule does no harm.
- There are now 38 page rules, against a limit of 300.

## SB-13: page rules that differed between platforms

These rules live partly in this repo, so I published the rules that the Windows and Mac apps have built in, as list `path_rules`. Android and the browser extension, which lack some of them, now get them from the signed list:
- `twitter.com /i/grok`
- `bing.com /copilotsearch` and `/search?*showconv=1*`
- `duckduckgo.com /duckchat` and `/?*ia=chat*`
- `search.brave.com /ask` and `/search?*summary=1*`
- `ecosia.org /ai-chat` and `/ai-search`
- `kagi.com /assistant` and `/fastgpt`
- `/chat` on `m365.cloud.microsoft`, `office.com` and `microsoft365.com`
- `reddit.com /answers`

## For the app team (not in this repo)

1. **SB-13:** the apps' built-in rules are still not identical:
   - Android `Guard.aiPage` lacks kagi, the m365/office chat pages, reddit answers and Brave `summary=1`.
   - The extension's `rules.js isAiUrl` lacks ecosia, kagi, m365, x.com and reddit.
   - The list now covers these gaps. QA also asks for the built-in rules to be made identical and for a shared test set of URLs.
2. **SB-12:** normalise percent-encoding before matching, so that `udm=%35%30` and `%75dm=50` are caught. The Windows URLBlocklist misses them.
3. **SB-11:** port the `*.translate.goog` decoding from `DnsLogic.cs` to `Guard.kt`, `FenceRules.swift` and the extension.
4. **Settings text:** `settings_screen.dart:759` says "writing aids like Grammarly stay allowed". Now only grammar checkers stay allowed, and essay writers and QuillBot are blocked, so the wording should change.
5. **Per-vendor allowing:** MagicSchool and SchoolAI are blocked. Schools that use them need a way to allow them by vendor, as the app already does for Khanmigo.

## Test output

```
$ python3 -m pytest tests -v
tests/test_build.py::test_core_entries_validate PASSED
tests/test_build.py::test_no_protected_host_blocked PASSED
tests/test_build.py::test_no_duplicate_domains PASSED
tests/test_build.py::test_every_entry_has_provenance PASSED
tests/test_build.py::test_core_only_from_known_shared_parents_is_specific PASSED
tests/test_build.py::test_core_violation_fails_build PASSED
tests/test_build.py::test_signature_roundtrip PASSED
tests/test_build.py::test_profiles_exclude_types PASSED            (updated: education excludes grammar)
tests/test_build.py::test_education_blocks_essay_writers_and_chatbots PASSED   (new)
tests/test_build.py::test_new_types_by_profile PASSED              (new)
tests/test_build.py::test_amazon_shopping_never_blocked PASSED     (new)
tests/test_build.py::test_google_ai_shortcut_rule PASSED           (new)
tests/test_build.py::test_path_rules_checked PASSED
13 passed in 0.24s

$ python3 -m noai build --no-fetch --no-sign --out /tmp/qa-dist
# NoAI block list v2026.12.14.2111  (generator 0.2.0)
- Domains: 424 (core 424)   Vendors: 346   Page rules: 38
- By type: answer-site 3, api 24, chat 93, cloud-browser 4, coding 37, companion 30, embedded 2, grammar 1,
  homework 32, humanizer 16, image 44, local 8, meeting 7, music 9, platform 4, proxy 5, search 20, video 48,
  voice 12, writing 25
```

The build passed `check_os_policies` and every page-rule check. The test build was unsigned, because `keys/` is not in this copy. The publish workflow signs the list.

## After QA (14 Dec 2026)
- Removed arvin.chat (shut down 2026-10-20) and mathsolver.microsoft.com (retired 2025-07-07).
- build.py index label: "Education profile (grammar checkers allowed)".
- App-side follow-ups (batch 3): match google.com/ai without www (Android Chrome), decode percent-encoding before matching, port translate.goog decoding, update the "writing aids stay allowed" settings text.

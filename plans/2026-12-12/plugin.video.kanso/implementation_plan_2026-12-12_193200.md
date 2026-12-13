# Implementation Plan: Scraper Source Recovery, Domain Sync Fix & Mirror Hardening

## Goal Description
Recent log and code audits of `plugin.video.kanso` (`v1.3.0`) and `service.scraper.kanso` (`v1.2.0`) identified four actionable defects that reduce the number of returned sources and add avoidable latency:

1. **ID-Based Sources Dropped by `sortSources()` `relevance_gate`:** SeaDex, TsukiHime, and Torrentio look up releases by verified AniList/MAL/AniDB/Kitsu/IMDb IDs and are exempted from title/season guesswork in `source_utils.filter_sources()` (`_ID_BASED_PROVIDERS`). However, `pages/__init__.py:sortSources()` still scores their release titles with `score_title_candidate()` and hard-drops any item scoring `<= 40` whenever any item scores `>= 100`. Live queries against `api.tsukihime.org` and `torrentio.strem.fun` confirmed this drops 50–67% of legitimate Dub/Dual-Audio batches (multi-season packs like `S01+S02+S03+S04`, `S1 & S2`, `01-25v2`, `v2`, `Blu-Ray Rip`, and `Eng Dub` variants).
2. **`show_meta` Alias Fallback Skipped in `sortSources()`:** In `pages/__init__.py:888-898`, an `else:` branch skips appending `show_meta`'s `name`, `ename`, `title_english`, and `title_romaji` whenever `meta_ids` is non-empty.
3. **Broken Remote Domain Sync (`404`) & Stale/Redirected Domains:**
   - `DOMAIN_MIRRORS` in `plugin.video.kanso/resources/lib/ui/domains.py:19` points to `.../main/plugin.video.kanso/resources/data/domains.json` (**HTTP 404**; the file lives at `.../main/resources/data/domains.json`).
   - `hianime.at` 301-redirects to `hianime.fm` on every search/episode/server request, and `bitsearch.to` 301-redirects to `bitsearch.eu` on every 4s-timeout search query.
   - `service.scraper.kanso/lib/kanso/modules/domains.py` still holds retired defaults (`animetosho.org`, `animepahe.si`/`.ru`, `gogoanime3.co`, `hianime.to`/`.sx`/`.mn`/`.nz`/`.bz`/`.pe`, `wcoflix.tv`).
4. **Silent Failure & Missing Mirror Fallback in `gogoanime.py`:** `gogoanime.py` queries only a single domain, never rotates across `domains.get_healthy_mirrors('gogoanime')`, never applies failure cooldowns, and returns `[]` with zero diagnostic log lines when its domain is dead (`503`/SSL error).

This plan fixes all four issues across `plugin.video.kanso` and `service.scraper.kanso` while preserving the strict Candidate Scoring & Title Isolation invariants (exact titles `>= 140`, derivative titles like `Re:Monster` vs `Monster` `<= 40`, and 4-tier relevance ordering).

---

## User Review Required

> [!IMPORTANT]
> **Cloudflare Challenge Domains Excluded:** Domains returning active Cloudflare Turnstile/Managed challenges (`animepahe.pw`, `www.wcostream.tv`, `kwik.cx`) are **not** bypassed or modified to defeat anti-bot checks. `animepahe.py` already fails fast into a 900s cooldown; `gogoanime.py` will get matching cooldown + mirror-rotation + logging behavior.

> [!NOTE]
> **Recommended Manual Setting Adjustment on `10.13.0.16` (not modified by code):** Your device currently has `general.timeout = 15`, which cuts off `nyaa`, `animetosho`, `nekobt`, `bitsearch`, `piratebay`, and `hianime` (which complete at 16–22s) on non-rescrape plays. Raising `general.timeout` back to `20–25s` (or enabling `general.smart_tail_cap` with a `25s` timeout) will let those providers complete without needing a manual Rescrape.

---

## Open Questions

> [!IMPORTANT]
> Please confirm your preference on these three items before implementation:
> 1. **Version Bump & Tag Release:** Should we bump addon versions and prepare tag-based releases (`plugin.video.kanso v1.3.1`, `service.scraper.kanso v1.2.1`) once all verification gates pass, or commit to `main` only for now?
> 2. **Default Toggles for Dead/Blocked Embeds (`animepahe`, `gogo`):** Should we keep `provider.animepahe` and `provider.gogo` enabled by default (`true`) and rely on their 900s failure cooldown, or change their default to `false` for fresh installs?
> 3. **HiAnime Primary Mirror:** Confirm you want `https://hianime.fm/` as the new primary mirror (with `hianime.at`, `.ba`, `.gy`, `.lu`, `.tr`, `hianimetv.bz` retained as fallbacks) and `https://bitsearch.eu` as the canonical Bitsearch domain (remember to allow `hianime.fm` and `bitsearch.eu` in NextDNS if filtered).

---

## Proposed Changes

```mermaid
flowchart TD
    A["Torrent Providers"] --> B["ID-Based: seadex / tsukihime / Tio(...)"]
    A --> C["Text-Search: nyaa / animetosho / nekobt / bitsearch / piratebay"]
    B --> D["sortSources(): score for tier ranking (Tier 0..2), exempt from <=40 drop"]
    C --> E["source_utils: improved isolate_show_title + S1-covering multi-season pack support"]
    E --> F["sortSources(): strict <=40 derivative drop preserved"]
    D --> G["4-Tier Relevance Sort -> Final Sources"]
    F --> G
```

### Component 1: `plugin.video.kanso` — Source Relevance & Title Isolation Recovery

#### [MODIFY] [__init__.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/__init__.py)
1. **Fix `show_meta` alias collection (`lines 888-899`):** Always append `name`, `ename`, `title_english`, and `title_romaji` from `show_meta` even when `meta_ids` is present (remove the `else:` gate).
2. **Identify ID-based provider sources (`lines 968-985`):** Add helper `_is_id_based_provider(source)` that checks normalized `provider` against `{'seadex', 'tsukihime', 'torrentio'}` or `provider.startswith('tio (')` (matching `torrentio.py:174`'s `Tio (<upstream>)` label).
3. **Exempt ID-based providers from the `<= 40` hard drop in `relevance_gate` (`lines 977-981`):**
   - Keep computing `s['relevance'] = source_utils.score_title_candidate(...)` so exact single-season matches remain **Tier 0 (`>= 140`)** ahead of lower-scoring multi-season/unusual-named batches.
   - Update the hard-drop comprehension so ID-based sources are preserved unless they are explicitly unrelated text-search noise:
   ```python
   def _is_id_based_source(item):
       prov = str(item.get('provider') or '').strip().lower()
       return prov in ('seadex', 'tsukihime', 'torrentio') or prov.startswith('tio (')

   has_high_relevance = any(x.get('relevance') is not None and x.get('relevance') >= 100 for x in sortedList)
   if has_high_relevance:
       sortedList = [
           x for x in sortedList
           if x.get('relevance') is None
           or x.get('relevance') > 40
           or _is_id_based_source(x)
       ]
   ```
   - Exact canonical matches (`>= 140`) still sort in Tier 0 and high-confidence (`>= 100`) in Tier 1, so ID-based multi-season packs sort safely underneath exact single-season matches (never displacing Tier 0/1 results, while no longer disappearing when filtered to Dub-only).

#### [MODIFY] [source_utils.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/source_utils.py)
1. **`isolate_show_title()` (`lines 611-653`):**
   - In `4b` (`batch_range_match`), allow an optional `v\d+` directly attached to the end episode number (e.g. `Sword Art Online 01-25v2 (720p Blu-ray eng dub MP4)`).
   - In step `5`, also strip standalone trailing release revision tokens `v[2-9]` immediately before bracketed/parenthesized tags or end of string (e.g. `[Exiled-Destiny] Bodacious Space Pirates v2 [Dual Audio]`).
   - In step `7`, include `blu-?ray\s+rip`, `eng(?:lish)?` (only when trailing after `remove_patterns` stripped `Dub`/`Sub`), so `[LtN] Bodacious Space Pirates Eng Dub [360p]` and `... Blu-Ray Rip` isolate cleanly without affecting genuine title words.
2. **`_score_single_candidate()` (`lines 729-743`):**
   - When querying Season 1 (`not target_sequel_seasons`), allow multi-season collection packs whose extracted season set **includes Season 1** (e.g. `S01-S04`, `S1+S2`, `S1 & S2`, `Season 1-4` → `1 in cand_seasons and len(cand_seasons) >= 2`).
   - Standalone sequel releases (e.g. `Monster S2 - 01 [1080p]`, `cand_seasons == {2}`) do **not** contain `1` and continue to score `0`.
   - When a Season 1 multi-season pack matches the exact show title, score it as a descriptor match (`115`–`125`, Tier 1) so single-season exact releases (`150`, Tier 0) still outrank multi-season packs.
   - Verify `_RE_SEASON_TAG` / `_extract_season_numbers()` handles `S1+S2+S3+S4` and `S1,S2` cleanly so multi-season packs are recognized consistently.

---

### Component 2: `plugin.video.kanso` — Domain Sync Fix & Redirect Elimination

#### [MODIFY] [domains.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/domains.py)
1. Fix `DOMAIN_MIRRORS` (`line 19`):
   ```python
   DOMAIN_MIRRORS = [
       "https://raw.githubusercontent.com/Kanso-Project/plugin.video.kanso/main/resources/data/domains.json",
   ]
   ```
2. Update `DEFAULT_DOMAINS`:
   - `"hianime": "https://hianime.fm/"`
   - `"hianime_mirrors"`: prepend `"https://hianime.fm/"` ahead of `hianime.at`, `hianime.ba`, `hianime.gy`, `hianime.lu`, `hianime.tr`, `hianimetv.bz`.
   - `"bitsearch": "https://bitsearch.eu"`
3. Extend `_normalize_legacy_domains(data)` (`lines 70-76`) so existing cached profile `domains.json` files automatically migrate:
   - `animetosho.org` → `animetosho.net` (existing)
   - `bitsearch.to` → `bitsearch.eu`
   - `hianime.at` primary → `hianime.fm` (and prepend `https://hianime.fm/` to `hianime_mirrors` if absent)

#### [MODIFY] [domains.json](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/data/domains.json)
- Mirror the updated `hianime`, `hianime_mirrors`, and `bitsearch` values and update `_meta.last_updated`.

#### [MODIFY] [bitsearch.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/bitsearch.py)
- Update fallback default URL (`lines 13, 48`) from `'https://bitsearch.to'` to `'https://bitsearch.eu'`.

---

### Component 3: `plugin.video.kanso` — GogoAnime Mirror Rotation, Cooldown & Diagnostics

#### [MODIFY] [gogoanime.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/gogoanime.py)
- Add module-level failure cooldown (`_COOLDOWN_SECS = 900`, matching `animepahe.py`) and `_should_abort_scrape()` helper (checking `control.abort_requested()`, `client.is_connectivity_gate_tripped()`, and `pages.is_scrape_canceled()`).
- Build ordered mirror list via `domains.get_healthy_mirrors('gogoanime')` (prioritizing `https://anitaku.bz/` when `provider.gogoalt` is enabled).
- Fail fast per mirror when the first search request yields no response/HTML, call `domains.mark_mirror_failure(mirror)`, and advance to the next mirror.
- When all mirrors fail and MALSync backup yields no reachable episode pages, set cooldown and log an explicit `info`/`warning` summary (`GogoAnime: All mirrors failed (...); cooling down 900s`) instead of returning `[]` silently.

---

### Component 4: `service.scraper.kanso` — Sync Companion Scraper Domains

#### [MODIFY] [domains.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/modules/domains.py)
Align `DEFAULT_DOMAINS` (`lines 11-37`) with `plugin.video.kanso/resources/data/domains.json`:
- `'animetosho'`: `'https://animetosho.net/'`
- `'animetosho_alt'`: `'https://animetosho-net.translate.goog/?_x_tr_sl=es&_x_tr_tl=en&_x_tr_hl=en'`
- `'bitsearch'`: `'https://bitsearch.eu'`
- `'anikoto'`: `'https://anikoto.com/'`
- `'animepahe'`: `'https://animepahe.pw/'`
- `'animepahe_alt'`: `'https://animepahe-pw.translate.goog/?_x_tr_sl=auto&_x_tr_tl=en&_x_tr_hl=en&_x_tr_pto=wapp'`
- `'gogo'`: `'https://gogoanime.me/'`
- `'gogo_alt'`: `'https://anitaku.bz/'`
- `'hianime'`: `'https://hianime.fm/'`
- `'hianime_mirrors'`: `['https://hianime.fm/', 'https://hianime.at/', 'https://hianime.ba/', 'https://hianime.gy/', 'https://hianime.lu/', 'https://hianime.tr/', 'https://hianimetv.bz/']`
- `'watchnixtoons2'`: `'https://www.wcostream.tv/'`

---

### Component 5: Regression Tests & Documentation Archival

#### [MODIFY] [test_domains.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_domains.py)
- Add assertions validating `DOMAIN_MIRRORS` uses `/main/resources/data/domains.json` (no duplicated `plugin.video.kanso/` prefix).
- Test `_normalize_legacy_domains()` migration for `animetosho.org`, `bitsearch.to`, and `hianime.at`.
- Verify `domains.json` parity with `DEFAULT_DOMAINS`.

#### [NEW] [test_scraper_source_recovery.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_scraper_source_recovery.py)
- Test `sortSources()` preserves ID-based sources (`seadex`, `tsukihime`, `Tio (NyaaSi)`) even when their release title scores `<= 40`, while keeping Tier 0 exact matches ranked above them and still hard-dropping text-search derivatives (`nyaa` / `animetosho` `Re:Monster`).
- Test `sortSources()` collects `show_meta` aliases even when `meta_ids` is populated.
- Test `isolate_show_title()` / `score_title_candidate()` with real SAO and Bodacious Space Pirates release titles (`(S01+S02+S03+S04+...)`, `S1 & S2`, `01-25v2`, `v2`, `Blu-Ray Rip`, `Eng Dub`) alongside strict negative controls (`Monster S2 - 01`, `Re:Monster`, `Monster Musume`, `Blood Lad - OVA`).
- Test `gogoanime.Sources` mirror failover, `mark_mirror_failure`, explicit warning log, and cooldown skipping.

#### [MODIFY] [test_scraper_addon.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/tests/test_scraper_addon.py)
- Add test asserting `service.scraper.kanso`'s `DEFAULT_DOMAINS` uses the updated non-retired domains (`animetosho.net`, `bitsearch.eu`, `hianime.fm`, `animepahe.pw`, `wcostream.tv`).

#### Archival
- Archive the approved plan and post-implementation walkthrough in `/mnt/sharedroot/projects/Kanso-Project/development.kanso/plans/` and update `development.kanso/plans/INDEX.md` (with `--no-gpg-sign` commit & push).

---

## Verification Plan

### Automated Tests
1. **`plugin.video.kanso` unified verification gate (lint, compileall, strict warnings-as-errors, coverage >= 60%, all unit/integration/lint suites):**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso && python3 scripts/verify_all.py --fail-below 60
   ```
2. **`service.scraper.kanso` standalone test suite & static checks:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso && python3 -m unittest discover -s tests -v && python3 -m compileall -q lib tests
   ```

### Manual Verification
1. Verify NextDNS allowlist includes `hianime.fm`, `bitsearch.eu`, `seadex.moe`, `api.tsukihime.org`, `nekobt.to`, `torrentio.strem.fun`, `megaplay.buzz`, and `*.animanga.fun`.
2. After updating via the Kodi repository (if tagged/released), scrape *Sword Art Online* Ep 1 and *Bodacious Space Pirates* Ep 1 with Dub-only filter enabled and confirm:
   - `sortSources` retains multi-season/batch Dub torrents from SeaDex/TsukiHime/Torrentio instead of dropping them at `relevance_gate`.
   - `HiAnime` connects directly to `https://hianime.fm/` without 301 hops.
   - `GogoAnime` logs mirror failure & enters cooldown cleanly if unreachable.
3. Optionally raise `general.timeout` from `15` to `20–25s` on `10.13.0.16` and confirm `nyaa`, `animetosho`, `nekobt`, and `hianime` complete on initial play.

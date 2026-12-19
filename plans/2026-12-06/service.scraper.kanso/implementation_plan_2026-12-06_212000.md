# Implementation Plan: Umbrella/CocoScrapers Non-Anime Filtering, Season/Show Packs & Zero-`bs4` Torrent Providers

## Goal

Bring `service.scraper.kanso`'s third-party CocoScrapers/Umbrella integration to parity with `script.module.cocoscrapers` for mainstream Movies & TV Shows—fixing missing season/show packs (*Breaking Bad*), eliminating 145-source noise (*Spider-Man: Brand New Day*), and fixing provider load crashes (`No module named 'bs4'`)—**without hindering or regressing anime results** in either `plugin.video.kanso` or Umbrella.

*(Note: During implementation, the new filter module was named `lib/kanso/modules/filters.py` per user request.)*

---

## Live Log Diagnosis (`<device-ip>`, Kodi 22 Piers)

Inspecting `/tail` from `<device-ip>:8081` during Umbrella tests (`service.scraper.kanso v1.0.0.piers.2`, `service.kanso v1.0.0.piers.4`, `plugin.video.kanso v1.2.0.piers.3`) uncovered **5 root causes**:

| # | Symptom in Umbrella | Exact Root Cause in `service.scraper.kanso` |
|---|---|---|
| **1** | 3 of 5 enabled torrent providers never ran | Live log (`20:36:21`): `Error loading provider torrents.{nyaa,animetosho,bitsearch}: No module named 'bs4'`. `plugin.video.umbrella` does not declare `<import addon="script.module.beautifulsoup4"/>`, so only `torrentio` and `piratebay` loaded. |
| **2** | *Breaking Bad* returned episodes but **0 season packs** | (a) `torrentio.py:57` hardcoded `pack_capable = False`.<br>(b) `piratebay.py:23` only queried `"{title} complete"` (missing `S01` / `Season 1`) and `CocoTorrentAdapter.sources_packs()` used a naive `_BATCH_RE` regex that rejected `Breaking Bad S01 1080p BluRay` and omitted `episode_start`/`episode_end`.<br>(c) `bitsearch` & `nyaa` failed to load (`bs4`). |
| **3** | *Spider-Man: Brand New Day (2026)* returned **145 torrents** vs CocoScrapers' **19** | (a) `torrentio.py:52` bypassed all filtering (`dedupe_and_filter(raw, target_titles=[], min_score=0)`).<br>(b) `id_bridge.py:152` called `expand_sequel_season_aliases()` unconditionally on non-anime movies, splitting `"Spider-Man: Brand New Day"` on `:` into bare **`"Spider-Man"`**.<br>(c) `piratebay.py:21` omitted `year` from movie queries and did not drop TV episodes (`S01E01`/`Season 1`). |
| **4** | CAM/TS/unknown releases appeared as `720p` in Umbrella | `source_utils.get_quality()` defaulted unrecognized quality strings (including `CAM`, `HDCAM`, `HDTS`, `TELESYNC`, `SCR`, `DVDRip`) to `'720p'` instead of `'CAM'`/`'SCR'`/`'SD'`. |
| **5** | Anime-only trackers would run wastefully on mainstream movies/TV once `bs4` is fixed | Without `is_anime` gating via `mappings.db`, `nyaa`, `animetosho`, and `nekobt` would query mainstream western titles in Umbrella. |

---

## Proposed Changes (Implemented)

1. **`lib/kanso/modules/filters.py`** *(NEW)*: Pure-stdlib Movie/TV release filtering, `clean_name()`, `check_title()`, `filter_season_pack()`, `filter_show_pack()`, `info_from_name()`, `remove_undesirables()`, `remove_foreign_single_audio()` (including Torrentio flag emojis & non-Latin script checks), and `get_release_quality()`.
2. **`lib/kanso/modules/id_bridge.py`**: Added `has_mappings_db()` and `is_anime` detection; restricted `expand_sequel_season_aliases()` strictly to `is_anime and is_tv`.
3. **`lib/kanso/modules/source_utils.py`**: Fixed `get_quality()` (`CAM`/`SCR`/`4K`/`1080p`/`720p`/`SD` default) and extended `to_coco_torrent_item()` with `name_info`, `quality`, `info_tags`, and `true_size`.
4. **`lib/kanso/sources_kanso/torrents/torrent_base.py`**: Dual-mode `CocoTorrentAdapter` with `anime_only` gating, strict non-anime filtering, and anime-safe pass-through.
5. **`torrentio.py`, `piratebay.py`, `bitsearch.py`, `nyaa.py`, `animetosho.py`, `nekobt.py`**: 100% pure-stdlib (zero `bs4`), `Torrentio` `pack_capable = True` with 30s shared per-URL response cache, parallel season/show pack queries on PirateBay & Bitsearch, and `anime_only = True` on Nyaa/AnimeTosho/nekoBT.
6. **`resources/settings.xml`, `strings.po`, `control.py`, `lib/kanso/__init__.py`**: Added 4 default-`true` toggles (`filter.non_anime.strict`, `filter.undesirables`, `filter.foreign.single.audio`, `filter.skip_anime_providers_for_non_anime`) and `_ensure_kodi_dep_paths()`.
7. **`plugin.video.kanso` tests**: Updated scraper schema count assertions (`31 -> 35`, `538 -> 542`, `PROVIDERS_SETTING_IDS 33 -> 37`) and added zero-`bs4` torrent-provider AST guardrail in `test_ast_integrity.py`.

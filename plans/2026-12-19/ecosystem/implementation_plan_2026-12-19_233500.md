# SeaDex/TsukiHime Consolidation, `context.kanso` Icon Dedup & Studio Packs `v1.1.0` Plan

## Goal

Complete three coordinated ecosystem cleanup & optimization initiatives from `development.kanso/docs/IDEAS_AND_ROADMAP.md` across `service.scraper.kanso`, `plugin.video.kanso`, `context.kanso`, `resource.images.studios.kanso.coloured`, `resource.images.studios.kanso.white`, and `development.kanso`:

1. **SeaDex & TsukiHime Consolidation:** Port all December 12–13 enhancements from `plugin.video.kanso` into `service.scraper.kanso`, retire duplicate `plugin.video.kanso/resources/lib/pages/{seadex.py,tsukihime.py}` (`-629` lines), and route both providers through `pages/scraper_bridge.py` delegating to `service.scraper.kanso`.
2. **`context.kanso` Icon Theme PNG Deduplication (`261,566 B` / `255.4 KB` savings):** Delete `33` byte-identical duplicate PNGs across the 8 icon themes while preserving every distinct theme icon (e.g., `colouredv2/paused.png`), backed by fallback-only `_ICON_ALIASES` in `plugin.video.kanso/resources/lib/ui/utils.py`.
3. **Studio Resource Packs Normalization (`v1.1.0`):** Eliminate all `28` mixed-case filename collision groups (`36` duplicate files) in `resource.images.studios.kanso.{coloured,white}` (`185` PNGs, `6.46 MB`) and replace both packs in lockstep with `context.kanso`'s **`494` canonical, zero-collision, `oxipng`-optimized studio PNGs** (`1.90 MB` coloured / `1.45 MB` white — `-70%` smaller, exact `$INFO[ListItem.Studio]` casing required by Kodi's `CResource::GetFullPath()` on Linux/Android).

---

## Executed Components

### 1. `service.scraper.kanso` (`v1.3.0`)
- Upgraded `lib/kanso/sources_kanso/torrents/seadex.py`: added `_EXTRA_VIDEO_RE` (`NCOP`/`NCED`/extras skip in `_release_name`), pure-stdlib `has_episode()`, `match_episode_file_size()`, `fetch_torrents()` returning `None` with warning logs on HTTP/non-JSON failure (`default=False` sentinel) vs `[]` on clean empty response, `format_torrents_for_episode()`, `anilist_by_mal()`, `magnet`, `package`/`is_pack`, `episode_byte_size`, and `pack_episode_count`.
- Upgraded `lib/kanso/sources_kanso/torrents/tsukihime.py`: added `lookup_anime()`, parallel multi-episode + batch `fetch_raw_torrents()`, `results_to_entries()`, `build_magnet()`, `format_size()`, and `package`/`is_pack` flags.
- Updated `AGENTS.md`, `README.md`, and `tests/test_scraper_addon.py` (`22/22` tests).

### 2. `context.kanso` (`v1.1.0`)
- Removed `33` SHA-256 verified duplicate PNGs across `resources/images/icons/*` (`261,566 B` / `255.4 KB` saved), preserving distinct per-theme icons (`colouredv2/paused.png`, 7 themes' distinct `upcoming.png` and `airing_dubbed_anime.png`).
- Removed uppercase duplicate alias generation from `scripts/harvest_anime_studios.py`.
- Updated `tests/test_addon_integrity.py` with semver/channel regex and `test_icon_themes_have_zero_byte_identical_png_duplicates`.

### 3. `resource.images.studios.kanso.{coloured,white}` (`v1.1.0`)
- Synced exact `494` canonical, zero-collision, `oxipng`-optimized PNGs from `context.kanso/resources/images/studios/{coloured,white}/` (`1.90 MB` / `1.45 MB`).
- Updated `tests/test_addon_integrity.py` in both packs to verify semver, `>= 494` valid PNGs (magic header check), `0` case-insensitive collisions, and `100%` coloured/white filename parity.
- Updated `AGENTS.md`, `README.md`, and `docs/README.md` in both repos.

### 4. `plugin.video.kanso` (`v1.4.0`)
- Added `SeaDexBridgeSources` (`seadex_provider`) and `TsukiHimeBridgeSources` (`tsukihime_provider`) to `resources/lib/pages/scraper_bridge.py` and wired them into `resources/lib/pages/__init__.py` `_TORRENT_MODULES`.
- Deleted legacy `resources/lib/pages/seadex.py` and `resources/lib/pages/tsukihime.py`.
- Added fallback-only `_ICON_ALIASES` resolution to `resources/lib/ui/utils.py` (`_get_artwork_path`).
- Updated unit/lint tests (`test_otaku_testing_ports.py`, `test_database_audit_fixes_and_fallbacks.py`, `test_scraper_source_recovery.py`, `test_torrent_meta.py`, `test_scraper_addon_split.py`, `test_menu_order.py`, `test_docs_and_customizations.py`) and docs (`AGENTS.md`, `README.md`, `docs/INTEGRATIONS.md`).

### 5. `development.kanso`
- Pruned completed items #4, #5, and #6 from `docs/IDEAS_AND_ROADMAP.md` and archived this plan and walkthrough in `plans/INDEX.md`.

# Implementation Plan: Port Otaku-Testing Tier 1 & Tier 2 Improvements (#158–#161)

## Goal Description
Port all 10 selected improvements from `Goldenfreddy0703/Otaku-Testing` (`#158`–`#161`) into the Kanso ecosystem (`service.scraper.kanso`, `service.kanso`, and `plugin.video.kanso`), adapted cleanly to Kanso's modular 4-way `SettingsRouter` architecture, offline/cancellation guards, Python 3.12–3.14 clean runtimes, and `>= 95%` function coverage verification gate.

```mermaid
flowchart LR
    subgraph Scraper["service.scraper.kanso (v1.2.0)"]
        SD1["torrents/seadex.py"]
        TH1["torrents/tsukihime.py"]
        NK1["torrents/nekobt.py (TVDB guard)"]
        SX["settings.xml: provider.seadex, provider.tsukihime"]
    end

    subgraph Svc["service.kanso"]
        MIG["migration.py: SCRAPER_SETTING_SPECS"]
        PROXY["settings_proxy.py: 4-way SettingsRouter"]
    end

    subgraph Plugin["plugin.video.kanso (v1.3.0)"]
        P_SD["pages/seadex.py & tsukihime.py"]
        P_SORT["windows/sort_select.py (provider sort)"]
        P_DEB["debrid/* & resolver.py (no BAD LINK modal)"]
        P_WLF["WatchlistFlavor: retry hardening + Kitsu fixes"]
        P_BROWSE["MalBrowser, nekobt, utils, source_utils, anidb, get_meta"]
    end

    SX --> MIG --> PROXY --> P_SD
    SD1 -. "CocoScrapers / CLI / API parity" .-> P_SD
    TH1 -. "CocoScrapers / CLI / API parity" .-> P_SD
```

---

## User Review Required

> [!IMPORTANT]
> **Multi-Repo Release Order & Lockstep Channel Versioning**
> Because `provider.seadex` and `provider.tsukihime` belong to `service.scraper.kanso` and are routed through `service.kanso`'s 4-way `SettingsRouter`, changes span **3 repositories** in strict dependency order:
> 1. `service.scraper.kanso` (`v1.2.0.omega.1` & `v1.2.0.piers.1`)
> 2. `service.kanso` (`v1.1.0.omega.1` & `v1.1.0.piers.1`, matching `changelog.txt` headers)
> 3. `plugin.video.kanso` (`v1.3.0.omega.1` & `v1.3.0.piers.1`, pinning updated `service.kanso` & `service.scraper.kanso` imports)
>
> All three repos will keep **`omega` and `piers` strictly lockstep** on identical version numbers (`1.x.0.omega.1` == `1.x.0.piers.1`).

> [!NOTE]
> **Watchlist Retry Queue Adaptation (Item #5)**
> `plugin.video.kanso` already has a SQLite-backed `scrobble_retry_queue` (`WatchlistFlavor.process_scrobble_retry_queue()`). Rather than adding a duplicate JSON queue from upstream `#159`, we will enhance our existing SQLite retry queue with upstream's three improvements: (1) stale-progress guard before replaying an episode update, (2) auto-completion / watching-status sync on successful replay, and (3) first-failure-only user toast per `(flavor, mal_id)`.

> [!NOTE]
> **Default Provider Enablement (Items #1 & #2)**
> Both `provider.seadex` and `provider.tsukihime` will default to **`true`** in `service.scraper.kanso/resources/settings.xml`, and `'SeaDex'` will sit at the top of the default `'provider'` priority list in `sort_select.py` (`SeaDex > Nyaa > AnimeTosho > NekoBT > TsukiHime > Torrentio > Bitsearch > PirateBay > embeds`), with `'provider'` available as a selectable sort criterion in Sort Select without disrupting existing user `sort_options.json` files.

---

## Proposed Changes

### Component 1: `service.scraper.kanso` (Standalone Torrent Providers & Settings)

#### [NEW] [seadex.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/sources_kanso/torrents/seadex.py)
- Standalone SeaDex (`https://seadex.moe/api/collections/entries/records?filter=alID=<id>&expand=trs`) torrent provider subclassing `TorrentScraperBase` + `CocoTorrentAdapter` (`source` class with `pack_capable = True`).
- Resolves AniList ID via `id_bridge` / `anilist` GraphQL fallback, validates 40-hex / 32-base32 infohashes (skipping `<redacted>` private tracker rows), filters batch files by episode regex, tags `SEADEX` + `BEST` (`isBest`) + `[Dual Audio]` / `[Batch]`, and respects `http.py` timeouts and `safe_json`.

#### [NEW] [tsukihime.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/sources_kanso/torrents/tsukihime.py)
- Standalone TsukiHime (`https://api.tsukihime.org`) ID-based torrent provider subclassing `TorrentScraperBase` + `CocoTorrentAdapter` (`source` class with `pack_capable = True`).
- Resolves TsukiHime anime ID directly via `/v1/animes/{mal,anilist,anidb}/{id}`, fetches episode pages (`/v1/animes/{id}/episodes/{ep}`) + batch packs (`/v1/torrents?sort_by=totalsize&order=desc`) in parallel, normalizes hex/base32 `btih`, and deduplicates by infohash.

#### [MODIFY] [nekobt.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/sources_kanso/torrents/nekobt.py)
- Guard `tvdb_id` parsing with `str(tvdb_id or '').isdigit()` so non-numeric `'movie'`/`'OVA'` values never raise `ValueError`.

#### [MODIFY] [__init__.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/sources_kanso/__init__.py) & [torrents/__init__.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/sources_kanso/torrents/__init__.py)
- Register `'seadex'` and `'tsukihime'` in `total_providers['torrents']` and `__all__`.

#### [MODIFY] [settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/resources/settings.xml) & [strings.po](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/resources/language/resource.language.en_gb/strings.po)
- Add `<setting id="provider.seadex" type="boolean">` (`<default>true</default>`) and `<setting id="provider.tsukihime" type="boolean">` (`<default>true</default>`) under the Torrents category, plus English label/help strings.
- Update `torrents.enable_all` / `torrents.disable_all` action handlers in `scraper_default.py` if provider lists are enumerated there.

---

### Component 2: `service.kanso` (4-Way Settings Router Registration)

#### [MODIFY] [migration.py](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso/resources/lib/kanso_service/migration.py)
- Add `'provider.seadex': ('bool', True)` and `'provider.tsukihime': ('bool', True)` to `SCRAPER_SETTING_SPECS`.
- Because `settings_proxy.py` computes `SCRAPER_SETTING_IDS = frozenset(migration.SCRAPER_SETTING_SPECS) | SCRAPER_NATIVE_SETTING_IDS`, both keys automatically route through the 4-way `SettingsRouter` with cross-addon epoch/mtime cache invalidation.
- Update `changelog.txt` and `tests/test_service_kanso.py` to assert routing for both new keys.

---

### Component 3: `plugin.video.kanso` — Tier 1 (SeaDex, TsukiHime & Provider Sort)

#### [NEW] [seadex.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/seadex.py)
- Port SeaDex provider with Kanso hardening:
  - Uses `database.get_mappings()` + cached AniList GraphQL lookup (`database.add_mapping_id()`), `database.get(self._fetch_torrents, 24, anilist_id)`, `client.get(..., timeout=15)` + `r.json(default={})`.
  - Checks `pages.is_scrape_canceled()` / `client.is_connectivity_gate_tripped()` before network/Debrid calls.
  - Filters batch file lists by `{episode, season_episode, absolute_episode}`, runs single batched `Debrid().torrentCacheCheck()`, sorts `isBest` first, tags `SEADEX` and `BEST` in `source['info']`, and deduplicates by `(hash, debrid_provider)`.

#### [NEW] [tsukihime.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/tsukihime.py)
- Port TsukiHime provider with Kanso hardening:
  - Resolves anime ID via `/v1/animes/{mal,anilist,anidb}/{id}` (24h cache, `None` not cached), parallelizes episode + `season_episode` + `absolute_episode` + batch fetches, normalizes hex/base32 `btih`, applies `source_utils.filter_sources('tsukihime', ...)` (including `expand_sequel_season_aliases()`), and runs a single batched `Debrid().torrentCacheCheck()`.
  - Checks `pages.is_scrape_canceled()` / `client.is_connectivity_gate_tripped()` and deduplicates keeping largest `byte_size` per `(hash, debrid_provider)`.

#### [MODIFY] [pages/__init__.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/__init__.py)
- Import `seadex` and `tsukihime`, register both in `_TORRENT_MODULES` (`'seadex': (seadex, 'seadex')`, `'tsukihime': (tsukihime, 'tsukihime')`), and pass `hints` from `utils.get_source_context()` through to torrent providers (`nekobt`, `seadex`, `tsukihime`, `nyaa`, `animetosho`).

#### [MODIFY] [sort_select.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/sort_select.py)
- Add `'provider'` to `SORT_METHODS` (`index 9`) and `SORT_OPTIONS['provider'] = ['SeaDex', 'Nyaa', 'AnimeTosho', 'NekoBT', 'TsukiHime', 'Torrentio', 'Bitsearch', 'PirateBay', 'Anikoto', 'AnimePahe', 'HiAnime', 'Watchnixtoons2', 'Gogo', 'Easynews', 'none']`.
- Add default `'provider.1'`..`'provider.N'` entries to `default_sort_options`, `default_sub_options`, and `default_dub_options`, and wire `'provider'` key scoring inside `sort_sources_list()` (case-insensitive provider match; unmatched providers rank last).
- Keep backward compatibility for existing user `sort_options.json` files missing `provider.*` keys (fill from defaults on load).

---

### Component 4: `plugin.video.kanso` — Tier 2 (7 Bug Fixes & Resilience Improvements)

#### Item 4: Remove Blocking `"BAD LINK"` Modal Dialogs & Harden Debrid Resolvers
- **[MODIFY] [all_debrid.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/debrid/all_debrid.py)**:
  - Replace both `control.ok_dialog(control.ADDON_NAME, "BAD LINK")` calls with `control.log(..., 'warning')` returning `(None, None, None)`.
  - Guard `if not selected_file.get('link'): self.delete_magnet(magnet_id); return None` when File Select is cancelled.
  - Close `control.progressDialog.close()` when `runinforground` exits early on missing `selected_file`.
- **[MODIFY] [debrid_link.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/debrid/debrid_link.py)**:
  - Proactive refresh in `__init__` when `self.refresh and time.time() > control.getInt('debridlink.expiry') - 600`.
  - Defensive `safe_json` / `(ValueError, KeyError)` handling in `refreshToken()`.
  - Replace `control.ok_dialog(..., "BAD LINK")` with warning log, return `selected_file.get('link')`, and close `progressDialog` on early abort.
- **[MODIFY] [real_debrid.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/debrid/real_debrid.py)**:
  - Proactive refresh in `__init__` when `self.refresh and time.time() > control.getInt('realdebrid.expiry') - 600`.
  - Replace all 4 `control.ok_dialog(..., "BAD LINK")` calls with warning logs and ensure `progressDialog.close()` on early abort.
- **[MODIFY] [resolver.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/resolver.py)**:
  - Track `self._bad_link_notified = False` per resolve run; when `get_torrent_status()` returns `(None, None, None)`, emit at most one non-blocking `control.notify()` toast (`"{provider} couldn't add that torrent, skipping it"`) instead of blocking autoplay with a modal dialog.

#### Item 5: Watchlist Failed-Update Retry Queue Hardening
- **[MODIFY] [WatchlistFlavor/__init__.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/WatchlistFlavor/__init__.py)**:
  - In `process_scrobble_retry_queue()`:
    - Before replaying an `update_episode` row, inspect `flavor.get_watchlist_anime_entry(mid)`; if `int(entry.get('eps_watched') or 0) >= ep`, drop the stale retry cleanly without regressing remote progress.
    - When a replayed `update_episode` succeeds, also perform the auto-complete (`finished_airing and ep >= total`) / set-watching transition.
  - In `watchlist_update_all_episodes()`:
    - Check whether `(flavor.flavor_name, 'update_episode', mal_id)` was already queued before enqueueing; emit a single non-blocking failure toast only on the first failure per show so broken/unmapped shows don't toast every episode.

#### Item 6: Kitsu `KeyError: 'data'` Fix + Live Kitsu ID Lookup
- **[MODIFY] [Kitsu.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/WatchlistFlavor/Kitsu.py)**:
  - Update `get_library_entries(kitsu_id)` to return `(r.json(default={}) if r else {}).get('data')` (`None` on HTTP/JSON failure vs `[]` when no entry exists), logging a warning on `None`.
  - Guard `update_list_status()`, `update_num_episodes()`, `update_score()`, and `delete_anime()` with `if entries is None: return False`.
  - Add `_get_kitsu_id(mal_id)` checking `database.get_show(mal_id)` → `mappings.db` → live Kitsu mapping endpoint (`https://kitsu.io/api/edge/mappings?filter[externalSite]=myanimelist/anime&filter[externalId]=<mal_id>&include=item`) and persisting discovered `kitsu_id` via `database.add_mapping_id()`.

#### Item 7: MAL Browser Tenrai `sfw` Filter Fix
- **[MODIFY] [MalBrowser.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/MalBrowser.py)**:
  - Replace `'sfw': self.adult` (which hides all `R+` shows on Tenrai) with `self.content_filter = {} if control.getBool('search.adult') else {'rating_exclude': 'rx', 'genres_exclude': '12,49'}` unpacked (`**self.content_filter`) into browse/season/search requests.
  - Ensure `process_mal_view()` and `relax_on_empty` safely guard `mal_res is None` (`res = res or {}`) with a warning log.

#### Item 8: nekoBT Non-Digit TVDB Guard + Split-Cour / `alt_season` Hints
- **[MODIFY] [ui/utils.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/utils.py)**:
  - Add `roman=True` parameter to `_parse_season(titles_list, roman=True)` so callers can disable Roman numeral matching (`"Lupin III"` no longer parsed as Season 3).
  - In `get_source_context()`, when `source in ('mapping', 'anizip')`, parse `title_season, title_source = _parse_season(titles, roman=False)`; if `title_source == 'title' and title_season > season`, include `'alt_season': title_season` in returned `hints`, plus `'tvdb_id'` and `'season_episode'`.
- **[MODIFY] [ui/source_utils.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/source_utils.py)**:
  - Add `filter_kwargs(hints)` helper and honor `alt_season` in `filter_sources()` when matching season-numbered releases for split-cour/TVDB-divergent shows.
- **[MODIFY] [pages/nekobt.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/nekobt.py)**:
  - Guard `thetvdb_id` / `tvdb_hint` with `str(tvdb_id or '').isdigit()`.
  - Add `_find_episode_ids()` trying `season_episode` exact match before falling back to `(season, episode)` / absolute numbering.

#### Item 9: AniDB 24h Ban Cooldown + Atomic 4s Slot Claiming
- **[MODIFY] [indexers/anidb.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/anidb.py)**:
  - Add `BAN_CACHE_KEY = 'anidb_banned'`, `BAN_COOLDOWN_HOURS = 24`, `STALE_SLOT_SECONDS = 60`.
  - Add `get_anime(anidb_id, max_wait=None)` that checks `anidb_banned` cache, atomically claims the next 4-second slot (`slot = max(now, last_request + 4)`) in settings *before* sleeping via `control.monitor.waitForAbort(slot - now)`, skips without blocking if `max_wait is not None and slot - now > max_wait`, and caches `anidb_banned` for 24h when AniDB returns a `<error>` ban response (`code="500"` / `"banned"`).

#### Item 10: Artwork Title-Search Fallback (`get_meta.py`)
- **[MODIFY] [ui/get_meta.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/get_meta.py)**:
  - Add `_artwork_search_titles(mal_id, meta_ids)` returning deduplicated candidate titles in priority order: `mal_title`, `kodi_meta['ename']` / `kodi_meta['name']`, and qualifier-stripped variants (removing trailing `(TV)`, `(OVA)`, `(Movie)`, etc.).
  - Add `_search_title_ids(provider, titles, mtype, label)` trying candidate titles sequentially on TMDB/TVDB until an artwork ID is discovered.

---

## Verification Plan

### Automated Tests
1. **`service.scraper.kanso`:**
   - Add unit tests in `tests/test_scraper_addon.py` for `seadex` (PocketBase parsing, hex/base32 hash validation, `<redacted>` skip, batch file filtering, `BEST` tag), `tsukihime` (MAL/AniList/AniDB lookup, episode + batch fetch, base32 hash normalization), and `nekobt` non-digit TVDB ID guard.
   - Run: `pytest -q` + `ruff check` + `python3 -m compileall -q lib`
2. **`service.kanso`:**
   - Add `provider.seadex` and `provider.tsukihime` 4-way routing assertions in `tests/test_service_kanso.py`.
   - Run: `pytest -q` + `ruff check` + `python3 -m compileall -q resources`
3. **`plugin.video.kanso`:**
   - Add comprehensive unit test suite `tests/unit/test_otaku_testing_ports.py` covering all 10 items (SeaDex & TsukiHime scrape/cancel/cache/dedupe, `sort_select` provider sorting & backward-compatible JSON load, Debrid non-blocking `BAD LINK` / cancelled File Select / proactive refresh, Watchlist retry stale-progress skip + auto-complete + single-toast, Kitsu `None` guard + live `_get_kitsu_id()`, MalBrowser `content_filter` & null-safe `process_mal_view`, nekoBT TVDB guard + `roman=False` + `alt_season` + `season_episode`, AniDB ban cooldown + slot claiming + `max_wait`, `get_meta` `_artwork_search_titles()`).
   - Run full unified multi-silo gate:
     ```bash
     python3 scripts/verify_all.py --fail-below 95
     python3 scripts/e2e_v630_suite.py
     ```
   - Verify AST settings schema (`test_settings_schema_and_code_references.py`), docs/changelog parity (`test_docs_and_customizations.py`), and zero `ok_dialog(..., "BAD LINK")` occurrences across `resources/lib/debrid/`.

### Release & Manual Verification
- Release in strict dependency order with lockstep `omega` & `piers` versions once GitHub Actions is operational:
  1. `service.scraper.kanso` `v1.2.0.{omega,piers}.1`
  2. `service.kanso` `v1.1.0.{omega,piers}.1`
  3. `plugin.video.kanso` `v1.3.0.{omega,piers}.1`
- Verify live `https://kanso-project.github.io/{omega,piers}/zips/` `addons.xml.gz` + SHA-256 checksums for all 6 packages.
- Manual checks after Kodi repository update on `10.13.0.16`:
  - Open **Scraper Providers Settings** and confirm **SeaDex** and **TsukiHime** toggles appear and are enabled.
  - Scrape an episode and verify SeaDex (`SEADEX`/`BEST` badges) and TsukiHime results appear in Source Select, and test **Sort Select → Provider** ranking.
  - Browse MAL Trending/Popular with Adult disabled and verify `R+` anime still appear.

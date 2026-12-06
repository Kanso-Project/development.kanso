# Implementation Plan: `service.scraper.kanso` — Standalone Torrent & Embed Scraper Add-on (CocoScrapers-Compatible + External Program API)

## Goal Description

Split Kanso's **6 Torrent providers** (`nyaa`, `animetosho`, `nekobt`, `torrentio`, `bitsearch`, `piratebay`) and **5 Embed providers** (`hianime`, `anikoto`, `animepahe`, `gogoanime`, `watchnixtoons2`) out of `plugin.video.kanso` into a standalone, zero-plugin-dependency repository **`Kanso-Project/service.scraper.kanso`** that serves three consumers cleanly:

1. **CocoScrapers-compatible Kodi add-ons (`plugin.video.umbrella`, Fen Light, POV, etc.):** Discoverable directly in Umbrella's *Settings → Provider Accounts → External Providers* selector as an `xbmc.python.module` exposing the exact CocoScrapers contract (`sources()`, `pack_sources()`, `source.sources(data, hostDict)`, `source.sources_packs(...)`, `modules.cfscrape`).
2. **`plugin.video.kanso` (thin adapter consumer):** Delegates all Torrent & Embed provider discovery/scraping to `service.scraper.kanso` (following the exact proven blueprint of `service.kanso.megacloud`), while keeping Kanso-specific orchestration (`Debrid().torrentCacheCheck()`, Smart Tail Cap, SmartPlay, local/cloud/EasyNews providers, WindowXML UI) inside `plugin.video.kanso`.
3. **External programs & CLI tools:** Callable from bare Python (`import kanso` / `python3 -m kanso ...`) and optionally via an opt-in local HTTP JSON API (`autostart=false` by default, mirroring `service.kanso.megacloud`) for both Torrents and Embeds.

---

## Research Findings: Exact Umbrella & CocoScrapers Contract

Direct read-only inspection of `/mnt/sharedroot/projects/Github/script.module.cocoscrapers/` (`v1.0.45`) and `/mnt/sharedroot/projects/Github/umbrellaplug.github.io/omega/zips/plugin.video.umbrella/plugin.video.umbrella-6.8.04.zip` revealed the exact runtime contract we must satisfy:

1. **Discovery (`umbrella/resources/lib/modules/control.py:799`):**
   Umbrella queries Kodi JSON-RPC `Addons.GetAddons(type="xbmc.python.module", properties=["thumbnail", "name"])`. It does **not** restrict the addon ID prefix — any enabled add-on declaring `<extension point="xbmc.python.module" library="lib" />` appears in the picker.
2. **Import & Module Name Rule (`umbrella/resources/lib/modules/tools.py:136-146` & `sources.py:1890-1898`):**
   ```python
   sys.path.append(xbmcvfs.translatePath(f'special://home/addons/{addonid}/lib'))
   pkg_name = addonid.split('.')[-1]
   fs_sources = getattr(import_module(pkg_name), 'sources')
   ```
   - For `service.scraper.kanso`, `addonid.split('.')[-1]` is **`kanso`** → imports **`lib/kanso/__init__.py`** → calls **`kanso.sources(ret_all=...)`**!
   - **Zero namespace collision** across Kanso-Project (`service.kanso` exposes `kanso_service`; `service.kanso.megacloud` exposes `kanso_megacloud`; `plugin.video.kanso` uses `resources.lib.*`).
   - Umbrella's `client.py:131` also imports `f'{pkg_name}.modules.cfscrape'` (`kanso.modules.cfscrape`) as a fallback CF adapter — we will include a clean `kanso.modules.cfscrape` shim.
3. **Provider Class & Dict Contract (`sources.py:586-731, 992, 1063-1086`):**
   - `kanso.sources(specified_folders=None, ret_all=False)` returns `[(module_name, source_class), ...]`.
   - Each `source_class` exposes class attributes `priority`, `pack_capable`, `hasMovies`, `hasEpisodes` and methods:
     - `sources(self, data, hostDict)` → list of source dicts
     - `sources_packs(self, data, hostDict, search_series=False, total_seasons=None, bypass_filter=False)` (when `pack_capable=True`)
     - `resolve(self, url)` (for non-direct hosters/embeds if needed)
   - Umbrella passes `data = {'title', 'year', 'imdb', 'tvdb', 'season', 'episode', 'tvshowtitle', 'aliases', 'premiered'}` (movies omit `tvshowtitle`/`season`/`episode`).
   - Standard torrent source dict:
     ```python
     {
         'source': 'torrent', 'language': 'en', 'direct': False, 'debridonly': True,
         'provider': 'nyaa', 'hash': info_hash, 'url': f'magnet:?xt=urn:btih:{info_hash}&dn={name}',
         'name': name, 'name_info': name_info, 'quality': quality, 'info': info_str,
         'size': size_gb, 'seeders': seeders,
         # pack-only fields when returned by sources_packs():
         # 'package': 'season' | 'show', 'episode_start': int, 'episode_end': int, 'last_season': int
     }
     ```
4. **Critical Umbrella Direct/Embed Filtering Finding (`umbrella/resources/lib/modules/sources.py:1195-1274, 1349, 1575-1598`):**
   - Umbrella's `sourcesFilter()` **strips all `'direct': True` items** whose `provider` is not in Umbrella's hardcoded account allowlist (`easynews`, `plexshare`, `gdrive`, `filepursuit`, `*_cloud`), and filters non-magnet `'direct': False` items strictly against debrid premium hosters!
   - The **only** non-debrid direct items Umbrella passes straight through `sourcesFilter()` to `sourcesResolve()` are items tagged `'local': True, 'direct': True` (line 1195 & 1349).

---

## User Review Required & Open Questions

> [!IMPORTANT]
> Please confirm your preference on these 3 architectural decisions before I begin implementation:

1. **Addon ID (`service.scraper.kanso` vs `script.module.*`):**
   - `service.scraper.kanso` works **natively out-of-the-box in Umbrella** (because Umbrella discovers by `type="xbmc.python.module"` and loads `addonid.split('.')[-1]` = `kanso` from `lib/kanso/`).
   - *Trade-off:* A few older third-party CocoScrapers forks (not Umbrella) filter strictly on `addonid.startswith('script.module.')`. Since you specifically requested **`service.scraper.kanso`** and Umbrella is our primary external reference, I recommend proceeding with **`service.scraper.kanso`** (`lib/kanso/`). Confirm?

2. **Embed Providers in External CocoScrapers Callers (Umbrella):**
   - **Recommended default:**
     - `kanso.sources()` (called with no arguments by Umbrella) returns enabled **Torrent** providers by default (100% clean, debrid-cached torrents in Umbrella — no stripped items or unexpected behavior).
     - `kanso.sources(specified_folders=['embeds'])` and the native API (`kanso.scrape_embeds()`, `kanso.scrape_all()`) expose all **5 Embed** providers + extractors to `plugin.video.kanso` and external Python/CLI/HTTP programs.
     - Add an **opt-in setting** in `service.scraper.kanso` (`embed.umbrella_direct_passthrough`, **default: OFF**) that, when toggled ON, includes resolved embed HLS streams in `kanso.sources()` tagged `'local': True, 'direct': True` so Umbrella users who *want* anime embed fallbacks inside Umbrella can enable them too!
   - Does this default + opt-in passthrough fit what you want?

3. **External Program Access — Local HTTP JSON API (`service.py`):**
   - Just like `service.kanso.megacloud` (`v1.1.0`), should `service.scraper.kanso` include:
     - **(A — Recommended)** Pure-Python importable module (`import kanso`) + bare-Python CLI (`python3 -m kanso scrape ...`) **AND** an opt-in local HTTP JSON API (`lib/service.py`, `http.enabled` default **`false`** so 0 idle threads/RAM on Kodi 22 Piers until toggled ON, exposing `GET /health`, `GET /providers`, `GET /scrape/torrents`, `GET /scrape/embeds`, `GET /resolve`)?
     - **(B)** Python module + CLI only (no `xbmc.service` HTTP server)?

4. **Settings Ownership Between `plugin.video.kanso` and `service.scraper.kanso`:**
   - **Recommended:** Move provider toggles (`provider.nyaa`, `provider.animetosho`, `provider.nekobt`, `provider.torrentio`, `provider.bitsearch`, `provider.piratebay`, `provider.anikoto`, `provider.animepahe`, `provider.gogo`, `provider.hianime`, `provider.watchnixtoons2`, alt-host toggles, `animetosho.paging`, `torrentio.config`, `embed.config`) into **`service.scraper.kanso/resources/settings.xml`** (just like `service.kanso` and `service.subtitles.kanso` own their native settings via `kanso_service.settings_proxy`!), keep a one-click **"Open Kanso Scraper Settings"** action in `plugin.video.kanso`, and route `control.getBool('provider.<id>')` transparently through `SettingsRouter` with automatic one-time migration of existing `plugin.video.kanso` provider toggles into `service.scraper.kanso`!
   - Confirm this matches the existing `service.kanso` / `service.subtitles.kanso` pattern?

---

## Architecture Diagram

```mermaid
flowchart TD
    subgraph Core["Shared Leaf Modules (Zero plugin.video.kanso Imports)"]
        SK["service.kanso (kanso_service)\nhttp_client, settings_proxy, safe_json, vfs, sync"]
        MC["service.kanso.megacloud (kanso_megacloud)\nMegaCloud/Rabbitstream decryptor"]
    end

    subgraph ScraperAddon["NEW: service.scraper.kanso (lib/kanso/)"]
        API["kanso/__init__.py\nCocoScrapers API: sources(), pack_sources()\nNative API: scrape_torrents(), scrape_embeds(), resolve_embed()"]
        MODS["kanso/modules/\nhttp.py, domains.py, source_utils.py, id_bridge.py,\ncontrol.py, extractors.py, cfscrape.py"]
        TOR["kanso/sources_kanso/torrents/\nnyaa, animetosho, nekobt, torrentio, bitsearch, piratebay"]
        EMB["kanso/sources_kanso/embeds/\nhianime, anikoto, animepahe, gogoanime, watchnixtoons2"]
        CLI["kanso/__main__.py (CLI) + lib/default.py (Settings UI)\n+ lib/service.py (Opt-in HTTP JSON API, autostart=false)"]
        API --> TOR
        API --> EMB
        TOR --> MODS
        EMB --> MODS
        CLI --> API
    end

    SK --> MODS
    MC --> MODS

    subgraph Consumers["Consumers"]
        KANSO["plugin.video.kanso\nDebrid CacheCheck, Smart Tail Cap, SmartPlay,\nLocal/Cloud/EasyNews, WindowXML UI, Player"]
        UMB["plugin.video.umbrella / Fen / POV\nAddons.GetAddons(xbmc.python.module)\nimport kanso -> kanso.sources()"]
        EXT["External Programs / Scripts / LAN Apps\nimport kanso / python3 -m kanso / HTTP JSON"]
    end

    KANSO -->|"Native Kanso API + SettingsRouter"| API
    UMB -->|"CocoScrapers API"| API
    EXT -->|"Python / CLI / Opt-in HTTP"| CLI
```

---

## Proposed Changes

### Phase 1: New Repository `Kanso-Project/service.scraper.kanso` — Core Runtime & Manifest
Create `/mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/` (with `main`, `omega`, `piers` branches, CI & Release workflows, and full pytest suite):

#### [NEW] `addon.xml`
- ID: `service.scraper.kanso`, Name: `Kanso Scrapers`, Provider: `Kanso Project`, Version: `1.0.0` (branch tags `v1.0.0.omega.1` / `v1.0.0.piers.1`).
- `<requires>`: `xbmc.python` (`3.0.1`), `script.module.beautifulsoup4`, `service.kanso`, `service.kanso.megacloud`.
- `<extension point="xbmc.python.module" library="lib" />` (enables Umbrella/Fen/POV discovery & `import kanso`).
- `<extension point="xbmc.python.pluginsource" library="lib/default.py"><provides>executable</provides></extension>` (enables opening settings, toggle-all actions, and health checks from Kodi).
- `<extension point="xbmc.service" library="lib/service.py" start="startup" />` (lightweight: exits immediately or waits cleanly on `Monitor.waitForAbort()` with 0 threads when `http.enabled=false`).

#### [NEW] `resources/settings.xml` & `resources/language/resource.language.en_gb/strings.po`
- Categories:
  1. **Torrent Providers:** toggles for `nyaa`, `nyaaalt`, `animetosho`, `animetoshoalt`, `animetosho.paging`, `nekobt`, `torrentio`, `torrentio.config`, `bitsearch`, `piratebay` + CocoScrapers-style actions (*Enable All Torrents*, *Disable All Torrents*, *Defaults*).
  2. **Embed Providers:** toggles for `anikoto`, `animepahe`, `animepahealt`, `gogo`, `gogoalt`, `hianime`, `watchnixtoons2`, `embed.config`, `embed.umbrella_direct_passthrough` (default `false`) + *Enable/Disable All Embeds*.
  3. **External API & Diagnostics:** `http.enabled` (`false`), `http.host` (`127.0.0.1`), `http.port` (`5124`), `debug.enabled`, *Run Scraper Health Check*, *Clear Scraper Caches & Mirror Failures*.

#### [NEW] `lib/kanso/modules/` (Pure-Python / Kodi-Optional Core)
- `control.py`: Kodi-optional settings/logging/cache facade (works inside Kodi via `xbmcaddon.Addon('service.scraper.kanso')` AND in bare Python with dict/env overrides; zero SWIG leaks).
- `http.py`: Thin wrapper over `kanso_service.http_client` (with bare-Python stdlib `urllib` fallback when run outside Kodi, modern `PROTOCOL_TLS_CLIENT`, float timeouts, FlareSolverr hook, 429 retry-once).
- `domains.py`: Scraper domain registry, `join_url()`, `AdaptiveCircuitBreaker`, mirror cooldowns, sticky direct ↔ `translate.goog` failover.
- `source_utils.py`: Pure-Python `isolate_show_title`, `score_title_candidate`, `expand_sequel_season_aliases`, `filter_sources`, `getQuality`, `getInfo`, `parse_size`, plus CocoScrapers formatting helpers (`to_coco_torrent_item()`, `to_coco_direct_item()`).
- `id_bridge.py`: Unified query normalizer bridging **Kanso queries** (`mal_id`, `query`, `episode`, `season`, `part`, `status`, `hints`) ↔ **CocoScrapers `data` dicts** (`imdb`, `tvdb`, `title`, `tvshowtitle`, `year`, `season`, `episode`, `aliases`, `premiered`), with optional read-only `mappings.db` lookup (from `plugin.video.kanso` profile or configured path) and lazy `malsync` fallback (4s timeout + 24h cache + 10m cooldown).
- `extractors.py`: Standalone `megaplay_extractor` (with 30-min dead-ID negative cache), `megacloud` delegation to `kanso_megacloud`, and pure HLS/stream/subtitle extraction helpers (zero `soupsieve`, `Range: bytes=0-0` probes).
- `cfscrape.py`: Compatibility shim so Umbrella's `import_module('kanso.modules.cfscrape')` never raises `ImportError`.

---

### Phase 2: Migrate Providers + Dual API Surfaces (`lib/kanso/`)

#### [NEW] `lib/kanso/sources_kanso/torrents/` (6 Providers)
- `torrent_base.py`: Decoupled `TorrentScraperBase` (zero `Debrid` import! Returns raw, deduplicated, title-scored torrent candidates + provides `CocoTorrentAdapter` base class implementing `sources(data, hostDict)` and `sources_packs(data, hostDict, ...)`).
- `nyaa.py`, `animetosho.py`, `nekobt.py`, `torrentio.py`, `bitsearch.py`, `piratebay.py`:
  - Each exposes:
    1. `class source` (CocoScrapers interface: `priority`, `pack_capable`, `hasMovies`, `hasEpisodes`, `sources(data, hostDict)`, `sources_packs(...)`)
    2. `class Sources` (Kanso native interface returning raw candidate dicts — preserving 100% of our existing optimizations: parallelized queries, sticky direct↔`translate.goog` alt-host fallback, `nekobt` 24h cache + `score>=140` early break, `animetosho` 8s timeout, `expand_sequel_season_aliases()`, zero-`soupsieve` BS4).

#### [NEW] `lib/kanso/sources_kanso/embeds/` (5 Providers)
- `embed_base.py`: Shared embed scraper helpers (`_normalize_title_text`, `_score_candidate`, mirror failover, optional `CocoEmbedAdapter`).
- `hianime.py`, `anikoto.py`, `animepahe.py`, `gogoanime.py`, `watchnixtoons2.py`:
  - Each exposes `class Sources` (Kanso native embed interface returning normalized server/stream/subtitle/skip-time candidates) and `class source` (CocoScrapers-compatible adapter when `embeds` folder or `embed.umbrella_direct_passthrough` is active).

#### [NEW] `lib/kanso/__init__.py`, `lib/kanso/__main__.py`, `lib/default.py`, `lib/service.py`
- `kanso/__init__.py`:
  - **CocoScrapers API:** `sources(specified_folders=None, ret_all=False)`, `enabledCheck(module_name)`, `pack_sources(sourceSubFolder='torrents')`.
  - **Kanso & External Program API:** `scrape_torrents(...)`, `scrape_embeds(...)`, `scrape_all(...)`, `resolve_embed(...)`, `list_providers()`, `clear_caches()`.
- `kanso/__main__.py`: Bare-Python CLI (`python3 -m kanso providers`, `python3 -m kanso torrents --title "Frieren" --ep 1`, `python3 -m kanso embeds --title "Frieren" --ep 1 --json`).
- `lib/default.py`: Kodi executable actions (`openSettings`, `toggleAllTorrents`, `toggleAllEmbeds`, `Defaults`, `healthCheck`, `clearCache`).
- `lib/service.py` *(if Option A chosen)*: Opt-in HTTP JSON server (`127.0.0.1:5124`, `autostart=false`, zero-restart hot-toggle via `SettingsMonitor.onSettingsChanged()`).

---

### Phase 3: `plugin.video.kanso` Thin Adapter Migration & Settings Delegation

#### [MODIFY] `plugin.video.kanso/addon.xml`
- Add `<import addon="service.scraper.kanso" version="1.0.0"/>` (pinned to `1.0.0.{omega,piers}.1` on release branches).

#### [MODIFY] `plugin.video.kanso/resources/lib/pages/`
- Refactor the 6 torrent modules (`nyaa.py`, `animetosho.py`, `nekobt.py`, `torrentio.py`, `bitsearch.py`, `piratebay.py`) and 5 embed modules (`hianime.py`, `anikoto.py`, `animepahe.py`, `gogoanime.py`, `watchnixtoons2.py`) into **thin adapters** importing `kanso.sources_kanso.*`, injecting Kanso's `database` / `hints` / `Debrid().torrentCacheCheck()` single-batch hook so:
  - 100% of existing Kanso features (Smart Tail Cap, pre-debrid + sort-stage sequel alias parity, single-batch `Debrid().torrentCacheCheck()`, AnimeSkip/embed skip times, Kodi 22 subtitle parser, Zero-Wait pre-resolve, Series Profiles) continue working identically with **zero regressions**.
  - `localfiles.py`, `debrid_cloudfiles.py`, and `easynews.py` remain in `plugin.video.kanso`.

#### [MODIFY] `plugin.video.kanso/resources/lib/ui/{control,source_utils,domains,megaplay_extractor}.py` & `service.kanso` `settings_proxy.py`
- Add `SCRAPER_ADDON_ID = 'service.scraper.kanso'` and `SCRAPER_NATIVE_SETTING_IDS` to `kanso_service/settings_proxy.py` (following the exact `SERVICE_NATIVE_SETTING_IDS` / `SUBTITLE_NATIVE_SETTING_IDS` pattern) + one-time setting migration so existing users' enabled/disabled provider choices carry over seamlessly.
- Add AST leaf-isolation lint test (`test_kanso_scraper_leaf_modules_zero_plugin_imports`) in `plugin.video.kanso/tests/lint/test_ast_integrity.py`.

---

### Phase 4: Ecosystem Integration, GitHub Repo & Dual-Channel Release
- Create public GitHub repo `Kanso-Project/service.scraper.kanso` (standard topics, labels, `ci.yml`, `release.yml`, `omega` & `piers` branches).
- Register `omega/service.scraper.kanso` and `piers/service.scraper.kanso` submodules in `Kanso-Project/repository.kanso` (and add to `development.kanso/scripts/verify_kanso_ecosystem.py` + `audit_rebrand.py`).
- Release `service.kanso` (for `settings_proxy` scraper routing), `service.scraper.kanso` (`v1.0.0.omega.1` / `v1.0.0.piers.1`), and `plugin.video.kanso` (`v1.2.0.omega.1` / `v1.2.0.piers.1` — minor bump for scraper split).

---

## Verification Plan

### Automated Tests
1. **`service.scraper.kanso` standalone test suite (`pytest` + `ruff` + `compileall`):**
   - **Zero-Kodi bare-Python test:** import `kanso` and run providers + CLI with ZERO `xbmc*` modules present.
   - **Umbrella / CocoScrapers contract test:** simulate Umbrella's exact discovery & execution sequence (`sys.path.append(.../lib)`, `import_module('kanso').sources()`, `sources(ret_all=True)`, `pack_sources()`, `import_module('kanso.modules.cfscrape')`, `source().sources(umbrella_data, hostDict)`, `source().sources_packs(...)`) verifying every required CocoScrapers field (`source`, `provider`, `hash`, `url`, `name`, `quality`, `info`, `size`, `seeders`, `direct`, `debridonly`, pack metadata).
   - **Embed & Extractor test:** verify all 5 embed providers + MegaPlay negative cache + `kanso_megacloud` delegation + opt-in `embed.umbrella_direct_passthrough` toggle.
   - **Opt-in HTTP API test** *(if Option A selected)*: verify `autostart=false` starts 0 servers, hot-toggle starts/stops cleanly, `/health`, `/providers`, `/scrape/torrents`, `/scrape/embeds` return valid JSON.
2. **`plugin.video.kanso` full gates:**
   - `python3 scripts/verify_all.py --fail-below 95` (preserving 100% module coverage, `>= 95%` function coverage, AST leaf-isolation guard, zero warnings).
   - `python3 scripts/e2e_v630_suite.py` (all 140 E2E tests green).
3. **Full Kanso-Project ecosystem & live CDN gates:**
   - `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py`
   - `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_rebrand.py`
   - Watch all GitHub Actions CI + Release + `repository.kanso` + `kanso-project.github.io` workflows to completion and verify live SHA-256 manifests for both `omega` and `piers` channels.

### Manual Verification (After User Updates Device via Kodi Repo)
- In **Kodi → Umbrella → Settings → Provider Accounts → External Providers**, select **Kanso Scrapers** (`service.scraper.kanso`), verify Umbrella accepts it with zero error dialog, and scrape an anime episode/movie to confirm torrent results appear and resolve via Umbrella's debrid resolvers.
- In **Kodi → Kanso**, verify torrent + embed scraping, Smart Tail Cap, Rescrape, and Settings → Providers work seamlessly.

# Kanso-Project Master Engineering Rules (`AGENTS.md`)

Authoritative engineering invariants, Kodi naming & SWIG standards, and release mandates across the **Kanso-Project** GitHub organization (`https://github.com/Kanso-Project`). Every repo under `/mnt/sharedroot/projects/Kanso-Project/` enforces these workspace rules alongside its own `<repo>/AGENTS.md` and `<repo>/docs/`. See [docs/README.md](docs/README.md) for the workspace documentation index.

---

## 1. Repository Catalog & Acyclic Dependency Graph

All projects are standalone repositories under `/mnt/sharedroot/projects/Kanso-Project/` starting at **`v1.0.0`**:

- **Infrastructure & Data (`2` repos):**
  - `kanso-project.github.io`: GitHub Pages Kodi repo (`https://kanso-project.github.io/`, `addons.xml`, `addons.xml.md5`, nginx-style `index.html`, ZIP archives).
  - `database.anime.kanso`: Automated 14-source anime mapping/metadata SQLite pipeline (`anime_mappings.db`, `anime_metadata.db`) published via GitHub Releases (`latest` + versioned tags).
- **Zero-Internal-Dependency & Shared Module Add-ons (`11` repos):**
  - `repository.kanso`: `xbmc.addon.repository` pointing to `https://kanso-project.github.io/`.
  - `resource.images.studios.kanso.coloured` / `resource.images.studios.kanso.white`: `kodi.resource.images` (`type="studios"`) packs.
  - `plugin.autowidget.kanso`: `xbmc.python.pluginsource` (`executable video audio`) + `xbmc.service` + `kodi.context.item` standalone Kodi 21/22 dynamic widget rotator, merger, and shortcut manager (adopted from `drinfernoo/plugin.program.autowidget`, LGPL-3.0-or-later; zero reverse Kanso dependency; Omega & Piers).
  - `service.kanso.flaresolverr`: `xbmc.service` headless Cloudflare/WAF solver daemon.
  - `service.kanso.megacloud`: `xbmc.service` + `xbmc.python.script` + `xbmc.python.module` (`kanso_megacloud`) dual-mode MegaCloud decryptor (in-process Python module + optional `:4000` HTTP webservice for Otaku/LAN; Omega & Piers).
  - `metadata.anime.kanso`: `xbmc.metadata.scraper.tvshows` + `xbmc.metadata.scraper.movies` + `kodi.context.item` library scraper.
  - `service.kanso`: `xbmc.service` + `xbmc.python.module` (`kanso_service`) owning background daemon, `62` service settings, 4-way `SettingsRouter` (`plugin` + `service` + `subtitles` + `scraper`), and `10` AST-enforced zero-plugin leaf modules (`migration.py`, `metrics.py`, `safe_json.py`, `connectivity.py`, `circuit_breaker.py`, `sqlite_pool.py`, `vfs.py`, `settings_proxy.py`, `http_client.py`, `sync.py`).
  - `service.scraper.kanso`: `xbmc.service` + `xbmc.python.pluginsource` (`executable`) + `xbmc.python.module` (`lib/kanso`) standalone 6-Torrent + 5-Embed scraper module (CocoScrapers/Umbrella-compatible, bare-Python CLI, opt-in `:5124` HTTP JSON API, `31` settings; `<requires>` `service.kanso`, `service.kanso.megacloud`).
  - `context.kanso`: `kodi.context.item` widget-aware context menu (`ActivateWindow(Videos,...,return)` on Home widgets vs `Container.Update(...)` in `MyVideoNav`, `RunPlugin` for modals, RO `info.db`/`mappings.db`).
  - `service.subtitles.kanso`: `xbmc.subtitle.module` VideoOSD subtitle bridge (`29` subtitle settings).
- **Flagship Tier 2 Video Add-on (`1` repo):**
  - `plugin.video.kanso`: `xbmc.python.pluginsource` (`<requires>` `service.kanso`, `service.kanso.megacloud`, `service.scraper.kanso`, `context.kanso`, `service.subtitles.kanso`).

**Acyclic Dependency Invariant (`C-27`):** Companion add-ons must NEVER `<import addon="plugin.video.kanso"/>` or import `resources.*` from `plugin.video.kanso`. Cross-addon IPC uses `kanso.*` window properties, `KANSO_METRIC`, and `kanso.{service,subtitle,scraper}_settings_epoch`.

---

## 2. Kodi Official Naming & Packaging Standards

Per Kodi Wiki (`Add-on structure`, `Add-on rules`, `About Add-ons`), `kodi-addon-checker`, and `xbmc/addons/addoninfo/AddonInfo.cpp`:
- Directory name and `addon.xml` `id` MUST match identically, using strictly lowercase `[a-z0-9.-]` with standard prefixes: `plugin.video.*`, `service.*`, `service.subtitles.*`, `context.*`, `metadata.*`, `resource.images.studios.*`, `repository.*`. Never use legacy `script.service.*` for pure services.
- Include `en_GB` (or `en`) `<summary>`, `<description>`, `<license>`, `<platform>`, `<source>`, and `<assets>` (`icon.png`, optional `fanart.jpg`/`clearlogo.png`/`screenshot`) in `addon.xml`, use `strings.po` (never `strings.xml`), UNIX LF line endings, lowercase asset paths, and zero bundled `.dll`/`.so`/`.pyc` binaries.
- Every release ZIP must exclude `tests/`, `docs/`, `teamwork/`, `scratch/`, `.git/`, and `__pycache__/` and pass `kodi-addon-checker` + `oxipng -o 4 --strip safe` on staged PNGs.
- **Extension Ordering for Repository Visibility:** Kodi's `CAddonInfo::MainType()` classifies an add-on by its **first** `<extension>` element and hides `xbmc.python.module`-first add-ons from browsable repository categories (`Services` / `Program add-ons`). Multi-role module add-ons MUST declare `xbmc.service` or `xbmc.python.pluginsource` (`<provides>executable</provides>`) **before** `xbmc.python.module`.
- **Zero `lib/` Entrypoint Shadowing:** Inside any `<extension point="xbmc.python.module" library="lib"/>` directory, place **only** the namespaced package directory (e.g., `lib/kanso/`). Never place `default.py` or `service.py` inside `lib/` where Kodi's shared `sys.path` can shadow another add-on's entrypoints; place uniquely named root entrypoints (`scraper_default.py`, `scraper_service.py`) at the add-on root instead.
- **`Textures13.db` Artwork Cache Busting:** Kodi caches `<assets>` (`icon`, `fanart`, `clearlogo`, `poster`) by path/URL and does not refresh them when bytes change at the same filename. Whenever replacing artwork after an initial release, point `<assets>` in `addon.xml` to a new filename/path (e.g., `resources/kanso_{icon,fanart,logo,poster}.png`, retaining legacy root PNGs if tests check them).

---

## 3. Workspace Governance & Network Boundaries

- **Execution Baseline:** Run Kanso commands inside `/mnt/sharedroot/projects/Kanso-Project/<repo>`. Always pass `--no-gpg-sign` on `git commit` and `--no-sign` on `git tag`. Keep `RPDevs-Builds/*` untouched as read-only archive.
- **Two-Stage Concern Lifecycle & Read-Only Production Telemetry:**
  - **100% Read-Only Production (`10.13.0.16`):** Audit ONN `10.13.0.16` strictly via `audit_onn_logs.py` (HTTP GET `/tail?offset=<N>`). Zero writes, ADB pushes, sideloads, or restarts.
  - Local headless Kodi 21/22 fixes graduate to `FIXED_VERIFIED_LOCAL_E2E`, and advance to `PRODUCTION_CONFIRMED` only after passive read-only log verification post-update.
- **Documentation Split:** Ecosystem/cross-repo rules, docs, scripts, source artwork, and shared skills live in the private `development.kanso` repository (`development.kanso/{AGENTS.md,docs/,plans/,scripts/,images/}`), with a lean router stub at `/mnt/sharedroot/projects/Kanso-Project/AGENTS.md`. Repo-specific internals live in `Kanso-Project/<repo>/docs/`. Keep every `AGENTS.md` `< 22,000` bytes (`< 19,500` soft).
- **Kanso-Scoped Plan, Walkthrough & Script Archival (Overrides `/home/llmuser/projects/.plans/` & `.scripts/`):**
  - For all work inside `/mnt/sharedroot/projects/Kanso-Project/` and its subprojects, archive every Implementation Plan and Walkthrough under `development.kanso/plans/YYYY-MM-DD/<subproject>/implementation_plan_YYYY-MM-DD_HHMMSS.md` and `walkthrough_YYYY-MM-DD_HHMMSS.md`, and catalog each entry in `development.kanso/plans/INDEX.md`.
  - Store all Kanso cross-repo supporting documentation in `development.kanso/docs/` and reusable helper scripts in `development.kanso/scripts/` (cataloged in `development.kanso/scripts/SCRIPTS.md`).
  - Commit (`--no-gpg-sign`) and push updates to private `Kanso-Project/development.kanso`; do **not** write Kanso plans, walkthroughs, or scripts into `/home/llmuser/projects/.plans/` or `/home/llmuser/projects/.scripts/`.

---

## 4. Deployment & 100% GitHub-Native Multi-Channel Release Pipeline

- **Zero Custom Domains / Zero Target Interference:** Releases publish exclusively via tag-based GitHub Actions (`v*` -> `.github/workflows/release.yml` -> `reusable-kodi-release.yml`) to **GitHub Releases** and dispatch `repository_dispatch` (`types: [update]`) to **`repository.kanso`** (`v2.0.0`), which deploys a zero-bloat orphan build to **`https://kanso-project.github.io/`** across 3 SHA-256 verified channels: `repo/` (universal), `omega/` (`minversion="20.9.1" maxversion="21.89.999"`, `.omega.N` URL-safe suffix), and `piers/` (`minversion="21.90.701"`, `.piers.N` URL-safe suffix — never use `+` in versions because Kodi URL-decodes `+` to space).
- **Always Roll Versions (No Tag/Version Reuse):** Every release MUST strictly increment the version (e.g., `.omega.N+1` / `.piers.N+1`) and push a new `v*` tag. Never force-overwrite or reuse a published version/tag, and never leave a code fix on a channel branch without rolling its version so Kodi AddonManager always detects an update.
- **Safe Release Metadata Parity:** Match `<addon\b[^>]*\bversion="[^"]+"` (never a bare `version="..."` regex that can corrupt `<?xml version="1.0"?>`). Keep `addon.xml`, `changelog.txt` (`Changelog v<ver>`), and `news.txt` (`[B]KANSO v<ver>[/B]`, `=`/`-` dividers `<= 32` chars for `textviewer.xml`) synchronized via regex replacement (`re.sub`) and validate `test_cr04_t1_news_txt_and_changelog_release_metadata_format` on each channel branch before pushing tags.
- **Dependency-Ordered Releases & CI Parity:** Push & release dependency add-ons (`service.scraper.kanso`, `service.kanso`, `service.kanso.megacloud`, `repository.kanso` submodule registration) *before* tagging `plugin.video.kanso`. Include `requirements-dev.txt` (e.g., `beautifulsoup4`) in standalone repos using `reusable-kodi-test.yml` so bare-Python CI runners pass.
- **Preserve Channel-Pinned `<import>` Versions on Merge:** Merging `main` into `omega`/`piers` (especially with `-X theirs`) can overwrite channel-suffixed `<import addon="..." version="X.Y.Z.{omega,piers}.N"/>` pins in `addon.xml` with unchannelled `main` versions. Always restore/verify every companion `<import>` channel suffix on `omega` and `piers` and validate `test_abi_t2_tri_addon_version_lockstep_and_python314_clean_imports` + `test_cr04_t1_release_addon_dry_run_validates_current_metadata` on each channel branch before tagging and pushing.

---

## 5. Dual Kodi 20/21 (Nexus/Omega) & Kodi 22 (Piers) Compatibility

- **`InfoTagVideo` & SWIG Contracts:** Populate metadata via `vinfo = li.getVideoInfoTag()` typed setters (never `ListItem.setInfo()`). Guard Kodi 22+ exclusive setters (`setOriginalLanguage`, `setTagLine`, `setSeasonPlot`, `setAvailableFanart`, `setHdrType`) with `hasattr` + `li.setProperty(...)` fallback. Coerce all C++ args (`str(val or '')`, `int(val or 0)` — never `None` or `'None'`). Filter art via `clean_art_dict()`.
- **Dual Language Matching:** Route audio/subtitle selectors through `is_language_match()` (BCP 47 `ja`/`en` + ISO 639-2 `jpn`/`eng`); keep `latin-1` last in encoding fallbacks.
- **Kodi 22 External Subtitle & VFS Contract:** Strip BOM/whitespace to byte 0, validate cues, promote hour-less VTT, reject HTML/JSON stubs with origin fallback, write via `atomic_write_text(..., vfs_path='special://temp/...')`, use `os.listdir()` in `del_subs()`, use per-play `sub_tag` nonces, and skip `del_subs()` on Zero-Wait handoffs.
- **Sort & Python 3.11–3.14 Hygiene:** Populate `li.setDateTime("YYYY-MM-DDTHH:MM:SS")` (`hasattr`-guarded) and `info['episodes']`. Zero PEP 594 removed stdlib imports; use `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` + `TLSVersion` bounds; cooperative `super().__init__()`; `None` sentinels instead of mutable defaults; `control.log()` instead of `print()`; keep `schedule_next_page_prefetch` a no-op.
- **Lazy-Dispatch Internal Globals (PEP 562 Caveat):** In lazy-dispatch modules (`if not _router_mod.is_lazy_dispatch():`), module `__getattr__` only intercepts external attribute access, NOT bare internal global lookups. Always resolve lazy-only helpers inside functions via `globals().get(name)` + `importlib.import_module(...)` and cover with a lazy-dispatch unit test removing those symbols from `Main.__dict__`.

---

## 6. Kodi C++ Settings Schema & Memory Safeguards

- Route all setting reads/writes through centralized accessors (`getBool`, `getInt`, `getStr`, `getNumber`, `*List`) with `try...except Exception:` and pre-C++ coercion. Protect module-load `xbmcaddon.Addon()` with static fallbacks for ZIP-upgrade transients.
- Declare UI strings strictly within `#30000`–`#30999` (`#31000+` reserved for skins; standalone module add-ons like `service.scraper.kanso` may use `#32000`–`#32999`). Use `<level>4</level>` with `help=""` for internal settings, keep zero duplicate IDs, and verify all settings in AST/schema tests.
- **Removed `<constraints><options>` Migration:** When removing an obsolete option value from `resources/settings.xml` (e.g., `'otaku'` -> `'kanso'`), Kodi C++ rejects the old value on load and returns the default to Python, preventing `getSetting(sid) == 'old'` from matching. Migration shims MUST also inspect and atomically rewrite stale entries in raw `userdata/addon_data/<addon_id>/settings.xml`.
- **64 KB UTF-8 Window Property Ceiling:** Reject payloads `> 65,536` UTF-8 bytes in `Window(10000)` / `BaseWindow`; divert large payloads to SQLite WAL `cache.db` and truncate `TextViewerXML` at line boundaries (`<= 60,000` B).
- **Modal Disposal & Non-Folder Flags:** Wrap `doModal()`/`.run()` in `try...finally: dlg.close(); del dlg`; mark modal menu items `isFolder=False, isPlayable=False`; never call `closeAllDialogs()` in `draw_items()`; scale 32-bit `MemoryWatermarkGuard` (`900/2600 MB` on `<= 2.5 GB`; `1152/3400 MB` on `> 2.5 GB`).

---

## 7. SQLite Concurrency, Static Dictionaries & GUI Protocols

- **In-Memory Locks Only:** Never create `*.db.lock` files. Use `threading.RLock()` and `execute_write_with_retry()` (`10–150ms` jittered backoff).
- **Read-Only URI & Checkout Refcounting:** `info.db` / `mappings.db` enforce `is_readonly=True` (`file:{abs_path}?mode=ro`, `uri=True`), skip write PRAGMAs/WAL checkpoints, partition pools by `(abs_path, is_readonly)`, clamp `mmap_size = 0` on low-RAM on both RW & RO pools, and use refcounted deferred-close (`acquire_connection()` / `release_connection()` / `_close_or_defer()`) so `control.cleanup()` (`close_thread_connections()`) never closes another thread's active query.
- **WindowXML & Sorting:** Never handle Action ID `7`, `100`, or double-click in `onAction()` when `onClick()` exists. Never call `list_control.reset()` for in-place updates; mutate `getListItem(idx)` + `removeItem()`. Keep `<defaultcontrol>` valid (`omit` on dynamic-list dialogs). Use `SORT_METHOD_UNSORTED` for `"Default"`, keep titles in `labelMask` and metadata in `label2Mask`, and pin `Next Page` (`bottom`) / filters (`top`).

---

## 8. Responsive Abort Loops, Scrapers & HTTP Resilience

- Never sleep `> 500ms`; use `waitForAbort(seconds)` and always abort retries/side-effects when `waitForAbort()` returns `True`.
- **Zero-`soupsieve` BS4:** Never use `.select()` / `.select_one()`; use `.find()` / `.find_all()`.
- **Domain-Agnostic Scrapers & Upstream Parity:** Never integrate proxy-only redundant scrapers; verify historical commits and upstream (`Goldenfreddy0703/Otaku`) before refactoring scrapers/resolvers. Derive origins dynamically (`urlparse`), probe redirects with `Range: bytes=0-0`, merge `show_pack` into `parallel_process` before one batched `torrentCacheCheck()`, score via `isolate_show_title` / `score_title_candidate`, invoke `expand_sequel_season_aliases()` in both `filter_sources()` and `sortSources()`, enforce Tier 0–3 relevance gating, and use `AdaptiveCircuitBreaker` (`get_snapshot()`/`get_failed_mirrors()` hydrated across invokers).
- **Mandatory End-to-End Live Verification Before Adding Domains:** Never add or retain a scraper domain, mirror, or `translate.goog` proxy based on homepage HTTP 200, search listings, or DNS whitelisting alone. Always verify the **actual scraper endpoints** live (search URL, series/episode list, embed/JSON response, HLS playlist + `Range` media segment / subtitle VTT, and required `Referer` header), confirm HTML/JSON matches the parser, and present verified vs. rejected candidates for user sign-off before committing to `domains.py`/`domains.json`.
- **Load-Failure-Only Mirror Fallbacks:** Multi-mirror scrapers (`HiAnime`, `GogoAnime/Anitaku`, etc.) must only rotate to fallback mirrors when the active mirror fails to load; when a mirror responds cleanly with `0` results, stop immediately without probing fallbacks.
- **HTTP Transport & Rate Limiting:** Cast `float(timeout)`, join URLs via `join_url()`, test TCP 443 before 53, use `safe_json()`/`loads_json()`, pass `'returnOnlyCookies': False` to FlareSolverr, fail fast (`<500ms`) on hard Cloudflare IP blocks with Turnstile cooldowns, retry HTTP 429 (`Retry-After` capped to `3s` with jitter), refresh OAuth with a 300s buffer, and emit single-line `KANSO_METRIC` markers (`event=route`, `event=scrape_summary`, `event=zero_wait_hit`, etc.).

---

## 9. Hermetic Offline Testing & Verification Gates

- Every test imports `conftest` (offline socket guard + Kodi 21/22 SWIG mocks), adheres to anti-placeholder rules (`test_suite_quality.py`), enforces non-vacuous linter scanned-item floors under `tests/lint/`, runs warning-clean (`-W default`, treating project `DeprecationWarning`/`ResourceWarning` as defects), and enforces `2:1` negative/edge-to-happy coverage on new features.
- Run per-repo gates (e.g., `python3 scripts/verify_all.py --fail-below 95` enforcing `100%` module / `>= 95%` function coverage in `plugin.video.kanso`, plus `ruff`, `compileall`, and `kodi-addon-checker`), and run the workspace gate from `/mnt/sharedroot/projects/Kanso-Project`:
  ```bash
  python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
  ```

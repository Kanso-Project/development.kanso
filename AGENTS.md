# Kanso-Project Master Engineering Rules (`AGENTS.md`)

Authoritative engineering invariants, Kodi naming & SWIG standards, and release mandates across the **Kanso-Project** GitHub organization (`https://github.com/Kanso-Project`). `development.kanso` is the **public** workspace governance, documentation, verification tooling, source artwork, and shared agent-skills repository. Every sibling repo under `<workspace-root>/` enforces these master rules alongside its own `<repo>/AGENTS.md` and `<repo>/docs/`. See [docs/README.md](docs/README.md) for the workspace documentation index.

> **Local Overrides:** Place machine-specific notes (local test device IPs, Git signing preferences, local paths) in gitignored `AGENTS.local.md` (or `<workspace-root>/AGENTS.local.md`) instead of editing tracked `AGENTS.md` files.

---

## 0. Verification & Workspace Commands

Run from `<workspace-root>/` (the directory containing `development.kanso/` and sibling repos; override with `KANSO_WORKSPACE_DIR`):

```bash
# Bootstrap workspace router symlink (and optionally clone all missing sibling repos)
python3 development.kanso/scripts/setup_workspace.py [--clone-all] [--protocol ssh] [--shallow]

# Full bottom-up portability, anti-drift, lint, and test gate
python3 development.kanso/scripts/verify_kanso_ecosystem.py

# Fast workspace status, channel pin parity, and optional live CDN / hygiene check
python3 development.kanso/scripts/kanso_status.py [--cdn] [--hygiene]

# Read-only telemetry audit (requires --host <device-ip>, KANSO_LOG_HOST, or offline --input <kodi.log>)
python3 development.kanso/scripts/audit_onn_logs.py --host "$KANSO_LOG_HOST" --json -
```

---

## 1. Repository Catalog & Acyclic Dependency Graph

All 17 repositories live as siblings under `<workspace-root>/`:

| Repository | Channel(s) | Kind & Key Extensions / Role |
| :--- | :--- | :--- |
| `development.kanso` | — | Public governance, cross-repo docs, verification/release scripts, artwork, shared skills |
| `.github` | — | Org profile, reusable Kodi CI/release workflows, community health templates |
| `kanso-project.github.io` | — | Auto-deployed GitHub Pages CDN (`repo/`, `omega/`, `piers/` SHA-256 manifests) — read-only locally |
| `database.anime.kanso` | — | Automated 15-source anime mapping/metadata SQLite pipeline (`anime_mappings.db`, slim `v2.9` `anime_metadata.db`) |
| `repository.kanso` | `repo` | `xbmc.addon.repository` (`v2.0.0`) routing Kodi 21 (`omega`) & Kodi 22 (`piers`) |
| `resource.images.studios.kanso.coloured` | `repo` | `kodi.resource.images` (`type="studios"`) coloured studio logos |
| `resource.images.studios.kanso.white` | `repo` | `kodi.resource.images` (`type="studios"`) monochrome white studio logos |
| `plugin.autowidget.kanso` | `omega`, `piers` | `xbmc.python.pluginsource` + `xbmc.service` + `kodi.context.item` (LGPL-3.0-or-later, adopted from `drinfernoo/plugin.program.autowidget`) |
| `service.kanso.gatecrasher` | `omega`, `piers` | Three-mode 100% pure-Python `xbmc.service` + `xbmc.python.script` + `xbmc.python.module` (`kanso_gatecrasher`, bundled HTTP/2, stdlib DoH, WAL Session Vault, local QR Web UI) |
| `gatecrasher-webext` | — | Manifest V3 Firefox (Desktop & Android, AMO-signed XPI) & Chrome (CRX3/unpacked) companion extension syncing browser sessions to `service.kanso.gatecrasher` |
| `service.kanso.megacloud` | `omega`, `piers` | `xbmc.service` + `xbmc.python.script` + `xbmc.python.module` (`kanso_megacloud` + optional `:4000` HTTP solver) |
| `metadata.anime.kanso` | `omega`, `piers` | `xbmc.metadata.scraper.tvshows` + `xbmc.metadata.scraper.movies` Kodi library scraper |
| `service.kanso` | `omega`, `piers` | `xbmc.service` + `xbmc.python.module` (`kanso_service`, 10 AST-enforced zero-plugin leaf modules, 4-way `SettingsRouter`, `content_sha256` DB sync) |
| `service.scraper.kanso` | `omega`, `piers` | `xbmc.service` + `xbmc.python.pluginsource` (`executable`) + `xbmc.python.module` (`lib/kanso`, 6 Torrent + 5 Embed scrapers, optional `:5124` HTTP API) |
| `context.kanso` | `omega`, `piers` | `kodi.context.item` widget-aware context menu (`ActivateWindow` vs `Container.Update`, RO SQLite URI) |
| `service.subtitles.kanso` | `omega`, `piers` | `xbmc.subtitle.module` VideoOSD subtitle bridge (8 providers, 29 settings) |
| `plugin.video.kanso` | `omega`, `piers` | Flagship Tier 2 `xbmc.python.pluginsource` (`<requires>` `service.kanso`, `service.kanso.megacloud`, `service.scraper.kanso`, `context.kanso`, `service.subtitles.kanso`) |

- **Acyclic Dependency Invariant (`C-27`):** **Don't** add `<import addon="plugin.video.kanso"/>` or import `resources.*` from `plugin.video.kanso` inside any companion add-on. **Do** communicate via `kanso.*` window properties, `KANSO_METRIC`, and `kanso.{service,subtitle,scraper}_settings_epoch`.

---

## 2. Kodi Official Naming, Packaging & File Hygiene

Per Kodi Wiki (`Add-on structure`, `Add-on rules`), `kodi-addon-checker`, and [docs/KODI_STANDARDS.md](docs/KODI_STANDARDS.md):

- **ID & Structure:** **Don't** mismatch directory name and `addon.xml` `id` or use legacy `script.service.*` for pure services. **Do** keep lowercase `[a-z0-9.-]` IDs, `en_GB`/`en` metadata, `<license>`, `<platform>`, `<source>`, `<website>https://kanso-project.github.io/</website>`, `<assets>`, `strings.po` (never `strings.xml`), and zero bundled `.dll`/`.so`/`.pyc` binaries.
- **Release ZIP Exclusions:** **Don't** ship AI agent or dev files in Kodi add-on ZIPs. **Do** exclude `AGENTS.md`, `WORKSPACE_AGENTS.md`, `AGENTS.local.md`, `.agents/`, `.gemini/`, `tests/`, `docs/`, `teamwork/`, `scratch/`, `.git/`, and `__pycache__/` in `.github/workflows/reusable-kodi-release.yml` and pass `kodi-addon-checker`.
- **Text-File & License Hygiene:** **Don't** commit CRLF line endings, UTF-8 BOMs, or executable (`0755`) bits on changelogs/licenses, or rely on `.github` license inheritance. **Do** write all `changelog.txt`, `CHANGELOG.md`, `LICENSE`, and `LICENSE.txt` files with UNIX LF, no BOM, and `0644` permissions; ship `LICENSE.txt` in every Kodi add-on repo and `LICENSE` in non-add-on repos (preserving upstream licenses such as LGPL-3.0-or-later on `plugin.autowidget.kanso` and MIT on `service.kanso.gatecrasher`).
- **Extension Ordering:** **Don't** put `xbmc.python.module` first on multi-role add-ons (Kodi's `CAddonInfo::MainType()` hides them from browsable repo categories). **Do** declare `xbmc.service` or `xbmc.python.pluginsource` (`<provides>executable</provides>`) before `xbmc.python.module`.
- **Zero `lib/` Entrypoint Shadowing:** **Don't** place `default.py` or `service.py` inside `<extension point="xbmc.python.module" library="lib"/>`. **Do** keep only the namespaced package under `lib/` (e.g., `lib/kanso/`) and place uniquely named root entrypoints (`scraper_default.py`, `scraper_service.py`) at the add-on root.
- **`Textures13.db` Artwork Cache Busting:** **Don't** overwrite an existing artwork filename expecting Kodi to refresh cached bytes. **Do** point `<assets>` in `addon.xml` to a new path (e.g., `resources/kanso_{icon,fanart,logo,poster}.png`) when replacing published artwork.

---

## 3. Workspace Governance, Portability & Network Boundaries

- **Portability & No Private Leaks:** **Don't** commit local workstation paths (Unix `/mnt/...`, user home directories, or Windows user profile paths), personal archive paths, or RFC 1918 LAN IPs into tracked docs, skills, scripts, changelogs, or plans, or write relative `../sibling-repo/` Markdown links inside standalone repo `AGENTS.md`/`README.md` (breaks single-repo CI). **Do** use repo-relative paths inside a repo, inline code backticks + canonical `https://github.com/Kanso-Project/<repo>` links across repos, `$KANSO_LOG_HOST` / `--host <device-ip>`, and RFC 5737 (`192.0.2.x`) or `<lan-host>` for examples.
- **Git Commits & Signing:** **Do** use conventional commits signed or unsigned per your local Git configuration; automated agent environments without GPG access should pass `--no-gpg-sign` on `git commit` and `--no-sign` on `git tag`.
- **GitHub CLI REST Preference:** **Don't** rely on `gh issue view` when classic-Projects GraphQL deprecation errors occur. **Do** query and comment via REST (`gh api repos/Kanso-Project/<repo>/issues/<n>{,/comments}`).
- **Read-Only Telemetry & Non-Interference:** **Don't** push files, sideload, run `UpdateAddonRepos`, mutate `Addons33.db`, or restart any live Kodi test device. **Do** inspect live test devices strictly read-only via `audit_onn_logs.py` (`HTTP GET /tail?offset=<N>` with `--host`/`KANSO_LOG_HOST`) or read-only `adb pull` / `dumpsys activity exit-info`. Local E2E fixes graduate to `FIXED_VERIFIED_LOCAL_E2E`, and advance to `PRODUCTION_CONFIRMED` only after passive read-only log verification post-update.
- **Workspace Bootstrap & Mechanical Guardrails:** **Do** run `python3 development.kanso/scripts/setup_workspace.py` so `<workspace-root>/AGENTS.md` and `<workspace-root>/.agents` (exposing shared skills in `development.kanso/.agents/skills/` and portable `PreToolUse`/`Stop` guard hooks in `development.kanso/.agents/hooks.json`) are wired from Git with zero machine-local profile config.
- **Documentation & Archival Split:** **Don't** bloat any `AGENTS.md` past `19,500 B` soft / `22,000 B` hard or duplicate README prose. **Do** keep cross-repo rules, docs, scripts, artwork, and shared skills in `development.kanso`, repo-specific internals in `<repo>/docs/`, and archive Kanso plans/walkthroughs under `development.kanso/plans/YYYY-MM-DD/<subproject>/` (indexed in [plans/INDEX.md](plans/INDEX.md)) using portable placeholders only (strip all IDE `file:///` links and re-run `verify_kanso_ecosystem.py` post-archive).

---

## 4. 100% GitHub-Native Multi-Channel Release Pipeline

See [docs/AUTOMATION.md](docs/AUTOMATION.md) for workflow internals.

- **Tag-Driven Publishing:** **Don't** mutate `kanso-project.github.io` manually or bypass GitHub Releases. **Do** publish via `v*` tags (`reusable-kodi-release.yml` -> GitHub Releases -> `repository_dispatch` `update`/`batch_update` -> `repository.kanso` `v2.0.0` incremental `--previous-dir prev_pages --prefer-gh-release` orphan Pages deploy to `https://kanso-project.github.io/` across `repo/`, `omega/` `.omega.N`, and `piers/` `.piers.N`; never `+`).
- **Orchestrator & Dependency Order:** **Don't** release `plugin.video.kanso` before updated companion add-ons or reuse published tags/versions. **Do** use `development.kanso/scripts/kanso_release.py` (dependency order, pre-flight gates, `main -> omega/piers` merges preserving channel-suffixed `<import>` pins, `[skip-repo-dispatch]` + single `batch_update`, Pages retry, live CDN verification) and increment `.omega.N+1`/`.piers.N+1` on every release.
- **Metadata Parity:** **Don't** edit bare `version="..."` globally or let `addon.xml` `<news>` exceed `1,500` characters. **Do** target `<addon\b[^>]*\bversion="[^"]+"` (`count=1`), trim older `<news>` entries into `changelog.txt`, keep `addon.xml`, `changelog.txt`/`CHANGELOG.md`, and `news.txt` (`=`/`-` dividers `<= 32` chars) synchronized, run `git -C repository.kanso submodule update --init` after pulling post-release, and keep `requirements-dev.txt` complete in repos calling `reusable-kodi-test.yml`.
- **GitHub Actions Security & Node 24 Parity:** **Don't** interpolate `${{ ... }}` directly in shell `run:` blocks or pin Node 20 action majors. **Do** pass expressions via step `env:`, write multiline outputs to `"$RUNNER_TEMP/..."` files rather than `$GITHUB_OUTPUT`, and keep workflows on Node 24-ready majors (`actions/cache@v5`, `actions/github-script@v8`).

---

## 5. Dual Kodi 21 (Omega) & Kodi 22 (Piers) Compatibility

- **`InfoTagVideo` & SWIG Safety:** **Don't** call deprecated `ListItem.setInfo()` or pass `None`/`'None'` to C++ SWIG setters. **Do** use `li.getVideoInfoTag()` typed setters, `hasattr`-guard Kodi 22+ setters (`setOriginalLanguage`, `setTagLine`, `setSeasonPlot`, `setAvailableFanart`, `setHdrType`) with `li.setProperty(...)` fallback, coerce args (`str(val or '')`, `int(val or 0)`), filter art via `clean_art_dict()`, and populate `li.setDateTime("YYYY-MM-DDTHH:MM:SS")` (`hasattr`-guarded).
- **Language & External Subtitles:** **Do** match audio/subtitles via `is_language_match()` (BCP 47 `ja`/`en` + ISO 639-2 `jpn`/`eng`, `latin-1` last). Strip BOM/whitespace to byte 0, validate cues, promote hour-less VTT, reject HTML/JSON stubs with origin fallback, write via `atomic_write_text(..., vfs_path='special://temp/...')`, use `os.listdir()` in `del_subs()`, use per-play `sub_tag` nonces, and skip `del_subs()` on Zero-Wait handoffs.
- **Python 3.11–3.14 & PEP 562 Lazy Dispatch:** **Don't** use PEP 594 removed stdlib modules, bare `print()`, or bare internal global lookups for lazy-only helpers inside `is_lazy_dispatch()` modules (module `__getattr__` only intercepts external attribute access). **Do** use `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` + `TLSVersion` bounds, cooperative `super().__init__()`, `None` sentinels instead of mutable defaults, `control.log()`, `globals().get(name)` + `importlib.import_module(...)` for lazy helpers, and keep `schedule_next_page_prefetch` a no-op.

---

## 6. Kodi C++ Settings Schema & Memory Safeguards

- **Defensive Accessors & String Ranges:** **Don't** read settings without pre-C++ coercion or allocate UI strings in `#31000–#31999` (skin-reserved). **Do** route reads/writes through `getBool`/`getInt`/`getStr`/`getNumber`/`*List` with `try...except Exception:`, guard module-load `xbmcaddon.Addon()` for ZIP-upgrade transients, keep UI strings in `#30000–#30999` (standalone module add-ons like `service.scraper.kanso` may use `#32000–#32999`), use `<level>4</level>` + `help=""` for internal settings, and maintain zero duplicate IDs.
- **Removed `<constraints><options>` Migration:** **Don't** rely solely on `getSetting(sid) == 'old'` after removing an obsolete option value (Kodi C++ rejects it and returns the default). **Do** inspect and atomically rewrite stale entries in raw `userdata/addon_data/<addon_id>/settings.xml`.
- **64 KB Window Property Ceiling & Modal Hygiene:** **Don't** write `> 65,536` UTF-8 bytes into `Window(10000)`/`BaseWindow`, call `closeAllDialogs()` inside `draw_items()`, or leak modal dialogs. **Do** divert large payloads to SQLite WAL `cache.db`, truncate `TextViewerXML` at line boundaries (`<= 60,000 B`), wrap `doModal()`/`.run()` in `try...finally: dlg.close(); del dlg`, mark modal menu items `isFolder=False, isPlayable=False`, and scale 32-bit `MemoryWatermarkGuard` (`900/2600 MB` on `<= 2.5 GB`; `1152/3400 MB` on `> 2.5 GB`).

---

## 7. SQLite Concurrency & GUI / AutoWidget Protocols

- **SQLite Locking & RO Pools:** **Don't** create `*.db.lock` files or close active connections from another thread. **Do** use `threading.RLock()` + `execute_write_with_retry()` (`10–150ms` jittered backoff), enforce `is_readonly=True` (`file:{abs_path}?mode=ro`, `uri=True`) for `info.db`/`mappings.db`, skip write PRAGMAs/WAL checkpoints on RO pools, partition pools by `(abs_path, is_readonly)`, clamp `mmap_size = 0` on low-RAM, and use refcounted deferred-close (`acquire_connection()`/`release_connection()`/`_close_or_defer()`).
- **WindowXML & AutoWidget-Pure Leaf Lists:** **Don't** handle Action `7`/`100`/double-click in `onAction()` when `onClick()` exists, call `list_control.reset()` for in-place updates, set `<defaultcontrol>` on dynamic-list dialogs, or inject `[Sort: ...]`/`[Filter: ...]` items into leaf anime listing directories (`By Year & Season`, Discover leaf lists — AutoWidget pulls every item). **Do** mutate `getListItem(idx)` + `removeItem()`, use `SORT_METHOD_UNSORTED` for `"Default"`, pin `Next Page` (`bottom`) / filters (`top`), and place `[Sort: ...]` controls on parent Discover/facet menus.

---

## 8. Responsive Abort Loops, Scrapers & HTTP Resilience

- **Abort Loops & BS4:** **Don't** sleep `> 500ms` or call `.select()`/`.select_one()` (zero-`soupsieve`). **Do** use `waitForAbort(seconds)`, abort retries when `waitForAbort()` is `True`, and use `.find()`/`.find_all()`.
- **Domain-Agnostic Scrapers & Live Verification:** **Don't** add proxy-only redundant scrapers, rotate mirrors on a clean `0`-result response, surface uncached items when `Scrape UnCached Sources` is off, or add domains based on homepage HTTP 200 alone. **Do** verify upstream (`https://github.com/Goldenfreddy0703/Otaku`), derive origins via `urlparse`, probe redirects with `Range: bytes=0-0`, verify actual search/episode/embed/HLS+subtitle endpoints live before committing to `domains.py`/`domains.json`, merge `show_pack` before one batched `torrentCacheCheck()`, invoke `expand_sequel_season_aliases()` in both `filter_sources()` and `sortSources()`, enforce Tier 0–3 relevance gating, hydrate `AdaptiveCircuitBreaker` across invokers, and prefer pure-Python `.torrent` bencode `info.files` parsing over native `libtorrent`.
- **HTTP Transport & Telemetry:** **Do** cast `float(timeout)`, join URLs via `join_url()`, test TCP 443 before 53, use `safe_json()`/`loads_json()`, pass `'returnOnlyCookies': False` to FlareSolverr, fail fast (`< 500ms`) on hard Cloudflare IP blocks with Turnstile cooldowns, retry HTTP 429 (`Retry-After` capped to `3s` with jitter), refresh OAuth with a `300s` buffer, and emit single-line `KANSO_METRIC` markers.

---

## 9. Hermetic Offline Testing & Verification Gates

See [docs/TESTING.md](docs/TESTING.md) for full test policy.

- **Offline & Warning-Clean:** **Don't** make live network calls in `pytest`/`unittest` or ignore `DeprecationWarning`/`ResourceWarning`. **Do** import `conftest` (offline socket guard + Kodi 21/22 SWIG mocks), enforce non-vacuous linter scanned-file floors, run `-W default`, and maintain `2:1` negative/edge-to-happy coverage on new code.
- **Parallel `pytest-xdist` Isolation:** **Don't** share mutable `Window(10000)` state across tests or mock `_init_cache_table` before `database.get()`. **Do** provide realistic `conftest.py` stubs, autouse cleanup of transient `kanso.*` window properties, 2-arg `getBool(k, default=False)` lambdas, and verify locally with `--workers 4` (`python3 scripts/verify_all.py --fail-below 95` in `plugin.video.kanso`).

---

## 10. Documentation Definition of Done (`doc-sync`)

Before closing any feature sprint, structural refactor, or release tag, run [`.agents/skills/doc-sync/SKILL.md`](.agents/skills/doc-sync/SKILL.md):
1. Run `python3 development.kanso/scripts/check_doc_triggers.py --repo <repo> --working-tree` and update affected `docs/`/`README.md` (or add `[no-doc-impact]` if none).
2. Distill repeatable new failure modes into paired **Don't / Do** rules in `<repo>/AGENTS.md` (`<= 18,500 B`, zero volatile patch versions).
3. Run `render_ecosystem_docs.py --check` (or `--write` if catalogs/channels changed) and pass `verify_kanso_ecosystem.py --repo <repo>`.

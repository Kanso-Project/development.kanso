# Implementation Plan: Issue `#3` — `[Refactor v1.1.0]` Rename Internal Legacy Python Symbols

> **GitHub Issue:** `Kanso-Project/plugin.video.kanso#3`
> **Target Release:** `v1.1.0.omega.1` & `v1.1.0.piers.1` (minor bump per Issue `#3` title `[Refactor v1.1.0]`)
> **Scope:** Strictly inside `/mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso` (all companion repos already verified 0 legacy symbol dependencies).

---

## 1. Rename Matrix & Backward-Compatible Migration Shims

### A. Modules & Classes (Issue `#3` Core)
| Legacy Path / Symbol | Canonical v1.1.0 Path / Symbol | Backward-Compatible Shim |
|---|---|---|
| `resources/lib/OtakuBrowser.py` (`OtakuBrowser`, `process_otaku_view`, `base_otaku_view`) | `resources/lib/KansoBrowser.py` (`KansoBrowser`, `process_kanso_view`, `base_kanso_view`) | Keep thin `resources/lib/OtakuBrowser.py` re-exporting `KansoBrowser as OtakuBrowser`; keep `process_otaku_view = process_kanso_view` and `base_otaku_view = base_kanso_view` class aliases (and in `MalBrowser.py`, add `process_kanso_view = process_mal_view` while preserving `process_otaku_view`). |
| `resources/lib/indexers/otaku.py` (`OtakuAPI`) | `resources/lib/indexers/kanso.py` (`KansoAPI`) + fix user-visible toast `control.notify("Kanso", ...)` (was `"Otaku"`!) | Keep thin `resources/lib/indexers/otaku.py` re-exporting `KansoAPI as OtakuAPI`. |
| `resources/lib/indexers/otaku_next_up.py` (`Otaku_Next_Up_API`) | `resources/lib/indexers/kanso_next_up.py` (`KansoNextUpAPI`) | Keep thin `resources/lib/indexers/otaku_next_up.py` re-exporting `KansoNextUpAPI as Otaku_Next_Up_API`. |

Update all internal call sites (`MetaBrowser.py`, `routes/playback.py`, `windows/anichart.py`) to import directly from `KansoBrowser`, `indexers.kanso`, and `indexers.kanso_next_up`.

### B. Settings Values: `browser.api` & `meta.api` (`'otaku'` → `'kanso'`)
- **[resources/settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml)**:
  - `browser.api`: `<default>kanso</default>`, `<option label="Kanso">kanso</option>`, update all 4 `<condition operator="is" setting="browser.api">kanso</condition>` dependencies.
  - `meta.api`: `<option label="Kanso">kanso</option>` (fixes the user-visible lowercase `"otaku"` label too!).
- **Automatic Live-User Upgrade Migration (Zero Breakage for Existing `v1.0.x` Installs like `10.13.0.16`):**
  - Add `migrate_legacy_api_settings()` called inside `control.init_session()` (once per session via Window(10000) guard) and inside `SyncDatabase._migrate_database()`: if `browser.api == 'otaku'`, rewrite it to `'kanso'`; if `meta.api == 'otaku'`, rewrite it to `'kanso'`. That guarantees Kodi's `<condition operator="is" setting="browser.api">kanso</condition>` dependency rules work immediately on upgrade!
  - In `MetaBrowser.py`, `Main.py`, and `routes/search.py`: accept both `'kanso'` (canonical) and `'otaku'` (legacy fallback) in `_MAL_KANSO_APIS = frozenset(('mal', 'kanso', 'otaku'))`, `_get_browser()`, and `_fetch_episodes_for_provider()` (`default_order = ('simkl', 'anizip', 'jikanmoe', 'anidb', 'kitsu', 'kanso')`).

### C. SQLite Schema: `activities.otaku_version` → `activities.kanso_version`
- **[resources/lib/ui/database_sync.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/database_sync.py)**:
  - Fresh DB creation (`_build_activities()`): `CREATE TABLE IF NOT EXISTS activities (sync_id INTEGER PRIMARY KEY, kanso_version TEXT NOT NULL)`.
  - Idempotent zero-data-loss migration in `_ensure_column_migrations()` (and before reading `activities`): inspect `PRAGMA table_info(activities)`; if `otaku_version` exists and `kanso_version` does not, execute `ALTER TABLE activities RENAME COLUMN otaku_version TO kanso_version` (with safe `ADD COLUMN` + `UPDATE` fallback for older SQLite builds).
  - `set_base_activites()` and `_migrate_database()` write `kanso_version`; `check_database_version()` checks `self.activites.get('kanso_version') or self.activites.get('otaku_version')`.

### D. Settings Backup Schema: `otaku_backup_version` → `kanso_backup_version`
- **[resources/lib/ui/settings_manager.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/settings_manager.py)**:
  - `export_settings()` writes `'kanso_backup_version': 2` (and drops legacy `'otaku_backup_version'`).
  - `import_settings()` seamlessly accepts both `'kanso_backup_version'` and legacy `'otaku_backup_version'` backup JSONs, and automatically normalizes legacy `'browser.api': 'otaku'` / `'meta.api': 'otaku'` values to `'kanso'` on restore!

### E. Internal Constants, Private Aliases, Cache Keys & User-Visible Headers
- **[control.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/control.py)**:
  - Rename `OTAKU_FANART` → `KANSO_FANART`, `OTAKU_LOGO_PATH` → `KANSO_LOGO_PATH`, `OTAKU_LOGO2_PATH` → `KANSO_LOGO2_PATH`, `OTAKU_LOGO3_PATH` → `KANSO_LOGO3_PATH`, `OTAKU_ICONS_PATH` → `KANSO_ICONS_PATH`, `OTAKU_GENRE_PATH` → `KANSO_GENRE_PATH`, `OTAKU_STUDIOS_PATH` → `KANSO_STUDIOS_PATH` — keeping `OTAKU_* = KANSO_*` compatibility aliases in `control.py` and migrating all internal callers (`AniListBrowser.py`, `MalBrowser.py`, `indexers/__init__.py`, `kodi_dialogs.py`, `listitem_builder.py`, `utils.py`, `anichart_window.py`, `base_window.py`, `series_profile.py`) to `control.KANSO_*`.
  - Rename private imports `_otaku_metrics`, `_otaku_safe_json`, `_otaku_settings`, `_otaku_sync`, `_otaku_vfs` → `_kanso_*` in `control.py` and `client.py`.
- **[kodi_video_db.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/kodi_video_db.py)**: Rename `OTAKU_BOOKMARK_THUMB_PATTERNS` → `KANSO_BOOKMARK_THUMB_PATTERNS` (keep legacy alias).
- **[player.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/player.py)**: Rename `_ensure_otaku_playlist` → `_ensure_kanso_playlist` (keep `_ensure_otaku_playlist = _ensure_kanso_playlist` alias).
- **[db/jobs.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/db/jobs.py)** & **[Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py)**: Rename ephemeral cache keys `otaku_pb_failover_*` → `kanso_pb_failover_*` and `otaku_reviews_*` → `kanso_reviews_*`.
- **[db/telemetry.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/db/telemetry.py)**: Fix user-visible diagnostic report titles (`"OTAKU DATABASE & STORAGE TELEMETRY REPORT"` → `"KANSO DATABASE & STORAGE TELEMETRY REPORT"`, `"Total Otaku Database Footprint"` → `"Total Kanso Database Footprint"`, `"OTAKU SCRAPER HEALTH & LATENCY DASHBOARD"` → `"KANSO SCRAPER HEALTH & LATENCY DASHBOARD"`).
- **[scripts/audit_function_coverage.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/scripts/audit_function_coverage.py)** & **[scripts/audit_branch_coverage.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/scripts/audit_branch_coverage.py)**: Update report banner titles from `OTAKU-RPDEV` → `KANSO`.
- **Module docstrings** in `ui/{client,colors,database,listitem_builder,part_filter,playback_monitor,scrobble_dispatcher,system_info,chapter_extractor}.py`, `pages/torrent_base.py`, and `subtitles/{__init__,meta}.py`: update stale `"Otaku"` header descriptions to `"Kanso"`.

---

## 2. Explicitly Untouched (Third-Party Registered API Identifiers)
To prevent upstream API rejections, we intentionally **do NOT alter**:
- `resources/lib/ui/db/mappings.py`: AniDB registered `client_id: 'otakukodi'`
- `resources/lib/debrid/{all_debrid,debrid_link,torbox}.py`: Debrid API app/agent identifiers (`'Otaku'`)
- `resources/lib/subtitles/services/opensubtitles.py`: OpenSubtitles REST API v1 `USER_AGENT` paired with `DEFAULT_API_KEY`
- `resources/lib/ui/embed_extractor.py`: external host domain `"https://gotaku1.com/"`
- Upstream provenance comments referencing `Goldenfreddy0703/Otaku`

---

## 3. Verification & Release Plan
1. **New Dedicated Unit Test Suite** (`tests/unit/test_issue3_kanso_symbol_migration.py`):
   - Verify canonical imports (`KansoBrowser`, `indexers.kanso.KansoAPI`, `indexers.kanso_next_up.KansoNextUpAPI`, `control.KANSO_*`, `KANSO_BOOKMARK_THUMB_PATTERNS`, `WatchlistPlayer._ensure_kanso_playlist`).
   - Verify **all backward-compatible shims** (`OtakuBrowser is KansoBrowser`, `indexers.otaku.OtakuAPI is KansoAPI`, `indexers.otaku_next_up.Otaku_Next_Up_API is KansoNextUpAPI`, `control.OTAKU_* == control.KANSO_*`).
   - Verify **live DB migration** from a pre-existing SQLite `activities(sync_id, otaku_version)` table to `activities(sync_id, kanso_version)` with zero data loss and idempotent re-runs.
   - Verify **live settings migration** (`browser.api='otaku'` & `meta.api='otaku'` auto-migrate to `'kanso'`, and legacy `'otaku'` still resolves in `MetaBrowser` / `Main` / `search`).
   - Verify **settings backup round-trip** (`export_settings` emits `'kanso_backup_version': 2`, and `import_settings` restores legacy `'otaku_backup_version'` files while normalizing `'browser.api': 'otaku'` / `'meta.api': 'otaku'` → `'kanso'`).
2. **Update Existing Tests** referencing renamed defaults (`browser.api='kanso'`, `meta.api='kanso'`, `kanso_version`, `kanso_backup_version`, `KANSO DATABASE`, etc.) so all suites test canonical symbols while keeping shim coverage at **100.0% module + 100.0% function coverage**.
3. **Run Full Gates:**
   - `python3 scripts/verify_all.py --fail-below 95`
   - `python3 scripts/e2e_v630_suite.py`
   - `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py`
   - `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_rebrand.py`
4. **Release & Close Issue `#3`:**
   - Commit & push `plugin.video.kanso` `main` (with `Closes #3` in commit message or explicit issue comment + close upon live verification).
   - Release **`v1.1.0.omega.1`** and **`v1.1.0.piers.1`** (`addon.xml`, `news.txt`, `changelog.txt`, tags `--no-sign`).
   - Watch CI + Release + `repository.kanso` + `kanso-project.github.io` workflows to completion and verify live SHA-256 manifests serve `1.1.0.omega.1` & `1.1.0.piers.1`.
   - Close Issue `#3` with release links & verification summary, and archive plan + walkthrough in private `Kanso-Project/development.kanso/plans/2026-12-06/plugin.video.kanso/`.

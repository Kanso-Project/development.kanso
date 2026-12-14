# Implementation Plan — Database `v2.9`: Seasonal Freshness, SQLite `api_cache.db`, Slim `anime_metadata.db` & Smart `service.kanso` Sync

## Goal Description

Upgrade the Kanso anime database pipeline (`Kanso-Project/database.anime.kanso`, schema `v2.9`) and client sync engine (`Kanso-Project/service.kanso`) to eliminate seasonal metadata rot, protect harvested API caches from GitHub Actions' 7-day eviction limit, cut `anime_metadata.db` size and Android TV flash writes by ~56–65%, and stop daily API churn against known dead IDs:

1. **Seasonal Freshness (`UPDATED_AT_DESC` + TTL Refresh):** Add a daily 1-request AniList `sort: [UPDATED_AT_DESC]` sweep (250 recently updated anime) plus 7-day rolling TTL refreshes for cached `ONGOING`/`UPCOMING` shows across AniList, MAL/Jikan, and Kitsu.
2. **SQLite `api_cache.db` + Durable `cache-snapshot` Backup:** Replace `120,937` flat `.cache/*.json` files with a single indexed SQLite `api_cache.db` (auto-migrating existing flat JSONs once on first run), cached as `.cache-pack/api_cache.db.zst` in GitHub Actions Cache and mirrored weekly (and on `full_seed`) to a rolling `--prerelease` GitHub Release tag `cache-snapshot`.
3. **Slim `anime_metadata.db` + Smart `service.kanso` Sync:** Drop `~25.5 MB` of unused/duplicated structures from `anime_metadata.db` (`provenance_json`, `anime_aliases`, `metadata_fts`, `franchise_links`, `filler_ranges`), emit deterministic `content_sha256` hashes in `manifest.json`, and upgrade `service.kanso` with a local `manifest.json` SHA-256 short-circuit plus split daily (`mappings.db`) / weekly (`anime_metadata.db`) sync cadence.
4. **Negative-Cache Kitsu & AniList Misses:** Cache confirmed HTTP-200 missing IDs (`9,536` dead Kitsu IDs and `269` deleted/private AniList IDs) with a 30-day TTL (`status='MISS'`) so daily runs stop re-querying dead IDs.

```mermaid
flowchart TD
    A["Restore .cache-pack/api_cache.db.zst<br/>1. Actions Cache (fast)<br/>2. Release 'cache-snapshot' (durable)<br/>3. Legacy flat tar.zst (1-time migrate)"] --> B["harvest_services.py<br/>SQLite ApiCache (.cache/api_cache.db)"]
    B --> B1["AniList UPDATED_AT_DESC (250 recent)<br/>+ 7d ONGOING/UPCOMING TTL<br/>+ 30d MISS negative cache"]
    B --> B2["Kitsu & MAL/Jikan<br/>7d ONGOING/UPCOMING TTL<br/>+ 30d Kitsu MISS negative cache"]
    B1 & B2 --> C["correlate_mappings.py (v2.9)<br/>Deterministic content_sha256<br/>Slim anime_metadata.db (~19 MB / ~5 MB xz)"]
    C --> D["Save api_cache.db.zst<br/>Actions Cache (daily)<br/>+ Release 'cache-snapshot' (weekly/full_seed)"]
    C --> E["Publish 'latest' + dated snapshot"]
    E --> F["service.kanso on Kodi<br/>1. Fetch manifest.json (2.2 KB)<br/>2. Local content_sha256 short-circuit<br/>3. mappings.db daily / anime_metadata.db weekly"]
```

---

## User Review Required

> [!IMPORTANT]
> **Schema & Backward Compatibility (`anime_metadata.db` `v2.9`):**
> Keeping the `external_ids` table (`2.61 MB` raw / `~0.5 MB` xz) inside `anime_metadata.db` preserves **100% backward compatibility** with existing `plugin.video.kanso` `v1.3.13` installs (`get_mappings`, `get_unique_ids_batch`, `get_offline_anime_metadata` fallback paths) while dropping `provenance_json` (`~5.5 MB`), `anime_aliases` + 3 indexes (`15.41 MB`), `metadata_fts` (`3.53 MB`), `franchise_links` (`0.66 MB`), and `filler_ranges` (`0.05 MB`) still eliminates **`~25.5 MB` raw (`~56%`)** and **`~6.5–7.0 MB` `.xz`**.

> [!NOTE]
> **Durable Backup Tag (`cache-snapshot`):**
> `update-mappings.yml` will create/update a rolling `--prerelease` GitHub Release tagged `cache-snapshot` on `Kanso-Project/database.anime.kanso` holding `api_cache.db.zst` (~35–42 MB). Because it is marked `--prerelease` and does not match `^v[0-9]{4}\.[0-9]{2}\.[0-9]{2}$`, it will not overwrite `latest` or affect `README.md` snapshot metrics.

---

## Open Questions

1. **`external_ids` in `anime_metadata.db`:** Confirm keeping `external_ids` (`2.61 MB` raw / `~0.5 MB` xz) for full backward compatibility with existing `plugin.video.kanso` installs (recommended), or drop it too and update `plugin.video.kanso` fallback lookups?
2. **`cache-snapshot` prerelease backup:** Confirm storing `api_cache.db.zst` on a rolling `--prerelease` tag `cache-snapshot` inside `Kanso-Project/database.anime.kanso` (recommended)?
3. **Release rollout:** Should we implement, verify, push `main`, run the live `database.anime.kanso` migration build, AND roll `service.kanso` `v1.1.4` + `plugin.video.kanso` `v1.3.14` (keeping `plugin.video.kanso`'s `<import addon="service.kanso"/>` lockstep) via `kanso_release.py` in one pass, or stop after pushing `main` + verifying `database.anime.kanso` `v2.9`?

---

## Proposed Changes

### Component 1 — `Kanso-Project/database.anime.kanso`

#### [MODIFY] [build_mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/build_mappings.py)
- Bump `SCHEMA_VERSION = "2.9"`.
- Upgrade `ApiCache` (`lines 479–516`) from per-key `.json` files to a single thread-safe SQLite database at `<cache_dir>/api_cache.db`:
  - Schema:
    ```sql
    CREATE TABLE IF NOT EXISTS api_cache (
        namespace TEXT NOT NULL,
        cache_key TEXT NOT NULL,
        fetched_at REAL NOT NULL,
        status TEXT,
        payload_json TEXT NOT NULL,
        PRIMARY KEY (namespace, cache_key)
    );
    CREATE INDEX IF NOT EXISTS idx_api_cache_ns_status
        ON api_cache (namespace, status, fetched_at);
    ```
  - Preserve existing `get(namespace, key, max_age_seconds=7*86400)` and `set(namespace, key, data, status=None)` signatures (also supporting legacy flat JSON read fallback if an unmigrated file exists).
  - Add batch/query methods:
    - `iter_namespace(namespace)` → yields `(cache_key, data, fetched_at, status)` (replaces all `glob.glob(.../*.json)` directory scans).
    - `get_stale_keys(namespace, statuses, max_age_seconds)` → SQL query returning keys where `status IN (...) AND fetched_at < now - max_age_seconds`.
    - `set_many(rows)` → bulk transactional upsert (`(namespace, key, data, status, fetched_at)`).
    - `migrate_flat_json_dir(remove_migrated=True)` → imports all legacy `<ns>__<key>.json` files in `cache_dir` into `api_cache.db` in one transaction, inferring normalized `status` (`ONGOING`/`UPCOMING`/`FINISHED`/`MISS`) from AniList/Jikan/Kitsu payloads, and unlinks migrated `.json` files.
    - `close()` + `atexit` cleanup so `VACUUM`/clean journal close leaves a single portable `.db` file.

---

#### [MODIFY] [harvest_services.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/harvest_services.py)
- Run `bm.ApiCache(args.cache_dir).migrate_flat_json_dir()` once at startup if legacy flat JSON files exist.
- Replace all 9 `glob.glob(os.path.join(cache_dir, "<ns>__*.json"))` loops (`anilist`, `simkl`, `trakt`, `trakt_slug`, `anizip`, `afl`, `jikan`, `kitsu`) with `cache.iter_namespace(...)`.
- **AniList (`harvest_anilist_catalog()`):**
  - Return `(items, rem, ok)` from `_fetch_anilist_5page_batch()`.
  - Add `_fetch_anilist_recent_updates_batch(pages=5)` executing a single 5-page GraphQL query (`Page(page: 1..5, perPage: 50) { media(type: ANIME, sort: [UPDATED_AT_DESC]) { ... } }`) at the start of every run (250 recently updated anime in 1 HTTP call, upserted into `media_by_alid`, `anilist_by_id`, and `anilist` with normalized `status`).
  - Add 7-day TTL refresh queue for cached `ONGOING`/`UPCOMING` AniList records via `cache.get_stale_keys("anilist_by_id", ("ONGOING", "UPCOMING"), 7 * 86400)` (merged into `batches_250` after truly unfetched IDs, bounded by `max_http_batches`).
  - **Negative-cache `id_in` misses:** When `ok` is `True`, for any requested `alid` absent from `fetched_items`, store `cache.set("anilist_by_id", alid, {}, status="MISS")` and skip `cache.get("anilist_by_id", alid, max_age_seconds=30 * 86400) == {}` when building `unfetched_alids`.
- **Kitsu (`harvest_kitsu_catalog()`):**
  - Return `(items, inc_map, ok)` from `_fetch_kitsu_20_batch()`.
  - **Negative-cache misses:** When `ok` is `True`, for every requested `kid` in a 20-ID chunk not returned in `items`, store `cache.set("kitsu", kid, {}, status="MISS")`, and skip cached 30-day misses when building `to_fetch`.
  - **7-day `ONGOING`/`UPCOMING` refresh:** Append `cache.get_stale_keys("kitsu", ("ONGOING", "UPCOMING"), 7 * 86400)` to `priority_kitsu_ids` (re-fetched alongside unfetched IDs within `max_http_batches`).
  - Store normalized `status` (`ONGOING`/`UPCOMING`/`FINISHED`) on every `cache.set("kitsu", kid, rec_obj, status=...)`.
- **MAL / Jikan (`harvest_mal_catalog()`):**
  - Store normalized `status` on every `cache.set("jikan", mid, d, status=...)` (`MISS` when `d == {}`).
  - Append stale `ONGOING`/`UPCOMING` MAL-only entries (`cache.get_stale_keys("jikan", ("ONGOING", "UPCOMING"), 7 * 86400)`) after truly unfetched entries (priority tier 2, bounded by `max_items` and `budget_seconds`).

---

#### [MODIFY] [correlate_mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/correlate_mappings.py)
- **Slim `_write_correlated_metadata_db()` (`lines 1330–1551`):**
  - Drop unused `provenance_json` column from `anime_metadata` (provenance stays in-memory for `correlation_report.json` stats).
  - Drop duplicated tables and indexes from `anime_metadata.db`: `anime_aliases` (plus `idx_meta_aliases_norm`, `idx_meta_aliases_mal`), `franchise_links`, `filler_ranges`, and `metadata_fts`.
  - Keep `anime_metadata`, `external_ids` (+ indexes), `build_meta`, and `idx_meta_year_season` for 100% backward compatibility with all existing `plugin.video.kanso` versions.
- **Deterministic Logical `content_sha256`:**
  - Compute `mappings_content_sha256` (over sorted `anime`, `tvdb_rules`, `anime_aliases`, `franchise_links`, `schedule_ids`, `filler_ranges` tuples) and `metadata_content_sha256` (over sorted `anime_metadata`, `external_ids` tuples — excluding volatile `built_at_utc`!).
  - Store `content_sha256` in `build_meta` of both DBs AND in `manifest.json` under `files.raw.content_sha256` and `files.metadata_raw.content_sha256`.
  - Accept optional `--previous-manifest` so if `metadata_content_sha256` matches the prior release, `built_at_utc` is preserved from the prior release (keeping `anime_metadata.db` binary-stable when zero metadata rows changed!).
- Pass `--cache-dir` into `correlate_mappings.py` (instead of hardcoded `bm.ApiCache(".cache")`) so `hydrate_and_map_filler_ranges()` reads from the SQLite `api_cache.db`.

---

#### [MODIFY] [validate_mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/validate_mappings.py)
- Update `validate_metadata_database()` to verify:
  - `anime_metadata`, `external_ids`, `build_meta` exist and pass integrity + coverage + zero-HTML checks.
  - Dropped bloat objects (`anime_aliases`, `metadata_fts`, `franchise_links`, `filler_ranges` tables and `provenance_json` column) are **absent** from `anime_metadata.db`.
  - `content_sha256` is present (64-char hex) in both `build_meta` and `manifest.json`.

---

#### [MODIFY] [.github/workflows/update-mappings.yml](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/.github/workflows/update-mappings.yml)
- Replace flat `.cache-pack/cache.tar.zst` logic with SQLite `.cache-pack/api_cache.db.zst`:
  1. **Restore 1 (Fast):** `actions/cache/restore@v6` on `path: .cache-pack/api_cache.db.zst`, key `kanso-api-cache-v2-${{ github.run_id }}`, restore-keys `kanso-api-cache-v2-`.
  2. **Restore 2 (Durable fallback):** If `.cache-pack/api_cache.db.zst` is absent, download `api_cache.db.zst` from rolling `cache-snapshot` release (`gh release download cache-snapshot -p api_cache.db.zst -D .cache-pack || true`).
  3. **Restore 3 (One-time migration fallback):** If `.cache-pack/api_cache.db.zst` is STILL absent, restore legacy `kanso-mappings-pack-` (`cache.tar.zst`), unpack flat `.cache/*.json`, and let `harvest_services.py` migrate all `120,937` JSON files into `.cache/api_cache.db` automatically.
  4. **Fetch previous `manifest.json`:** Download `manifest.json` alongside `anime_mappings.db` into `.seed/` and pass `--previous-manifest .seed/manifest.json` to `correlate_mappings.py`.
  5. **Save (Every run, `if: always()`):** Compress `.cache/api_cache.db` → `.cache-pack/api_cache.db.zst` (`zstd -9 -f`) and upload via `actions/cache/save@v6`.
  6. **Durable `cache-snapshot` Mirror:** Upload `.cache-pack/api_cache.db.zst` to rolling `--prerelease` tag `cache-snapshot` when `full_seed=true`, on Sundays (`date -u +%u == 7`), or if `cache-snapshot` release does not yet exist.

---

#### [MODIFY] [test_mappings_pipeline.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/tests/test_mappings_pipeline.py)
- Update `SCHEMA_VERSION` assertion (`"2.9"`).
- Add hermetic unit tests covering:
  - `ApiCache` SQLite persistence, `migrate_flat_json_dir()`, `iter_namespace()`, and `get_stale_keys()` for `ONGOING`/`UPCOMING` TTLs.
  - AniList `UPDATED_AT_DESC` delta sweep + `id_in` 30-day negative caching.
  - Kitsu 30-day negative caching + `ONGOING`/`UPCOMING` refresh.
  - Slim `anime_metadata.db` schema check (verifying `provenance_json`, `anime_aliases`, `metadata_fts`, `franchise_links`, `filler_ranges` are absent while `anime_metadata` + `external_ids` + deterministic `content_sha256` are present and stable across identical rebuilds).

---

### Component 2 — `Kanso-Project/service.kanso`

#### [MODIFY] [sync.py](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso/resources/lib/kanso_service/sync.py)
- **Manifest helper upgrade (`_fetch_mappings_manifest_info(file_key='raw')`):**
  - Parse `manifest.json` once per sync call (returning `(raw_sha256, content_sha256)` — keeping `_fetch_mappings_manifest_sha256()` intact as a thin wrapper for backward compatibility with existing tests/mocks!).
- **Local SHA-256 / Content-SHA Short-Circuit:**
  - Add small sidecar helpers `_read_sidecar(path)` / `_write_sidecar(path, value)`.
  - In `update_mappings_db()` (when `url is None`): if `os.path.exists(dest_path)` and `manifest_token` (`content_sha256` or `raw_sha256`) matches `mappings.db.sha256` sidecar (and `verify_sqlite_integrity` passes or DB exists), log `"### Mappings already up to date (manifest SHA match)"` and return `True` with **zero `.xz` download and zero flash writes**! On successful atomic swap, persist `manifest_token or actual_sha` to `mappings.db.sha256`.
  - Apply the identical short-circuit + `anime_metadata.db.sha256` sidecar in `update_metadata_db()`.
- **Split Daily (`mappings.db`) / Weekly (`anime_metadata.db`) Sync Cadence:**
  - Update `_maybe_sync_daily_mappings(interval_s=86_400, metadata_interval_s=7 * 86_400)`:
    - Always check `mappings.db` when `interval_s` (`24h`) has elapsed.
    - Check `anime_metadata.db` ONLY when `not os.path.exists(metadata_db)` OR `anime_metadata.db.last_sync` sidecar is missing / older than `metadata_interval_s` (`7 days`).
    - Write `anime_metadata.db.last_sync` upon successful `update_metadata_db()`.
    - Only stamp `update.time.30` when `ok_map and ok_meta` (preserving automatic failure-retry semantics and keeping existing unit tests green).

#### [MODIFY] [test_service_kanso.py](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso/tests/test_service_kanso.py)
- Add unit tests verifying:
  - Local manifest `content_sha256`/`sha256` short-circuits both `update_mappings_db()` and `update_metadata_db()` with **0 `.xz` HTTP requests** and **0 disk writes**.
  - `_maybe_sync_daily_mappings()` syncs `anime_metadata.db` on fresh install, skips it when `anime_metadata.db.last_sync` is `< 7 days` old (still syncing `mappings.db` daily), and re-syncs it once `> 7 days` old.

---

### Component 3 — `Kanso-Project/plugin.video.kanso` (Compatibility Check + Optional Lockstep Release)

#### [VERIFY] [mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/db/mappings.py) & [test_metadata_db_integration.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_metadata_db_integration.py)
- Verify `get_metadata_db_info()`, `get_offline_anime_metadata()`, `enrich_kodi_items_from_metadata_db()`, and `search_mappings_fts()` work identically against the slim `v2.9` `anime_metadata.db` (no `anime_aliases`, no `metadata_fts`, no `provenance_json`, `external_ids` preserved).
- Add a test case in `tests/unit/test_database_audit_fixes_and_fallbacks.py` exercising `v2.9` slim `anime_metadata.db` directly.
- If releasing `service.kanso` `v1.1.4` to `omega`/`piers`, roll `plugin.video.kanso` `v1.3.14` in the same `kanso_release.py` batch so `<import addon="service.kanso"/>` lockstep passes `suite_cr.py` cleanly.

---

## Verification Plan

### Automated Tests
1. **`database.anime.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/database.anime.kanso
   ruff check --select E9,F63,F7,F82,F811,F405,F541 scripts tests
   python3 -m compileall -q scripts tests
   python3 -c "import yaml; yaml.safe_load(open('.github/workflows/update-mappings.yml'))"
   python3 -W default -m unittest discover -s tests -p "test_*.py" -v
   ```
2. **`service.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/service.kanso
   ruff check --select E9,F63,F7,F82,F811,F405,F541 .
   python3 -m compileall -q .
   python3 -W error::ResourceWarning -m pytest -v tests
   ```
3. **`plugin.video.kanso` + Full Ecosystem Gate:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso
   python3 scripts/verify_all.py --fail-below 95 --workers 4
   python3 scripts/e2e_v630_suite.py
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
   ```

### Live Pipeline & Release Verification
1. Push `database.anime.kanso` `main` and monitor `Update & Publish Kanso Anime Mappings DB` to completion:
   - Confirm one-time migration of `120,937+` flat `.json` files into `.cache/api_cache.db` and clean upload of `.cache-pack/api_cache.db.zst` to both Actions Cache (`kanso-api-cache-v2-*`) and `--prerelease` tag `cache-snapshot`.
   - Confirm AniList `UPDATED_AT_DESC` sweep ran, Kitsu/AniList dead IDs were negatively cached, and `anime_metadata.db` shrank from `45.75 MB` (`12.00 MB` xz) to `~19–20 MB` (`~5.0–5.5 MB` xz) with zero bloat tables and valid `content_sha256` in `manifest.json`.
2. Run one follow-up daily-mode `workflow_dispatch` to prove `kanso-api-cache-v2-*` restores cleanly, skips legacy migration, queries `0` dead Kitsu/AniList IDs, and finishes in ~2–3 minutes.
3. If approved for release rollout, execute `kanso_release.py service.kanso plugin.video.kanso --bump patch` and verify `kanso_status.py --cdn` reports 100% parity across `omega` and `piers`.

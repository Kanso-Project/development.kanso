# Implementation Plan — `database.anime.kanso` & Kanso Ecosystem Database Fixes, API Fallbacks, and UX Wins

## Goal Description

Resolve all data-correlation defects (`D-1`..`D-4`), critical/high codebase database bugs (`K-1`..`K-7`), and underutilized-data UX gaps identified in [audit_database_and_kanso_usage.md](file:///home/user/.gemini/antigravity-cli/brain/768860b8-0189-4c6b-b3bc-197c56cff6eb/audit_database_and_kanso_usage.md) across all 5 repositories (`database.anime.kanso`, `service.kanso`, `service.scraper.kanso`, `metadata.anime.kanso`, `plugin.video.kanso`), while enforcing a strict **offline-first with automatic live API fallback** contract whenever `mappings.db` / `anime_metadata.db` is absent or missing an entry (such as newly announced or airing shows).

```mermaid
flowchart LR
    subgraph DB["1. database.anime.kanso (Data Source)"]
        D1["D-1: Purge phantom mal_ids\nD-2: Live Trakt/Simkl delta\nD-3: tvdb_rules MOVIE policy\nD-4: dub_status/HTML/pics/v2.8"]
    end
    subgraph SYNC["2. service.kanso (Sync Leaf)"]
        K5["K-5: Streaming .xz to disk\nrequired_tables=('anime',)\nSeparate metadata retry"]
    end
    subgraph SCRAPER["3. service.scraper.kanso"]
        K2["K-2: FROM anime (not mappings)\nImplement resolve_anime_ids()\nDB -> AniZip/AniList fallback"]
    end
    subgraph META["4. metadata.anime.kanso"]
        K3["K-3: Read profile_dir/shared DB\n.xz+SHA256+quick_check sync\nDB -> AniZip/Filler fallback"]
    end
    subgraph PLUGIN["5. plugin.video.kanso (Flagship)"]
        K1["K-1: anime_fts.rowid fix\nK-4: ORDER BY + schema cache + batch\nK-6/K-7: mal_picture + MUSIC fmt\nUX-1..4: Watch Order, Batch Enrich,\nSort Parity, Guaranteed API Fallbacks"]
    end
    DB --> SYNC --> PLUGIN
    DB --> SCRAPER --> PLUGIN
    DB --> META
```

---

## User Review Required

> [!IMPORTANT]
> **GitHub Actions Secret for Live Trakt Harvesting (`D-2`):**
> `Kanso-Project/database.anime.kanso` currently logs an empty `TRAKT_CLIENT_ID` in CI. Code changes in `harvest_services.py` will add bounded live Trakt/Simkl delta harvesting when credentials are present, but to activate daily live Trakt updates in GitHub Actions you will need to add `TRAKT_CLIENT_ID` under `Kanso-Project/database.anime.kanso` → Settings → Secrets and variables → Actions (no secrets will be committed in code).

> [!NOTE]
> **Release Packaging Order:** Because `plugin.video.kanso` depends on `service.kanso` and `service.scraper.kanso`, all code changes will be implemented and verified locally in bottom-up dependency order first (`database.anime.kanso` → `service.kanso` → `service.scraper.kanso` → `metadata.anime.kanso` → `plugin.video.kanso`), and committed/released only after your explicit approval (using `development.kanso/scripts/kanso_release.py` for addon releases).

---

## Open Questions

> [!IMPORTANT]
> Please confirm your preference on these 3 design choices before implementation (recommended options listed first):
>
> 1. **`D-3` — `1,532` `MOVIE` Season-0 rows in `tvdb_rules` (where `anime.thetvdb_id` is intentionally `NULL`):**
>    - **Option A (Recommended — Keep Movie Season-0 Rules, Prune Only the 13 Non-Movie Orphans):** Retain `MOVIE` Season-0 rules in `tvdb_rules` (useful when a movie lives in a parent TV series' Season 0 pack on TVDB/Nyaa) while pruning the `13` non-movie rules (`10` SPECIAL, `2` OVA, `1` TV) whose `anime.thetvdb_id` is `NULL`, and explicitly documenting this distinction in `validate_mappings.py`.
>    - **Option B (Strict Parity):** Prune all `1,545` `tvdb_rules` rows where `anime.thetvdb_id IS NULL` so `tvdb_rules` only references entries with a populated `anime.thetvdb_id`.
>
> 2. **`UX-1` — `WATCH_ORDER` (`Main.py:438`) Execution Strategy:**
>    - **Option A (Recommended — Live Chiaki Accelerated by `anime_metadata.db` + `get_franchise_watch_order()` Offline Fallback):** Keep live Chiaki primary so movies/OVAs/specials stay included, hydrate Chiaki's MAL IDs from `anime_metadata.db` first (falling back to MAL/AniList API only for IDs missing from DB, removing the slow `control.sleep(1000)` per 3 items), and when Chiaki fails/is offline, fall back to chronological `database.get_franchise_watch_order(mal_id)` → `database.get_franchise_entries(mal_id)`.
>    - **Option B (Offline `get_franchise_watch_order()` First, Chiaki Fallback):** Serve `get_franchise_watch_order(mal_id)` immediately in `<2ms` whenever `len >= 2`, falling back to Chiaki only when `< 2` entries exist in DB.
>
> 3. **Release Scope After Local Verification:**
>    - **Option A (Recommended):** Implement and verify all 5 repos locally first, then stop for your approval before committing, pushing, triggering `database.anime.kanso` build, and running `kanso_release.py`.
>    - **Option B:** Implement, verify locally, commit/push `main`, trigger `database.anime.kanso` rebuild, and roll addon channel releases via `kanso_release.py` in one pass.

---

## Proposed Changes

Ordered strictly bottom-up by repository dependency.

---

### Component 1 — `Kanso-Project/database.anime.kanso` (`D-1`..`D-4`)

#### [MODIFY] [correlate_mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/correlate_mappings.py)
- **`D-1` Phantom `mal_id` Guard:** Before Pass 1 (`all_mal_ids` construction at line 341), compute `max_auth_mal = max(fribb | arm | anibridge_v3 | anilist_catalog | mal_catalog)` (`~67,900`). Drop any candidate `mid` that:
  - Exceeds `max_auth_mal + 5000` AND is absent from authoritative MAL sources (`fribb`, `arm`, `anibridge_v3`, `mal_catalog`), OR
  - Is backed solely by `seed` or `wikidata` while its `anilist_id` is already claimed by a verified authoritative `mal_id` (purges both `mal_id=168082` and `mal_id=607871` for *Xingchen Bian 6* without hardcoding a static ceiling).
- **`D-3` `tvdb_rules` Orphan Filtering:** Filter `all_rules` (`L938-L1055`) per chosen Option A/B (default Option A: keep `MOVIE` Season-0 rules, drop non-movie rules whose `rec.get("thetvdb_id")` is `None`).
- **`D-4` `dub_status`, HTML Synopsis Strip, `mal_picture` Hygiene:**
  - Fix line 230 column check from `if "is_incomplete" in cols:` to `inc_col = "is_incomplete_dub" if "is_incomplete_dub" in cols else ("is_incomplete" if "is_incomplete" in cols else None)` so `dub_status` accurately emits `'INCOMPLETE'` vs `'COMPLETE'`.
  - Add `_clean_synopsis(text)` stripping residual HTML tags (`<br\s*/?>` → `\n`, `</?(?:i|b|em|strong|p|span|a)[^>]*>` → `''`) and decoding HTML entities via `html.unescape()`.
  - Add `_clean_picture_url(val)`: reject `'pics/no_pic.png'`, `'primary/...'`, or relative paths that do not match `^\d+/\d+\.(?:jpg|jpeg|png|webp)$` (returning `None` so fallback sources `ml_rec` / `al_rec` / `kt_rec` fill a valid URL instead of a 404).

#### [MODIFY] [build_mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/build_mappings.py)
- **`D-4`:** Bump `SCHEMA_VERSION = "2.8"` (line 33) so `build_meta.schema_version` and `manifest.json` match the v2.8 schema (`anime_metadata.db`, `schedule_ids` 7-provider columns, `anibridge_v3_tmdb` rules).

#### [MODIFY] [harvest_services.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/harvest_services.py)
- **`D-2` Bounded Live Trakt & Simkl Delta Harvesting:** Extend `harvest_trakt_anizip_simkl_filler()` (`L1350`) with `max_trakt_items=300` and `max_simkl_items=300` (wired to CLI args `--max-trakt-items`, `--max-simkl-items`):
  - When `bm.TRAKT_CLIENT_ID` is non-empty, prioritize unmapped recent shows (`mal_id >= 55000`, then older missing `trakt_id` with `imdb_id`/`thetvdb_id`/`themoviedb_id`) via `bm.fetch_trakt_mapping()` and persist to `.cache/trakt__<mal_id>.json` (`source="trakt_api"`).
  - When `bm.SIMKL_CLIENT_ID` is non-empty, prioritize unmapped recent shows missing `simkl_id` via `bm.fetch_simkl_by_mal()` and persist to `.cache/simkl__<mal_id>.json` (`source="simkl_api"`).
  - Keep graceful 0-error skip when either client ID is unset or rate-limited.

#### [MODIFY] [validate_mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/validate_mappings.py)
- Add automated gates for:
  1. Zero phantom `mal_id` outliers (`mal_id > p99_mal_id + 25000` or `mal_id == anilist_id` with `mal_id > 100000`).
  2. Zero `'pics/no_pic.png'` placeholder strings in `anime.mal_picture`.
  3. Non-movie `tvdb_rules` consistency check (`a.anime_media_type != 'MOVIE' AND a.thetvdb_id IS NULL` count == `0`).
  4. Optional `--metadata-db` validation checking `anime_metadata.db` integrity, `0` raw HTML tags in `synopsis`, and presence of both `'COMPLETE'` and `'INCOMPLETE'` in `dub_status` (when `mal_dubs` has incomplete entries).

#### [MODIFY] [test_mappings_pipeline.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/tests/test_mappings_pipeline.py)
- Add unit tests covering phantom `mal_id` pruning (`168082`/`607871` fixtures), `is_incomplete_dub` → `'INCOMPLETE'` `dub_status`, HTML synopsis cleanup, `pics/no_pic.png` rejection, and bounded Trakt/Simkl harvester paths (mocked offline).

---

### Component 2 — `Kanso-Project/service.kanso` (`K-5`)

#### [MODIFY] [sync.py](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso/resources/lib/kanso_service/sync.py)
- **Streaming Chunked `.xz` Decompression + Streaming SHA-256 (Low-RAM 1 GB Box Safe):**
  - Add `_stream_download_and_decompress(url, tmp_path, headers, timeout, expected_sha256)` using `urllib.request` (via `http_client._get_ssl_context` + `_validate_url_scheme` + connectivity gate check) reading in `64 KB` chunks, feeding `lzma.LZMADecompressor()` (or `zlib.decompressobj(16 + zlib.MAX_WBITS)` for `.gz`, or passthrough for raw SQLite), writing decompressed chunks directly to `tmp_path` while updating `hashlib.sha256()` incrementally — reducing peak RAM during `anime_metadata.db.xz` sync from **~75 MB → ~8 MB**.
  - Retain seamless fallback to `_http_get()` when a test or host registers a custom `http_get_fn` hook so all existing mock-based unit tests keep working unchanged.
- **Integrity & Fallback Checksum Parity:**
  - `update_mappings_db()` (`L392`): pass `required_tables=('anime',)` to `sqlite_pool.verify_sqlite_integrity()` (instead of `()`).
  - `update_mappings_db()` (`L378`): apply `manifest_sha` to **both** `MAPPINGS_XZ_URL` and `MAPPINGS_FALLBACK_URL` (since `manifest.json` `files.raw.sha256` is the decompressed raw SQLite digest for both!).
  - `update_metadata_db()` (`L301`): increase download timeout from `25s` → `45s` for the `11.8 MB` payload, and write `.bak` rollback copy just like `update_mappings_db()`.
- **Decoupled Retry Scheduling (`_maybe_sync_daily_mappings`, `L456`):**
  - Track metadata sync state independently (or only stamp `update.time.30` when `ok_map and ok_meta`, while keeping `mappings.db` protected by its `If-None-Match` `304` ETag so retrying metadata on the next idle tick costs only a tiny `304` header check rather than stalling metadata sync for 24h).

#### [MODIFY] [tests/](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso/tests/) (e.g. `test_sync_and_leafs.py`)
- Add unit tests verifying chunked streaming `.xz` decompression + SHA-256 mismatch rejection, `required_tables=('anime',)` enforcement, `MAPPINGS_FALLBACK_URL` SHA-256 verification, and decoupled retry when `ok_map=True` but `ok_meta=False`.

---

### Component 3 — `Kanso-Project/service.scraper.kanso` (`K-2` + Missing `resolve_anime_ids` + API Fallback)

#### [MODIFY] [id_bridge.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/lib/kanso/modules/id_bridge.py)
- **Fix Table Name & Deterministic Ordering (`lookup_mapping`, `L48-L76`):**
  - Query `SELECT * FROM anime WHERE {col} = ? ORDER BY mal_id ASC LIMIT 1` (allowlisted columns: `mal_id`, `imdb_id`, `thetvdb_id`, `themoviedb_id`, `anilist_id`, `anidb_id`, `kitsu_id`; coerce integer columns to `int` so SQLite index lookups match integer storage class).
  - Keep graceful compatibility fallback to `mappings` table *only* if `anime` table does not exist (legacy test safety), and also fetch up to 8 aliases from `anime_aliases` (`SELECT title FROM anime_aliases WHERE mal_id = ? LIMIT 8`) as `row['aliases']`.
- **Implement Missing `resolve_anime_ids(...)` (Called by `seadex.py:48` & `tsukihime.py:48`):**
  ```python
  def resolve_anime_ids(mal_id=None, imdb_id=None, tvdb_id=None, tmdb_id=None, anilist_id=None, anidb_id=None):
  ```
  1. **Offline DB First:** Query `lookup_mapping(...)` across whichever ID(s) are supplied (`mal_id` → `anilist_id` → `anidb_id` → `imdb_id` → `tvdb_id` → `tmdb_id`).
  2. **Guaranteed Live API Fallback (Cached 24h, 10m Failure Cooldown):** If local `mappings.db` is missing OR the returned dict lacks `mal_id` or `anilist_id` or `anidb_id`:
     - Query `https://api.ani.zip/mappings` with the best available query param (`mal_id`, `anilist_id`, `anidb_id`, `imdb_id`, `thetvdb_id`, `themoviedb_id`, timeout `4.0s`) and merge all returned IDs (`mal_id`, `anilist_id`, `anidb_id`, `kitsu_id`, `thetvdb_id`, `themoviedb_id`, `imdb_id`).
     - If `mal_id` is known and `anilist_id` is still missing, query AniList GraphQL (`Media(idMal: $idMal, type: ANIME) { id }`, timeout `4.0s`).
  3. Cache merged results in `_ID_RESOLVE_CACHE` (24h TTL; cleared in `clear_malsync_cache()`).
- **Enrich `normalize_coco_data()` (`L154-L193`):**
  - Call `lookup_mapping(...)` when `mal_id`, `imdb_id`, or `tvdb_id` is present; attach `anilist_id`, `anidb_id`, and `kitsu_id` onto the returned `ctx` dict, and append `mapping.get('aliases')` (deduplicated) into `raw_titles`/`aliases` so SeaDex, TsukiHime, Nyaa, and AnimeTosho benefit directly.

#### [MODIFY] [test_scraper_addon.py](file:///mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso/tests/test_scraper_addon.py)
- Update `test_id_bridge_reads_mappings_db_read_only` (`L325`) to use real `anime` + `anime_aliases` table DDL matching `database.anime.kanso`.
- Add unit tests for `resolve_anime_ids()` (DB hit, DB miss → AniZip live API fallback, DB missing `anilist_id` → AniList GraphQL fallback, cooldown on API failure) and verify `seadex.py` + `tsukihime.py` invoke `id_bridge.resolve_anime_ids()` cleanly without `AttributeError`.

---

### Component 4 — `Kanso-Project/metadata.anime.kanso` (`K-3` + API Fallback)

#### [MODIFY] [db_connector.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/resources/lib/db_connector.py)
- **Fix DB Path Discovery (`get_db_path()`):** Check in priority order:
  1. `special://profile/addon_data/metadata.anime.kanso/anime_mappings.db` (where `updater.py` writes),
  2. `special://profile/addon_data/plugin.video.kanso/mappings.db` (shared daily-synced DB when `plugin.video.kanso` is installed — zero duplicate storage!),
  3. `addon_path/resources/lib/anime_mappings.db` (bundled fallback).
- **Allowlist, Deterministic Ordering & Live API Fallback (`get_mapping()`):**
  - Validate `source_type` against `_ALLOWED_ID_COLS = frozenset({'mal_id', 'anilist_id', 'kitsu_id', 'anidb_id', 'simkl_id', 'thetvdb_id', 'themoviedb_id', 'imdb_id', 'trakt_id'})`.
  - Execute `SELECT * FROM anime WHERE {source_type} = ? ORDER BY mal_id ASC LIMIT 1` (coercing integer ID columns to `int`).
  - **Live API Fallback:** If DB is absent or returns no row, fall back to `providers.anizip.get_mappings()` (by `mal_id` / `anilist_id` / `thetvdb_id` / `imdb_id`, cached via `database.get_cache`/`set_cache` for 24h) and return a normalized mapping dict so library scraping never breaks on brand-new shows!
- **Add `get_filler_map(mal_id)`:** Read offline `filler_ranges` from the resolved `anime_mappings.db` (returning `{ep_num: filler_type}` or `{}` if absent).

#### [MODIFY] [updater.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/resources/lib/updater.py)
- Skip redundant download if shared `plugin.video.kanso/mappings.db` exists and was modified within `interval_seconds` (configurable / automatic reuse).
- Switch download URL from uncompressed `anime_mappings.db` (20 MB) to `anime_mappings.db.xz` (5.8 MB) + `manifest.json` SHA-256 verification, `If-None-Match` ETag (`etag.txt`), streaming `lzma.LZMADecompressor()`, `PRAGMA quick_check(1)` + `anime` table check, and atomic `os.replace()`.

#### [MODIFY] [metadata_engine.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/resources/lib/metadata_engine.py)
- In `fetch_filler()` (`L44-L47`), check `db_connector.get_filler_map(mal_id)` first; fall back to live `anime_filler.get_filler_data(title_eng)` when the show has no offline `filler_ranges` rows!
- Pass resolved `kitsu_id` / `simkl_id` from `db_connector.get_mapping(mal_id, 'mal_id')` when available.

#### [MODIFY] [test_addon_integrity.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/tests/test_addon_integrity.py)
- Add unit tests for `db_connector` path precedence (`profile_dir` → shared `plugin.video.kanso` → bundled), identifier allowlist rejection, `ORDER BY mal_id ASC`, AniZip API fallback on DB miss, `get_filler_map()`, and `updater.py` `.xz` + SHA-256 + `quick_check` verification.

---

### Component 5 — `Kanso-Project/plugin.video.kanso` (`K-1`, `K-4`, `K-6`, `K-7`, `UX-1`..`UX-4`)

#### [MODIFY] [mappings.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/db/mappings.py)
1. **`K-1` Fix FTS5 Join (`L582`):** Change `JOIN anime a ON a.mal_id = anime_fts.mal_id` → `JOIN anime a ON a.mal_id = anime_fts.rowid`.
2. **`K-4` Deterministic Ordering, Schema Cache & Batch Lookup:**
   - Add `ORDER BY mal_id ASC` to `get_mappings()` (`L24`), `get_unique_ids()` (`L78`), and `get_mal_ids()` (`L124`), and `ORDER BY mal_id ASC` on `external_ids` fallback (`L48`).
   - Cache `_mapping_tables(cur, db_path)` and `_mapping_anime_columns(cur, db_path)` in an in-memory dict keyed by `(db_path, mtime_ns, size)` (invalidated automatically when `sync.py` swaps the DB file!) — eliminating ~100+ redundant `sqlite_master` / `PRAGMA table_info` queries per Kodi page render.
   - Add **`get_unique_ids_batch(mal_ids)`**: executes 1 chunked `SELECT ... FROM anime WHERE mal_id IN (...)` + 1 chunked `SELECT ... FROM schedule_ids WHERE mal_id IN (...)` (with `anime_metadata.db` `external_ids` fallback for any missing IDs), returning `{int(mal_id): unique_ids_dict}` in ~2ms instead of ~160 queries/page! Export via `resources/lib/ui/database.py`.
3. **`K-6` Shared `normalize_mal_picture_url(pic)`:** Add helper (re-exported via `utils.py` / `mappings.py`) that rejects `'pics/no_pic.png'` and malformed non-URL relative strings (`primary/...`), passes through `http://`/`https://`, and prepends `https://cdn.myanimelist.net/images/anime/` only to valid `\d+/\d+\.(jpg|jpeg|png|webp)` suffixes.
4. **`K-7` Format Bucket Parity (`L439`):** Add `('music', 'Music', ('MUSIC',))` to `_MAPPING_FMT_LABELS` and map `'music': 'MUSIC'` in `_MAPPING_FMT_MAP` so `all_total` equals the sum of format buckets.
5. **`UX-3` Sort & Filter Support in `browse_mappings_by_year_season()` (`L505`):**
   - Add optional `sort_key='score'`, `genre=''`, `studio=''`, `dub_only=False` parameters:
     - `sort_key`: `'score'` / `'popular'` → `COALESCE(a.score, 0) DESC, a.mal_id DESC`; `'newest'` → `COALESCE(a.start_date, '') DESC, a.mal_id DESC`; `'title'` → `LOWER(COALESCE(a.title_english, a.mal_title)) ASC`.
     - `dub_only=True`: `a.mal_dub_id IS NOT NULL`.
     - `genre` / `studio`: case-insensitive substring match against `a.genres` / `a.studios`.
6. **`UX-4` Live API Fallback in `get_sequel_mal_id()` (`L780`) & `resolve_mappings_with_fallback()` (`L943`):**
   - In `get_sequel_mal_id(mal_id, fetch_remote=True)`: when `mappings.db` is missing or returns no sequel in `franchise_links` / TVDB siblings, fall back to a cached (`cache.db`, 24h TTL) AniList GraphQL `relations` lookup for `relationType == SEQUEL` (with `status != NOT_YET_RELEASED`), ensuring SmartPlay sequel auto-advance still works on brand-new airing shows!
   - In `resolve_mappings_with_fallback()` (`L943`): also support `trakt_id` / `kitsu_id` enrichment from AniZip/Simkl and ensure `anilist_id` can fall back to AniList GraphQL `Media(idMal: ...)` when AniZip lacks it.
7. **`UX-2` Add `enrich_kodi_items_from_metadata_db(items)`:**
   - Accepts a list of already-built Kodi item dicts (`allocate_item` shape), extracts all `mal_id`s, runs **one** batch `SELECT mal_id, title_native, synopsis, age_rating, banner_image, trailer_yt_id, country_of_origin, dub_status, mal_picture FROM anime_metadata WHERE mal_id IN (...)`, and fills **only missing/empty** `info['trailer']`, `info['mpaa']`, `info['country']`, `info['plot']` (when empty or `'No plot available'`), `image['banner']`, and `image['fanart']` (only when missing) without ever overwriting live API fields or triggering network calls!

#### [MODIFY] [database.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/database.py)
- Re-export `get_unique_ids_batch`, `enrich_kodi_items_from_metadata_db`, and `normalize_mal_picture_url`.

#### [MODIFY] [utils.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/utils.py) & [BrowserBase.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/BrowserBase.py) & [series_profile.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/series_profile.py)
- **`K-6`:** Replace inline `mal_picture` string concatenation in `utils.py:355`, `BrowserBase.py:199` (where relative `1689/108450.jpg` was never prefixed at all!), and `series_profile.py:281` with `normalize_mal_picture_url()`.
- **`K-4`:** In `utils.allocate_offline_mapping_items()`, populate full `UniqueIDs` from `get_unique_ids_batch()` when rows lack `kitsu_id`/`anidb_id`/`imdb_id`/`trakt_id`.

#### [MODIFY] [Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py), [MalBrowser.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/MalBrowser.py), [AniListBrowser.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/AniListBrowser.py)
- **`UX-1` Watch Order (`Main.py:438`, `MalBrowser.py:424`, `AniListBrowser.py:359`):**
  - Update `WATCH_ORDER` offline fallback (`Main.py:442`) from unordered `database.get_franchise_entries(mal_id)` to chronological `database.get_franchise_watch_order(mal_id)` (with `get_franchise_entries(mal_id)` secondary fallback if chain is empty).
  - In `MalBrowser.get_watch_order()` (`L446-L452`): hydrate Chiaki's `mal_ids` via batch `anime_metadata.db` first; only call `_fetch_mal_anime_data(idmal)` + throttle sleep for IDs missing from DB (cuts multi-season watch order load from ~15s → <1s while preserving full live API fallback for brand-new shows!).
- **`UX-2` Live Browse Batch Enrichment:** Call `database.enrich_kodi_items_from_metadata_db(items)` on live browse lists in `discover_catalog.py`, `MalBrowser.py`, `AniListBrowser.py`, and `KansoBrowser.py` (filling missing trailers, MPAA age ratings, banners, and empty plots in `<3ms` via 1 query), and switch per-item `database.get_unique_ids(...)` loops in `discover_catalog.py` (`L235`, `L324`) and `WatchlistFlavor/*` to `database.get_unique_ids_batch(...)`.

#### [MODIFY] [discover.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/routes/discover.py)
- **`UX-3` Offline Sort Parity & No-DB Resilience:**
  - Pass `sort_key=sort_key` into `database.browse_mappings_by_year_season(...)` (`L319`).
  - In `BROWSE_YEARS` (`L72`) and `BROWSE_YEAR_SEASONS` (`L205`), if `mappings.db` hasn't synced yet (`get_mapping_years()` returns `[]`), synthesize `[current_year+1 .. 1970]` and the 4 standard seasons (`WINTER`, `SPRING`, `SUMMER`, `FALL`) so users can STILL browse `By Year & Season` via the live Meta API before the first background DB sync finishes!

#### [MODIFY] [seadex.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/seadex.py), [tsukihime.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/tsukihime.py), [anime_skip.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/endpoints/anime_skip.py), [introdb.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/endpoints/introdb.py), [scrobble_dispatcher.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/scrobble_dispatcher.py)
- **`UX-4` Guaranteed API Fallback on Single-Show ID Resolution:**
  - Ensure `seadex.py` (`anilist_id`), `tsukihime.py` (`anilist_id`/`anidb_id`), `anime_skip.py` (`anilist_id`), `introdb.py` (`imdb_id`/`thetvdb_id`/`themoviedb_id`), and `scrobble_dispatcher.py` (`trakt_id`/`thetvdb_id`/`imdb_id`) use `database.resolve_mappings_with_fallback(mal_id, required_keys=..., require_all=False)` whenever a required external ID is missing in `mappings.db` (zero extra network calls on DB hit; automatic cached AniZip/Simkl/AniList fallback on DB miss!).

#### [NEW / MODIFY] Unit Tests in `plugin.video.kanso/tests/unit/`
- Add comprehensive `tests/unit/test_database_audit_fixes_and_fallbacks.py` (following 2:1 negative/edge-to-happy quota and xdist worker-isolation rules) covering:
  - Real `CREATE VIRTUAL TABLE anime_fts USING fts5(mal_title, title_english, aliases_text, content='')` verifying `search_mappings_by_title()` hits FTS5 via `.rowid` (not falling back to `LIKE`).
  - `ORDER BY mal_id ASC` tie-breaking on shared `anilist_id`/`thetvdb_id`/`trakt_id`.
  - Schema cache invalidation when DB file mtime/size changes.
  - `get_unique_ids_batch()` parity vs `get_unique_ids()` + `anime_metadata.db` fallback.
  - `normalize_mal_picture_url()` rejecting `'pics/no_pic.png'` and `'primary/...'`, prefixing `'1689/108450.jpg'`, and preserving `https://...` in both `utils.py` and `BrowserBase.py`.
  - `MUSIC` bucket parity in `get_mapping_season_counts()`.
  - `browse_mappings_by_year_season()` sort keys (`score`, `newest`, `title`) + `dub_only` + synthetic year/season fallback in `discover.py` when `mappings.db` is missing.
  - `WATCH_ORDER` offline `get_franchise_watch_order()` fallback + `MalBrowser.get_watch_order()` DB hydration with live API fallback for missing IDs.
  - `enrich_kodi_items_from_metadata_db()` filling missing trailers/MPAA/banners/plots without overwriting live values.
  - `get_sequel_mal_id()` live API fallback + `resolve_mappings_with_fallback()` across `seadex`, `tsukihime`, `introdb`, `anime_skip`, and `scrobble_dispatcher`.

---

## Verification Plan

### Automated Tests
Run all gates locally across all 5 repositories (zero network calls; strict warnings):
1. **`database.anime.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/database.anime.kanso
   python3 -W default -m unittest discover -s tests -p "test_*.py" -v
   ```
   Also run `validate_mappings.py` against a test correlation output built from our downloaded snapshot to verify phantom `mal_id` pruning & hygiene gates.
2. **`service.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/service.kanso
   ruff check --select E9,F63,F7,F82,F811,F405,F541 .
   python3 -W error::ResourceWarning -m pytest -v tests
   python3 -m compileall -q .
   ```
3. **`service.scraper.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/service.scraper.kanso
   ruff check --select E9,F63,F7,F82,F811,F405,F541 .
   python3 -W error::ResourceWarning -m pytest -v tests
   python3 -m compileall -q .
   ```
4. **`metadata.anime.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso
   ruff check --select E9,F63,F7,F82,F811,F405,F541 .
   python3 -W error::ResourceWarning -m pytest -v tests
   python3 -m compileall -q .
   ```
5. **`plugin.video.kanso`:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso
   python3 scripts/verify_all.py --fail-below 95
   python3 scripts/audit_function_coverage.py --fail-below 95 --workers 4
   python3 scripts/e2e_v630_suite.py
   ```
6. **Full Ecosystem Gate:**
   ```bash
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
   ```

### Manual Verification
After deployment (once approved):
1. Trigger `gh workflow run update-mappings.yml -R Kanso-Project/database.anime.kanso --ref main` and verify `v2026.12.XX` release shows `0` phantom `mal_id > 68,000`, `schema_version = "2.8"`, both `COMPLETE` and `INCOMPLETE` `dub_status`, `0` HTML tags in `synopsis`, and `0` `'pics/no_pic.png'` entries.
2. On Kodi (`10.13.0.16`, passively observed via `audit_onn_logs.py` post-update): confirm offline FTS5 search speed, rich trailers/MPAA/banners on Browse & Watch Order lists, and clean low-RAM daily DB sync logs.

# Implementation Plan: Hybrid Committed `data/` Source Databases + SQLite `api_cache.db`

## Goal Description
Restore the original design intent of `Kanso-Project/database.anime.kanso`: **every one of the 15 individual per-service SQLite databases (`data/anime_metadata_<service>_<data>.db`) lives directly in the repository under `data/`**, combined seamlessly with the `v2.9` SQLite `api_cache.db` + `cache-snapshot` durability layer.

With this hybrid architecture:
1. **Zero cold-start re-pulling — even if Actions Cache AND `cache-snapshot` are wiped:** Every rate-limited API harvester (`AniList`, `Kitsu`, `MAL/Jikan`, `Trakt`, `Simkl`, `AniZip`, `AnimeFillerList`) automatically hydrates from the committed `data/*.db` files on disk, while `api_cache.db` preserves negative-cache `MISS` entries and 7-day seasonal TTL timestamps for fast `~2.5 min` daily runs.
2. **Upstream outage resilience:** If any bulk upstream feed (AniDB, Wikidata SPARQL, AniBridge v3, Fribb, ARM, Kometa, Anime-Lists XML, MAL-Dubs) is temporarily down, CI preserves the existing committed `data/*.db` instead of failing the build.
3. **Zero git bloat / zero spurious binary diffs:** `_init_service_db()` / `_finalize_service_db()` write to `.tmp` and compare a deterministic logical content hash (ignoring `harvested_at_utc`) before replacing `data/*.db`, so unchanged service DBs stay byte-identical; CI commits changed `data/*.db` files on a controlled cadence (weekly Sunday + `full_seed=true` + manual `commit_data=true` dispatch) rather than rewriting all 15 binary files every morning.
4. **Local rebuild & immediate upload:** Rebuild all 15 `data/*.db` locally using the already-warm `cache-snapshot` (`api_cache.db.zst`) so no rate-limited APIs are re-pulled, remove `data/` from `.gitignore`, verify all file sizes against GitHub's `100 MB` per-file limit, push `data/` to `main`, and align `README.md` to `v2.9`.

---

## Hybrid Architecture Flow

```mermaid
flowchart TD
    subgraph Repo["Git Repository (main) — Permanent Baseline"]
        DATA_GIT["data/anime_metadata_*.db (15 Individual Source DBs)"]
    end

    subgraph Cache["Fast Delta Layer (Actions Cache + cache-snapshot)"]
        API_CACHE[".cache/api_cache.db (TTL + 30d MISS negative cache)"]
    end

    DATA_GIT --> HARVEST["scripts/harvest_services.py"]
    API_CACHE --> HARVEST

    HARVEST -->|"1. Atomic .tmp write + logical hash check"| DATA_OUT["Updated data/*.db (only changed files touched)"]
    HARVEST -->|"2. Bulk feed fails? Keep existing data/*.db"| DATA_OUT
    DATA_OUT --> CORRELATE["scripts/correlate_mappings.py"]
    CORRELATE --> DIST["dist/anime_mappings.db (.xz) + dist/anime_metadata.db (.xz)"]
    DIST --> RELEASES["GitHub Releases (latest & vYYYY.MM.DD)"]
    DATA_OUT -->|"Weekly / full_seed / commit_data=true"| Repo
    API_CACHE -->|"Every run (Actions Cache) + Weekly (cache-snapshot)"| Cache
```

---

## User Review Required

> [!IMPORTANT]
> **Storage & Git History Trade-off (Please Confirm):**
> - All 15 raw `data/*.db` files together are expected to be **`~90–140 MB`** uncompressed (each individual file `< 50 MB`, safely under GitHub's `100 MB` hard cap; we will verify exact sizes locally before pushing).
> - **Proposed default (Option 1 — Recommended):** Commit raw uncompressed `data/*.db` directly in `data/` (matching `README.md` and directly queryable via `sqlite3 data/anime_metadata_*.db`), with CI committing **only changed DBs** weekly (Sundays), on `full_seed=true`, or on manual `commit_data=true` dispatch. Combined with logical-hash change gating, this keeps `.git` growth small and predictable.
> - **Alternative (Option 2):** Commit `data/*.db` on **every** daily CI run (higher git history growth: ~30–80 MB/day depending on how many feeds change daily).
> - **Alternative (Option 3):** Store `data/*.db.xz` (~20–30 MB total) in git and decompress to `data/*.db` at build time (smallest repo footprint, but requires decompressing before querying locally).

---

## Proposed Changes

### 1. Repository Tracking & `.gitignore`

#### [MODIFY] [.gitignore](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/.gitignore)
- Remove `data/` from `.gitignore` so all 15 `data/anime_metadata_*.db` files are tracked in git.
- Keep `dist/`, `.cache/`, `.cache-pack/`, `.seed/`, `data/*.tmp`, and `*.candidate.db` ignored (ephemeral build outputs, cache, and atomic temp files).

---

### 2. Atomic Content-Hash Gating & Fail-Safe Preservation in `harvest_services.py`

#### [MODIFY] [harvest_services.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/scripts/harvest_services.py)
1. **Atomic temp-file writes + logical content-hash gating in `_init_service_db()` / `_finalize_service_db()`:**
   - `_init_service_db(db_path, source_name, source_url)` creates `f"{db_path}.tmp"` instead of deleting `db_path` upfront, storing `(db_path, tmp_path)` in a small module registry keyed by `id(conn)`.
   - `_finalize_service_db(conn, row_count)` commits, `ANALYZE`s, `VACUUM`s, closes the temp DB, and computes a deterministic SHA-256 over all non-`service_meta` tables (`_compute_service_db_content_hash()`).
   - If `db_path` already exists with the **exact same content hash**, removes `tmp_path` and leaves `db_path` untouched (0 byte diff in git!). Otherwise atomically replaces `db_path` via `os.replace(tmp_path, db_path)`.
2. **Complete `data/*.db` rehydration for `AnimeFillerList` (`filler_db`):**
   - In `harvest_trakt_anizip_simkl_filler()`, load existing `filler_shows` and `filler_ranges` from `data/anime_metadata_filler_ranges.db` before merging `seed_db_path` and live scrapes (bringing all 7 live-API harvesters — AniList, Kitsu, MAL, Trakt, Simkl, AniZip, Filler — to 100% parity for rehydrating from `data/*.db` even if `.cache` is wiped).
3. **Upstream-outage fail-safe for the 8 bulk feed harvesters:**
   - Wrap bulk feed fetches (`harvest_fribb`, `harvest_arm`, `harvest_kometa`, `harvest_animelists_xml`, `harvest_anibridge_v3`, `harvest_wikidata`, `harvest_mal_dubs`, `harvest_anidb_titles`) so if a live download fails (`URLError`, `TimeoutError`, HTTP error, XML/JSON parse failure) **and** a valid existing `data/anime_metadata_*.db` is already on disk, log a warning (`[WARN] <source> fetch failed (...); preserving committed data/<file>.db`) and continue cleanly instead of aborting the pipeline.

---

### 3. Hybrid CI Workflow (`update-mappings.yml`)

#### [MODIFY] [update-mappings.yml](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/.github/workflows/update-mappings.yml)
1. **Add `commit_data` boolean input** to `workflow_dispatch` (default `false`) to allow forcing a `data/` commit on any manual run.
2. **Keep `kanso-api-cache-v2-*` + `cache-snapshot` intact** for fast daily incremental runs (`~2.5 min`) and 30-day negative-cache persistence.
3. **Commit changed `data/*.db` files back to `main`** inside `build-and-publish` (before `update-readme`) whenever `DAY_OF_WEEK == 7` (Sunday), `inputs.full_seed == true`, or `inputs.commit_data == true`:
   - Enforce a safety guard rejecting any single `data/*.db` file `>= 95 MB` (below GitHub's `100 MB` limit).
   - Stage `data/anime_metadata_*.db`; if `git diff --cached --quiet`, skip commit cleanly.
   - Commit with `--no-gpg-sign` (`chore(data): update per-service source databases (${DATE_TAG})`), `git pull --rebase`, and push to `main`.
   - Because the `push` trigger only watches `scripts/**`, `tests/**`, and `.github/workflows/update-mappings.yml`, pushing `data/*.db` will **never** cause a recursive workflow run.

---

### 4. Unit Tests & README Alignment

#### [MODIFY] [test_mappings_pipeline.py](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/tests/test_mappings_pipeline.py)
- Add hermetic tests verifying:
  1. `_init_service_db` / `_finalize_service_db` writes atomically via `.tmp`, leaves an identical existing DB untouched (preserving bytes/mtime when logical rows are unchanged), and replaces it when a row changes.
  2. Bulk harvester outage fallback preserves an existing `data/*.db` when the upstream fetch raises an error.
  3. `harvest_trakt_anizip_simkl_filler` rehydrates `filler_shows` / `filler_ranges` from an existing `data/anime_metadata_filler_ranges.db` even with an empty `.cache`.

#### [MODIFY] [README.md](file:///mnt/sharedroot/projects/Kanso-Project/database.anime.kanso/README.md)
- Document the hybrid durability model: committed `data/*.db` (15 source DBs in git) + `api_cache.db` (Actions Cache + `cache-snapshot` prerelease) + `dist/` outputs in GitHub Releases.
- Remove stale hardcoded `v2.7`/`v2.8` row counts from Sections 2.1, 3.2, 4, and remove the duplicate Section 6 (`L460`), referencing the auto-generated `PIPELINE-METRICS` table for live numbers.
- Update `anime_metadata.db` schema description and ER diagram to `v2.9` (slim schema: `anime_metadata`, `external_ids`, `build_meta`).
- Fix broken `[dist/correlation_report.json](dist/correlation_report.json)` link to point to the `latest` release asset URL, and add `anime_metadata.db.xz`, `correlation_report.json`, and `cache-snapshot` to Section 5 (`Release Assets`).

---

### 5. Local Full Rebuild & Initial `data/` Upload (Execution Phase)
1. Download the live `api_cache.db.zst` from `cache-snapshot` and `anime_mappings.db` + `manifest.json` from `latest` into local `.cache/` and `.seed/` (zero wasted API re-pulling).
2. Run `scripts/harvest_services.py --data-dir data --cache-dir .cache --seed .seed/anime_mappings.db` locally (with `max_trakt_items=0`, `trakt_budget_seconds=10`, `simkl_budget_seconds=10` since cache is already fully seeded) to build all 15 `data/anime_metadata_*.db` files.
3. Run `scripts/correlate_mappings.py` and `scripts/validate_mappings.py` locally to verify 100% integrity, monotone coverage, and zero errors.
4. Check exact sizes of all 15 `data/*.db` files (confirming every file is safely below GitHub's `100 MB` cap).
5. Commit (`--no-gpg-sign`) the code changes, `.gitignore`, `README.md`, and all 15 `data/anime_metadata_*.db` files and push to `origin/main`.
6. Verify the triggered GitHub Actions workflow runs green cleanly with `data/` present in the checkout.

---

## Verification Plan

### Automated Tests
```bash
cd /mnt/sharedroot/projects/Kanso-Project/database.anime.kanso
ruff check --select=E9,F63,F7,F82 scripts tests
python3 -m compileall -q scripts tests
python3 -W default -m unittest discover -s tests -p "test_*.py" -v
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/update-mappings.yml'))"
```

### Live Pipeline & Repository Verification
1. Verify all 15 `data/anime_metadata_*.db` files are tracked via `git ls-files data/` and each passes `PRAGMA quick_check` and is `< 95 MB`.
2. Verify `scripts/validate_mappings.py` passes on the locally correlated `dist/anime_mappings.db` and `dist/anime_metadata.db`.
3. Verify the pushed `database.anime.kanso` GitHub Actions run (`Hermetic Unit Tests`, `Build, Validate & Publish Mapping DB`, `Update README Metrics`) completes green.

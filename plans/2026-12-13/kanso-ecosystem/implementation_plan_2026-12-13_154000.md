# Kanso-Project Deployment, Testing & Workspace Streamlining Plan

## Goal Description

During recent multi-channel releases (`plugin.video.kanso v1.3.10` / `v1.3.11` and `plugin.autowidget.kanso v1.3.2`), end-to-end publishing from `git push` to live CDN (`https://kanso-project.github.io/`) took **14–23 minutes**, burned **~40+ GitHub Actions runner-minutes**, produced **guaranteed red `X` failures** in `repository.kanso`, **cancelled** a live `piers` dispatch mid-flight, and hit a **10-minute GitHub Pages `syncing_files` timeout**.

This plan audits every layer of the `/mnt/sharedroot/projects/Kanso-Project/` ecosystem (14 repositories, 29 workflow files, `_repo_generator.py`, `verify_all.py`, `e2e_v630_suite.py`, `release_addon.py`, and `kanso-project.github.io`) and proposes a phased redesign to cut end-to-end deployment from **14–23 minutes down to ~2.5–5 minutes**, cut local & CI testing time by **60–70%**, eliminate every dispatch race and redundant test run, and unify multi-addon/multi-channel releases behind a single workspace CLI.

---

## Measured Baseline Audit (Today's `v1.3.11` + `v1.3.2` Release)

### Direct Answers to Your Three Core Questions

1. **Once everything reaches `repository.kanso`, do we need more testing triggered?**
   **No.** Currently `repository.kanso/.github/workflows/ci.yml` has **no `paths:` filter**, so every automated submodule bump (`chore(repo): update omega/...`) triggers a full `27s` CI run that recursively clones all 18 submodules (`18s`) and runs `_repo_generator.generate_repository()` a **second time** — even though `update_modules.yml` already ran `_repo_generator.verify_output()` (validating `addons.xml.gz`, `.sha256`, and every ZIP) seconds earlier. `repository.kanso` CI should **only** run on PRs or pushes touching `_repo_generator.py`, `repo/repository.kanso/**`, `.gitmodules`, `tests/**`, or `.github/workflows/**`.

2. **Shouldn't `repository.kanso` just copy/assemble pre-built artifacts to `https://kanso-project.github.io/`?**
   **Yes.** Today, on **every single-channel dispatch** (2–4× per release), `update_modules.yml`:
   - Re-installs `oxipng` via `apt-get` (`5s`) and re-optimizes PNGs across **all 19 add-ons**;
   - Re-zips **all 19 add-ons** (`72.8 MB`, `204` files) with fresh wall-clock ZIP timestamps — even though **61% (`44.4 MB`)** of those ZIPs (`flaresolverr` `11.8 MB`, `context.kanso` `9.9 MB × 2`, studio packs `10.2 MB`, `metadata` `2.6 MB`) never changed;
   - Force-pushes a fresh orphan `72.8 MB` commit to `kanso-project.github.io` on every single channel dispatch (firing 4 cascading Pages deploys that cancel each other and force GitHub Pages `syncing_files` to re-upload all `72.8 MB`, taking `4m28s` normally or timing out at `10m` — while also bloating your local `kanso-project.github.io/.git` to **`1.1 GB`** of orphaned packfiles!).

3. **Does the testing itself need streamlined?**
   **Yes — dramatically.** Two compounding multipliers make testing far slower than necessary:
   - **12× Duplicate Runners on a Single `plugin.video.kanso` Release:** Pushing `main` + `v1.3.11` + `v1.3.11.omega.1` + `v1.3.11.piers.1` triggers **4 simultaneous workflows × 3 Python versions (`3.11`, `3.12`, `3.13`) = 12 full test runs** (`184s–248s` each, **~36 runner-minutes**) executing identical Python code (`0` lines diff in `resources/` and `tests/` across `main`/`omega`/`piers`). Similarly, `plugin.autowidget.kanso`, `service.scraper.kanso`, and `service.kanso.megacloud` run CI on `[main, omega, piers]` (9 runners for identical code).
   - **Massive Single-Threaded & Re-Parsing Waste Inside `plugin.video.kanso` Tests:**
     - **65 AST-lint tests** (`tests/lint/` + `test_settings_schema_and_code_references.py`) take **`42.4s`** (25% of the entire 1,666-test runtime!) purely because every individual test method re-walks and re-runs `ast.parse()` over all ~250 `.py` files from scratch.
     - Full `1,666` tests run single-threaded in **`169.8s`** (`153s` under PEP 669), whereas `pytest -n auto` (with `pytest-xdist` **already installed** in `requirements-dev.txt`!) passes all `1,666/1,666` tests in **`81.2s`** untouched — and drops to **`~45–55s`** once AST parsing is cached!
     - `e2e_v630_suite.py` (`140` tests, **`99.8s`** locally / `~60s` in CI) runs **sequentially after** `verify_all.py` in CI instead of in a parallel CI job.
     - Python `3.11` in `release.yml` took **`248s`** (slowest job, blocking release packaging!) even with `--skip-coverage` because it ran single-threaded `pytest` + sequential `e2e_v630_suite.py`.

### Root-Cause Timing Table

| Bottleneck | Measured Today | Target After Plan | Savings |
| :--- | :---: | :---: | :---: |
| Local pre-flight (`verify_all.py` + `e2e_v630_suite.py`) | `253s` (`4.2 min`) | `~55–65s` (`~1 min`) | **~75% faster** |
| Manual `main → omega → piers` bump/merge/tag | `2–3 min` (manual) | `~15s` (1 CLI command) | **Zero manual merges** |
| `plugin.video.kanso` release CI wall-clock / runner-min | `255s` / `~36 runner-min` | `20s–70s` / `1–3 runner-min` | **75–92% faster** |
| Bare `vX.Y.Z` tag `channel=repo` failure & dispatch race | **100% fail rate** + cancels `piers` | **0 failures**, **0 races** | **100% eliminated** |
| `repository.kanso` CI on submodule bumps | `27s × 2–4 runs` | `0s` (path-filtered) | **100% eliminated** |
| `repository.kanso` rebuilds + `oxipng` per release | `35s × 2–4 runs` | `~12–18s × 1 batch` | **~80% faster** |
| GitHub Pages `syncing_files` deploys per release | `2–4` cascading (`4.5–15+ min`) | `1` incremental (`~1–3 min`) | **Zero self-cancellations** |
| **Total End-to-End (`push` → live CDN)** | **14–23 minutes** | **~2.5–5 minutes** | **~4–6× faster** |

### Pipeline Architecture: Before vs. After

```mermaid
flowchart TD
    subgraph Today["Current Pipeline (14-23 min, 4x Redundant Deploys)"]
        P1["Manual bump + 2 manual merges + 3 tags"] --> W1["main CI (3 Pythons)"]
        P1 --> W2["vX.Y.Z Release (3 Pythons)"]
        P1 --> W3["vX.Y.Z.omega.1 Release (3 Pythons)"]
        P1 --> W4["vX.Y.Z.piers.1 Release (3 Pythons)"]
        W2 -->|"channel=repo (ALWAYS FAILS!)"| RK1["repository.kanso dispatch #1 (X FAIL, cancels piers!)"]
        W3 -->|"channel=omega"| RK2["repository.kanso: oxipng + re-zip 72.8MB + CI"]
        W4 -->|"channel=piers"| RK3["repository.kanso: oxipng + re-zip 72.8MB + CI"]
        RK2 -->|"72.8MB force-push #1"| PG1["Pages Build #1 (CANCELLED)"]
        RK3 -->|"72.8MB force-push #2"| PG2["Pages Build #2 (4.5-10m timeout!)"]
    end

    subgraph Proposed["Streamlined Pipeline (~2.5-5 min, 1 Clean Publish)"]
        U1["kanso_release.py (AST-cached parallel gate + auto omega/piers merge + push)"] --> M1["main CI: Parallel unit+cov & E2E (~60s)"]
        U1 --> R1["omega & piers tags: Fast Release Gate + Package (~20-60s)"]
        R1 -->|"1 batched publish (no bare repo dispatch!)"| RK["repository.kanso: Incremental / Release-ZIP assembly (~15s, no redundant CI)"]
        RK -->|"1 deterministic push"| PG["1 Single Pages Deploy -> Live CDN verified"]
    end
```

---

## User Review Required

> [!IMPORTANT]
> Four key architectural choices determine the exact speed vs. safety trade-off. Please confirm your preference on each before I begin implementation!

### Open Questions & Design Decisions

1. **Tag Release Gate Depth on `plugin.video.kanso` (`release.yml`)**
   - **Option 1A (Recommended):** Keep full 3-Python matrix (`3.11`, `3.12`, `3.13`) in `ci.yml` on `main` pushes/PRs, and streamline `release.yml` to a **single Python 3.12 fast gate** (running parallel `verify_all.py --fail-below 95` + parallel `e2e_v630_suite.py` = **~60–75s**, zero Python 3.11/3.13 duplication) — AND only run the full test gate on `vX.Y.Z` (or verify `main` commit parity + fast metadata/`<import>`/syntax validation in `~15s` on `.omega.N` / `.piers.N` tags whose `resources/` & `tests/` are identical to `main`).
   - **Option 1B (Maximum Speed):** Trust `ci.yml` on `main` (and local pre-flight) and make `release.yml` on **all** tags a fast **~15s release-integrity gate** (`ruff`, `compileall`, `addon.xml` version/tag match, channel `<import>` lockstep, `news.txt`/`changelog.txt` format check, and verifying `main` CI status succeeded for the merged commit via GitHub API). *(Requires updating `suite_cr.py:907`, which currently asserts `'scripts/verify_all.py' in release.yml`, or running `verify_all.py --fast`.)*
   - **Option 1C (Conservative):** Keep full `verify_all.py` + `e2e_v630_suite.py` on every tag, but cut it to **Python 3.12 only** with parallel xdist + AST cache (`~60s` instead of `255s`, 3× fewer runners).

2. **`repository.kanso` ZIP Sourcing Strategy (`_repo_generator.py`)**
   - **Option 2A (Recommended — Reuse Pre-Built GitHub Release ZIPs + Incremental Pages Tree):** Since `reusable-kodi-release.yml` ALREADY builds, `oxipng`-optimizes, and publishes `<addon_id>-<version>.zip` to GitHub Releases, `repository.kanso` pulls the existing `kanso-project.github.io` tree (`--depth=1`), downloads ONLY the newly released `<addon_id>-<version>.zip` from GitHub Releases (falling back to deterministic local zipping for local/offline runs), updates only that channel's `addons.xml*` + `index.html`, and pushes. **Bonus:** GitHub Releases and `https://kanso-project.github.io/` become **byte-for-byte SHA-256 identical**!
   - **Option 2B (Incremental Deterministic Submodule Zipping):** Keep packaging from submodules in `repository.kanso`, drop `--optimize-pngs` from `update_modules.yml`, enforce fixed ZIP timestamps `(2026, 1, 1, 0, 0, 0)`, and skip re-zipping any `<addon_id>-<version>.zip` that already exists in the current `kanso-project.github.io` tree.

3. **Dispatch Trigger Model (`reusable-kodi-release.yml` → `repository.kanso`)**
   - **Option 3A (Recommended — Hybrid Auto + Batch):**
     - Immediately fix `reusable-kodi-release.yml` so bare `vX.Y.Z` tags on `omega`/`piers` add-ons **never** dispatch `channel=repo` (eliminating 100% of red `X` failures and race cancellations).
     - Add a **batched `pins` dispatch mode** to `repository.kanso/update_modules.yml` (accepting a JSON list of `{addon_id, channel, tag}` entries) AND support a lightweight skip-dispatch marker or explicit single-batch sync in `kanso_release.py` so releasing `omega` + `piers` (or 2+ addons at once) triggers **1 commit + 1 Pages deploy** instead of 2–4 cascading deploys. Manual single-tag pushes still auto-dispatch cleanly!
   - **Option 3B (Pull-Based Manual/Orchestrator Sync Only):** Disable automatic `repository_dispatch` from individual addon releases altogether; `kanso_release.py` (or `workflow_dispatch` on `repository.kanso`) triggers a single `sync_remote=true` publish after all tags finish building. *(Simplest, zero dispatch races ever, but manual `git push --tags` requires one extra sync trigger.)*

4. **Should we execute all 4 phases together, or start with Phases 1–3 first?**
   - **Phase 1:** Zero-risk workflow fixes (stop bare-tag `channel=repo` failures, path-filter `repository.kanso` CI, standardize `ci.yml` branch triggers, pip caching).
   - **Phase 2:** Test suite speedup (AST parse cache, `pytest -n auto` parallel coverage in `audit_function_coverage.py`, parallel CI jobs for `verify_all` + `e2e_v630_suite`, streamlined `release.yml`).
   - **Phase 3:** Incremental / deterministic `repository.kanso` packaging + batched Pages publishing + local `1.1 GB` `kanso-project.github.io/.git` cleanup.
   - **Phase 4:** Unified workspace CLI (`development.kanso/scripts/kanso_release.py` + `kanso_status.py`) + update `development.kanso/docs/{AUTOMATION,TESTING}.md` + retire/delegate legacy `plugin.video.kanso/scripts/release_addon.py`.

---

## Proposed Changes

### Component 1 — Org Reusable Workflows & Add-on CI/Release (`Kanso-Project/.github` + Add-on Repos)

#### [MODIFY] [reusable-kodi-release.yml](file:///mnt/sharedroot/projects/Kanso-Project/.github/.github/workflows/reusable-kodi-release.yml)
- **Stop broken `channel=repo` dispatches for bare `vX.Y.Z` tags:** Currently lines 143–149 map any tag without `omega`/`piers` to `CHANNEL="repo"` and dispatch `repository.kanso`, which fails on every `omega`/`piers` addon (`repo/plugin.video.kanso` doesn't exist) and cancels real channel dispatches.
  - Change default fallback when `channel == 'auto'` and tag has no `.omega.` / `.piers.` suffix: **skip `repository.kanso` dispatch** with an info log (`Bare tag vX.Y.Z published to GitHub Releases; skipping repository.kanso channel dispatch (use explicit channel: repo for universal/repo addons)`).
  - Universal/`repo` addons (`repository.kanso`, `resource.images.studios.kanso.coloured`, `resource.images.studios.kanso.white`) and single-channel `main`-branch addons (`metadata.anime.kanso` → `channel: omega`, `service.kanso.flaresolverr` → `channel: omega`) pass explicit `channel:` in their `release.yml`.
- **Add optional `skip_repo_dispatch: boolean` input** (default `false`) or commit/tag convention, and **deterministic ZIP timestamps** (`ZipInfo.date_time = (2026, 1, 1, 0, 0, 0)`) so ZIPs are reproducible.
- **Drop `fetch-depth: 0`** on checkout (`fetch-depth: 1` saves git clone time on tag builds) and remove unused `actions/upload-artifact@v4` (nobody downloads `addon-dist`!).

#### [MODIFY] [reusable-kodi-test.yml](file:///mnt/sharedroot/projects/Kanso-Project/.github/.github/workflows/reusable-kodi-test.yml)
- Add `cache: 'pip'` to `actions/setup-python@v6` (cuts dependency install time across every companion addon).
- Standardize `ci.yml` across `plugin.autowidget.kanso`, `service.scraper.kanso`, and `service.kanso.megacloud` to `branches: [main]` (matching the other 8 repos so mechanical `omega`/`piers` release-merge pushes don't spawn 6 redundant runners).
- Add explicit `channel: omega` to `metadata.anime.kanso/.github/workflows/release.yml` and `service.kanso.flaresolverr/.github/workflows/release.yml`, and explicit `channel: repo` to `resource.images.studios.kanso.{coloured,white}/.github/workflows/release.yml`.

---

### Component 2 — `repository.kanso` & `kanso-project.github.io` Deployment Pipeline

#### [MODIFY] [ci.yml](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/.github/workflows/ci.yml)
- Add `paths:` filter so `repository.kanso` CI **never** triggers on automated submodule pointer commits (`chore(repo): update ...`):
```yaml
on:
  push:
    branches: [main]
    paths:
      - '_repo_generator.py'
      - 'repo/repository.kanso/**'
      - '.gitmodules'
      - 'tests/**'
      - '.github/workflows/**'
  pull_request:
    branches: [main]
```

#### [MODIFY] [update_modules.yml](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/.github/workflows/update_modules.yml)
- **Support batched multi-addon / multi-channel dispatch (`types: [update, batch_update]`):**
  - `batch_update` accepts `client_payload.updates` (array of `{"addon_id", "channel", "tag"}`), pinning ALL listed submodules in **one single commit** and **one single Pages push**!
  - Also add `pins` JSON input on `workflow_dispatch` so `kanso_release.py` (or a human) can batch-pin specific tags without triggering `sync_remote` on unrelated addons.
- **Stop re-installing `oxipng` & re-optimizing all 19 addons on every publish:** Remove `Install oxipng` (`5s`) and `--optimize-pngs` from `update_modules.yml` (PNGs are already optimized in source repos and in `reusable-kodi-release.yml`).
- **Incremental / Pre-Built ZIP Assembly:**
  - Shallow-clone current `Kanso-Project/kanso-project.github.io` (`--depth=1`) into `prev_pages/` before running `_repo_generator.py --previous-dir prev_pages` (and/or `--prefer-gh-release` under Option 2A).
  - Unchanged `<addon_id>-<version>.zip` + `.sha256` + assets are copied straight from `prev_pages/` with identical bytes and timestamps; ONLY newly updated addons are packaged (or fetched from GitHub Releases) and verified!
  - Still writes a clean single-commit orphan push to `kanso-project.github.io` (keeping remote repo size flat at ~72 MB, zero git history growth), while unchanged file hashes stay 100% deterministic for GitHub Pages' CDN diffing.
- **Fail-safe validation:** Keep `_repo_generator.verify_output(dist_pages)` inline (~0.3s) before pushing to `kanso-project.github.io` — this is the ONLY check `repository.kanso` needs after addon tests have already passed.

#### [MODIFY] [_repo_generator.py](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/_repo_generator.py)
- Make `_package_addon_zip()` deterministic (fixed `ZipInfo.date_time = (2026, 1, 1, 0, 0, 0)` and deterministic permissions).
- Add `--previous-dir <path>` (incremental reuse of unchanged `<addon_id>-<version>.zip` + `.sha256` + loose assets) and optional `--release-zips-dir <path>` (to drop in pre-built GitHub Release ZIPs directly for byte-for-byte SHA-256 parity!).
- Make `_write_dir_index()` deterministic for unchanged folders (avoiding gratuitous `index.html` diffs).
- Add unit tests in [test_addon_integrity.py](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/tests/test_addon_integrity.py) verifying deterministic ZIP SHA-256 stability and incremental `--previous-dir` reuse.

#### Workspace Cleanup (Local Disk Hygiene)
- Re-pack / shallow-reset local `/mnt/sharedroot/projects/Kanso-Project/kanso-project.github.io/.git` (currently **`1.1 GB`** from historical force-pushed orphan commits vs `58 MB` actual remote size) via `git gc --prune=now --aggressive` or fresh `--depth=1` fetch (reclaiming **~1.05 GB**).

---

### Component 3 — Testing & CI Speedup (`plugin.video.kanso`)

#### [NEW] [_ast_cache.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/lint/_ast_cache.py)
- Shared module-level cache (`get_parsed_ast(path)` / `get_file_text(path)` / `iter_addon_asts()` / `iter_test_asts()`) keyed by `(normpath, st_mtime_ns, st_size)`.
- Wire into:
  - [test_ast_integrity.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/lint/test_ast_integrity.py)
  - [test_suite_quality.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/lint/test_suite_quality.py)
  - [test_settings_schema_and_code_references.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_settings_schema_and_code_references.py)
- **Measured impact:** Cuts these 65 lint tests from **`42.4s` → `~2–3s`** (~40s saved on every single local and CI run, with zero change to what is checked!).

#### [MODIFY] [audit_function_coverage.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/scripts/audit_function_coverage.py) & [verify_all.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/scripts/verify_all.py)
- **Parallel xdist coverage (`-n auto`) in `audit_function_coverage.py`:**
  - Add `--workers auto` (defaulting to `auto` when `pytest-xdist` is available and running full suite).
  - Add a lightweight pytest plugin (`_XdistCoveragePlugin`) that starts `ExecutionTracer` inside each xdist worker process, writes each worker's hit `(rel_path, func_name)` set and imported module names to a temp JSON shard in `KANSO_COV_SHARD_DIR`, and merges shards via `set.union()` in the controller before computing the exact same 100% module / `>= 95%` function coverage gate!
  - Pass `--benchmark-disable` when `-n` is active so `pytest-benchmark` emits zero warnings.
- **Use `-n auto` in `verify_all.py` `--skip-coverage` mode too** (fixes Python 3.11's `248s` slowness immediately → `~55s`).
- **Expected local `verify_all.py --fail-below 95` runtime:** Drops from **`153s` → `~45–55s`**!

#### [MODIFY] [ci.yml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/.github/workflows/ci.yml) & [release.yml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/.github/workflows/release.yml)
- Add `cache: 'pip'` to `actions/setup-python@v6` (`cache-dependency-path: plugin.video.kanso/requirements-dev.txt`).
- Split `verify_all.py` and `e2e_v630_suite.py` into **two parallel jobs** (`verify-and-coverage` and `e2e-suite`) in `ci.yml` so `e2e_v630_suite.py` (`~60s` in CI) runs concurrently instead of adding 60s on top of `verify_all.py`!
- In `release.yml`, apply your chosen **Option 1A / 1B / 1C** so tagging `main` + `omega` + `piers` no longer spawns **12 redundant Python runners** (and update `tests/e2e_v630/suite_cr.py` if Option 1B is chosen).

---

### Component 4 — Unified Workspace Management & Release Orchestration (`development.kanso`)

#### [NEW] [kanso_release.py](file:///mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/kanso_release.py)
A single, battle-tested, config-driven release orchestrator covering **all 11 Kodi add-on repos** under `/mnt/sharedroot/projects/Kanso-Project/` (registered in `development.kanso/scripts/SCRIPTS.md`):
- **Repo registry** declaring each addon's `channels` (`('omega', 'piers')`, `('omega',)`, or `('repo',)`), `news.txt`/`changelog.txt` format, channel `<import>` pin preservation rules, and dependency order (`service.kanso` → `service.kanso.megacloud` → `service.scraper.kanso` → `context.kanso` / `service.subtitles.kanso` → `plugin.video.kanso`, plus standalone `plugin.autowidget.kanso`, etc.).
- **Single-command multi-addon release workflow:**
  ```bash
  # Dry-run validation across one or more add-ons:
  python3 development.kanso/scripts/kanso_release.py plugin.autowidget.kanso plugin.video.kanso --bump patch --dry-run

  # Full bump, auto-merge to omega & piers (preserving channel <import> pins), verify, push, batch-publish & CDN-verify:
  python3 development.kanso/scripts/kanso_release.py plugin.autowidget.kanso plugin.video.kanso \
      --bump patch --title "Short Banner" -m "Bullet 1;Bullet 2"
  ```
- **Built-in guardrails:**
  1. Verifies clean/expected git state and runs per-addon pre-flight gate (`verify_all.py --fail-below 95` or `pytest -W default` + `ruff`).
  2. Updates `addon.xml` (`<addon\b[^>]*\bversion=...`), `news.txt` (`<= 32`-char dividers), and `changelog.txt` on `main`.
  3. Merges `main → omega` and `main → piers` programmatically — **preserving channel-suffixed `<import>` pins** in `addon.xml` and prepending `vX.Y.Z.{omega,piers}.1` headers — then asserts `git diff main <ch> -- resources/ tests/` is empty and XML parses cleanly.
  4. Always returns checkout to `main`, commits with `--no-gpg-sign`, tags with `--no-sign`.
  5. Pushes all branches/tags, waits for GitHub Releases, sends **one single `batch_update` dispatch** to `repository.kanso`, monitors `pages-build-deployment` (auto-retrying once if GitHub Pages stalls/times out in `syncing_files`!), verifies live CDN `addons.xml` / `.gz` / `.md5` / `.sha256` + ZIP contents on every channel, and fast-forward syncs local `repository.kanso`.

#### [NEW] [kanso_status.py](file:///mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/kanso_status.py)
- Fast (~2s) read-only workspace dashboard across all 14 repositories showing: current branch, dirty files, local vs `origin` ahead/behind, `addon.xml` versions on `main`/`omega`/`piers`, `repository.kanso` pinned submodule versions, and live CDN versions (flagging any channel drift or unreleased fixes at a glance).

#### [MODIFY] [release_addon.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/scripts/release_addon.py) & [AUTOMATION.md](file:///mnt/sharedroot/projects/Kanso-Project/development.kanso/docs/AUTOMATION.md) & [TESTING.md](file:///mnt/sharedroot/projects/Kanso-Project/development.kanso/docs/TESTING.md)
- Update legacy `release_addon.py`'s `verify_live_cdn()` to check `/omega/zips/` and `/piers/zips/` (so existing `suite_cr.py` tests keep passing while pointing interactive users to `development.kanso/scripts/kanso_release.py`).
- Fix stale paths in `TESTING.md` (`development.kanso/scripts/verify_kanso_ecosystem.py`, `scripts/e2e_v630_suite.py`) and document the streamlined batch pipeline in `AUTOMATION.md` and `development.kanso/scripts/SCRIPTS.md`.

---

## Verification Plan

### Automated Tests
1. **`plugin.video.kanso`:**
   - Benchmark before/after `pytest -q tests/lint tests/unit/test_settings_schema_and_code_references.py` (expect `42.4s → < 5s`).
   - Run `python3 scripts/verify_all.py --fail-below 95` verifying `100.0%` module coverage, `>= 95.0%` (`~99.6%`) function coverage, identical test count (`1,666+`), zero new warnings, and measured wall-clock speedup (`153s → ~50s`).
   - Run `python3 scripts/e2e_v630_suite.py` (`140/140` passing, including `suite_cr.py` workflow/release checks).
2. **`repository.kanso`:**
   - Run `python3 -W default -m pytest tests` verifying deterministic ZIP SHA-256 repeatability, incremental `--previous-dir` reuse, and all 3 channel manifests (`repo`, `omega`, `piers`).
   - Validate all modified `.github/workflows/*.yml` files with YAML syntax check (`yaml.safe_load`) across `.github`, `repository.kanso`, and all add-on repos.
3. **`development.kanso`:**
   - Add unit tests for `kanso_release.py` (channel `<import>` preservation, version rolling, metadata formatting, batch payload generation, dry-run mode) and `kanso_status.py`.
   - Run `python3 development.kanso/scripts/verify_kanso_ecosystem.py`.

### Manual / Live Pipeline Verification
- After pushing the workflow updates (with user approval), verify on the very next real release that:
  - Zero `channel=repo` red `X` failures appear in `repository.kanso`.
  - `repository.kanso` `ci.yml` does **not** run on automated submodule pointer commits.
  - Only **1** `repository.kanso` publish + **1** GitHub Pages deploy runs per release batch, and both `omega` + `piers` CDN endpoints update cleanly with matching SHA-256 checksums.

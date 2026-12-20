---
name: kanso-release-and-verification
description: >-
  Multi-channel Kanso-Project verification gate and GitHub Actions release runbook
  for plugin.video.kanso and all companion repos (service.scraper.kanso, service.kanso,
  service.kanso.megacloud, service.subtitles.kanso, context.kanso, plugin.autowidget.kanso,
  repository.kanso, and kanso-project.github.io) via kanso_release.py, kanso_status.py,
  batched repository_dispatch (batch_update), incremental Pages assembly, and live
  CDN SHA-256 verification.
---

# Kanso-Project Multi-Channel Verification & Release Runbook

Never push code or modify live Kodi test devices. Every release flows exclusively through GitHub Actions (`v*` tag -> GitHub Releases -> `repository_dispatch` to `repository.kanso` -> incremental orphan Pages deploy to `https://kanso-project.github.io/`).

## 1. Primary Single-Command Release Orchestrator (`kanso_release.py`)

Run from `<workspace-root>/`. Always inspect workspace & live CDN state first:
```bash
python3 development.kanso/scripts/kanso_status.py
```

Then run a dry-run and release via **`kanso_release.py`** (positional add-on IDs; automatically sorted bottom-up across `omega`, `piers`, and `repo` channels):
```bash
python3 development.kanso/scripts/kanso_release.py \
  --bump patch \
  --title "<Short Banner <=32 chars>" \
  -m "Highlight 1; Highlight 2" \
  --dry-run \
  service.scraper.kanso plugin.video.kanso
```
Remove `--dry-run` to execute the full pipeline. For **multi-addon releases with distinct changelogs** that should still land in **one** batched `repository.kanso` publish:
1. Run `kanso_release.py --bump patch --no-push --title "..." -m "..." <addon_a>` (channel tags carry `[skip-repo-dispatch]`), then push `<addon_a>` `main omega piers vX.Y.Z vX.Y.Z.omega.1 vX.Y.Z.piers.1`.
2. Run `kanso_release.py --bump patch --title "..." -m "..." --include-published <addon_a>:omega:vX.Y.Z.omega.1 --include-published <addon_a>:piers:vX.Y.Z.piers.1 <addon_b> <addon_c>` so all channel targets publish together in one `batch_update` and one Pages deploy.

`kanso_release.py` automatically:
1. Sorts requested addons in strict bottom-up dependency order (`service.kanso` / `service.kanso.megacloud` / `service.scraper.kanso` / `context.kanso` / `service.subtitles.kanso` / `plugin.autowidget.kanso` -> `plugin.video.kanso` last).
2. Runs per-repo pre-flight gates (`verify_all.py --fail-below 95` for `plugin.video.kanso`; `ruff`, `pytest`, `compileall` for standalone repos) plus `run_doc_preflight()` (`verify_kanso_ecosystem.py --repo ...` + `render_ecosystem_docs.py --check`, bypassable only via `--skip-doc-check`).
3. Rolls versions cleanly (never reuses tags/versions; URL-safe `.omega.N` / `.piers.N` suffixes, never `+`), targeting `<addon\b[^>]*\bversion="[^"]+"` (`count=1`), syncing `changelog.txt` (`Changelog v<ver>`) and `news.txt` (`=`/`-` dividers `<= 32` chars), and trimming `addon.xml` `<news>` under Kodi's `1,500`-char cap (`plugin.autowidget.kanso`).
4. Merges `main` into `omega`/`piers` while preserving every channel-pinned companion `<import addon="..." version="X.Y.Z.{omega,piers}.N"/>` in `addon.xml`, committing with `--no-gpg-sign` and tagging with `--no-sign`. **Watch for channel `changelog.txt` drift:** if `main`'s `changelog.txt` was scrubbed (e.g., portability lint), verify `omega`/`piers` `changelog.txt` carries no stale pre-scrub lines before pushing tags (or verify with `verify_all.py --fast` on channel branches).
5. Batches multi-addon/multi-channel releases using `[skip-repo-dispatch]` tag markers, waits for all addon Release workflows to publish GitHub Releases, then sends **one** `repository_dispatch` (`types: [batch_update]`) to `repository.kanso` so all channels land in a single commit and single GitHub Pages deploy.
6. Verifies live CDN `addons.xml` MD5 and ZIP `addon.xml` parity across all channels, auto-retrying stalled or errored GitHub Pages builds via `/pages/builds/latest` + `POST repos/Kanso-Project/kanso-project.github.io/pages/builds`, and pulls + syncs `repository.kanso` submodules.

## 2. Pipeline Architecture & Invariants

- **Incremental Pages Assembly (`repository.kanso`):** `update_modules.yml` shallow-clones `kanso-project.github.io` into `prev_pages` and runs `python3 _repo_generator.py --previous-dir prev_pages --prefer-gh-release --output-dir dist_pages`. Unchanged addon ZIPs are reused directly (~1s assembly), updated addons adopt the exact verified GitHub Release ZIP (byte-for-byte SHA-256 parity with deterministic timestamps), and `oxipng` is NOT re-run on deploy (pre-optimize PNGs once in source repos).
- **Path-Filtered & Main-Only CI:** `repository.kanso` `ci.yml` is path-filtered so automated submodule pointer bumps never trigger redundant CI. Addon `ci.yml` workflows run on `main` only (no redundant CI on `omega`/`piers` merge pushes).
- **Smart-Classified `plugin.video.kanso` `release.yml`:** Single Python 3.12 gate with a `classify` job (`git diff --quiet origin/main HEAD -- default.py resources/ tests/ scripts/`). Mechanical `.omega.N`/`.piers.N` merges run the fast gate (`verify_all.py --fast` + `release_addon.py --dry-run --skip-tests`, ~20s); bare `vX.Y.Z` tags and diverged channel hotfixes run full parallel `verify_all.py --fail-below 95` + `e2e_v630_suite.py`.
- **New Add-on Registration:** For brand-new add-ons only, register `omega/<addon_id>` (`branch = omega`) and `piers/<addon_id>` (`branch = piers`) submodules in `repository.kanso`, update `tests/test_addon_integrity.py`, commit (`--no-gpg-sign`), and push `main` *before* tagging the add-on.
- **Extension Order & `Textures13.db` Cache Busting:** Multi-role module add-ons MUST place `xbmc.service` or `xbmc.python.pluginsource` **before** `xbmc.python.module`, keep root entrypoints outside `lib/`, and point `<assets>` to a new filename whenever replacing artwork post-initial release.

## 3. Manual Fallback & Emergency Recovery

If performing a manual single-repo release or recovering a stalled Pages deploy:
1. Validate channel lockstep metadata on `omega` and `piers` before tagging `plugin.video.kanso`:
   ```bash
   python3 -m pytest -q tests/e2e_v630/suite_cr.py -k "news_txt or test_abi_t2_tri_addon_version_lockstep or test_cr04_t1_release_addon_dry_run"
   ```
2. Trigger a manual batched Pages publish if needed:
   ```bash
   gh workflow run update_modules.yml -R Kanso-Project/repository.kanso -f pins='[{"addon":"plugin.video.kanso","channel":"omega"},{"addon":"plugin.video.kanso","channel":"piers"}]'
   ```
3. Diagnose and re-trigger a stalled (`status: "building"` with no Actions run) or failed GitHub Pages deploy:
   ```bash
   gh api repos/Kanso-Project/kanso-project.github.io/pages/builds/latest --jq '{status, commit, created_at, updated_at, error}'
   gh api -X POST repos/Kanso-Project/kanso-project.github.io/pages/builds
   ```
4. Sync local mirrors (including `repository.kanso` submodules) and verify ecosystem parity (from `<workspace-root>/`):
   ```bash
   git -C repository.kanso pull --ff-only origin main
   git -C repository.kanso submodule update --init
   git -C kanso-project.github.io fetch origin main && \
     git -C kanso-project.github.io reset --hard origin/main
   python3 development.kanso/scripts/kanso_status.py --cdn
   python3 development.kanso/scripts/verify_kanso_ecosystem.py --checks-only
   ```

## 4. Archival & References

- Archive all Kanso plans and walkthroughs inside `development.kanso/plans/YYYY-MM-DD/<subproject>/` (using portable placeholders only), catalog them in `development.kanso/plans/INDEX.md`, commit (`--no-gpg-sign` if required by your environment), and push to `Kanso-Project/development.kanso`.
- Pipeline specification: [docs/AUTOMATION.md](../../../docs/AUTOMATION.md)
- Testing & gate policy: [docs/TESTING.md](../../../docs/TESTING.md)

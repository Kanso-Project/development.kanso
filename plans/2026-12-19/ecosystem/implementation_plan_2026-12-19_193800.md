# Kanso-Project Org Security, Remote Metadata Sync, Backlog Cleanup & Companion CI Smoke-Test — Implementation Plan

## Goal Description

Execute four focused governance, security, and live CI verification tasks across the **Kanso-Project** GitHub organization and workspace:

1. **Enable GitHub Secret Scanning + Push Protection org-wide** across all 16 public `Kanso-Project` repositories (and org new-repo defaults) without enabling CodeQL, and **refresh remote GitHub About descriptions, homepages, topics, and standardized labels** via `development.kanso/scripts/sync_github_org.py` (fixing `development.kanso`'s stale pre-public description and clarifying `service.kanso.flaresolverr`'s Experimental Linux-only PoC status).
2. **Close stale roadmap items:**
   - Close **`Kanso-Project/development.kanso#1`** (*Promote `metadata.anime.kanso`, `flaresolverr`, and `megacloud` to Kodi 22 (Piers)*) via GitHub REST API (`state=closed`, `state_reason=completed`).
   - Prune already-shipped item `#4` (`v1.1.0 Internal Code Symbol Cleanup`) from `development.kanso/docs/IDEAS_AND_ROADMAP.md` and renumber active initiatives `1`–`6`.
3. **Live smoke-test of `.github/.github/workflows/reusable-kodi-test.yml` (`Verify Docs, Portability & Trigger Advisory`)** on `Kanso-Project/service.kanso` by adding `workflow_dispatch:` to `service.kanso/.github/workflows/ci.yml`, pushing `service.kanso/main`, and verifying the live Python `3.12` step logs end-to-end.

---

## Proposed Changes

1. **`development.kanso/scripts/sync_github_org.py`:**
   - Update `service.kanso.flaresolverr` About description to reflect *Experimental Linux-only FlareSolverr Kodi service PoC (not recommended for Android TV production)*.
   - Add `--dry-run`, `--sync-security`, `--only-security`, and `--skip-labels` CLI flags plus injectable `runner` for offline testing.
   - Implement `sync_secret_scanning()` enabling `secret_scanning` and `secret_scanning_push_protection` on org new-repo defaults (`PATCH /orgs/Kanso-Project`, tolerating Code Security Configuration precedence cleanly) and verifying `"enabled"` status across all 16 public repositories (`PATCH /repos/Kanso-Project/<repo>`).
2. **`development.kanso/tests/test_sync_github_org.py`:**
   - Add 9 hermetic offline unit tests (`2:1` negative/edge-to-happy ratio, mocked `runner`, zero live network calls).
3. **`development.kanso/scripts/SCRIPTS.md` & `development.kanso/docs/AUTOMATION.md`:**
   - Document `sync_github_org.py --sync-security` flags and org secret-scanning automation.
4. **`development.kanso/docs/IDEAS_AND_ROADMAP.md` & `Kanso-Project/development.kanso#1`:**
   - Remove shipped item `#4` and close `development.kanso#1` (`completed`) via REST API.
5. **`service.kanso/.github/workflows/ci.yml`:**
   - Add `workflow_dispatch:` under `on:` to allow manual CI triggers and smoke-test the live `reusable-kodi-test.yml` doc/portability hook.

---

## Verification Plan

- Offline unit tests (`pytest development.kanso/tests service.kanso/tests -v`), `ruff`, `check_doc_triggers.py --mode strict`, and `verify_kanso_ecosystem.py --checks-only`.
- Live GitHub REST API verification confirming `16 / 16` repos report `secret_scanning: enabled`, `secret_scanning_push_protection: enabled`, updated descriptions, and `development.kanso#1` `state=closed`.
- Live GitHub Actions inspection of `Kanso-Project/service.kanso` `CI` job logs for `Verify Docs, Portability & Trigger Advisory`.
- Post-archive `verify_kanso_ecosystem.py --checks-only` and `kanso_status.py` pass.

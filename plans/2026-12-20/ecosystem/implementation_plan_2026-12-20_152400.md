# Implementation Plan: Centralized Monitoring & Manual Workflow Control Plane (`development.kanso`)

## Goal Description

Build a single, self-contained **operations console** inside `Kanso-Project/development.kanso` GitHub Actions (backed by reusable pure-Python scripts in `development.kanso/scripts/`) so developers can monitor all 17 repositories, trigger standalone tests or companion workflows, and safely roll new versions from `main` without hopping across 17 repository tabs or memorizing CLI commands.

This builds directly on existing infrastructure with **zero duplicated release/verification logic**:
- Reuses org-level secret `KANSO_REPO_TOKEN` for cross-repo dispatch, status polling, and release pushes.
- Reuses `kanso_release.py`, `kanso_status.py`, `verify_kanso_ecosystem.py`, `render_ecosystem_docs.py`, `sync_github_org.py`, and `setup_workspace.py`.
- Follows all `development.kanso/AGENTS.md` security & portability invariants: every `${{ ... }}` passed via step `env:`, Node 24 action majors (`@v6`/`@v7`/`@v8`, `cache@v5`), `dry_run: true` defaults on mutating workflows, zero private paths/LAN IPs, and zero secrets echoed or embedded in git URLs.

---

## Proposed Changes

### Component 1 — Reusable Monitoring & WebExt Release Scripts (`development.kanso/scripts/`)
- **`scripts/kanso_dashboard.py`:** Pure Python stdlib script classifying unreleased commits (`code` vs `docs/ci-only`) since the latest reachable `v*` tag, querying optional `--cdn`, `--ci`, `--issues`, `--hygiene`, emitting console table, Markdown (`--markdown`), JSON (`--json`), `--unreleased-targets`, and `--fail-on-drift`.
- **`scripts/release_webext.py`:** Safe version bumper & tagger for `gatecrasher-webext` (`src/manifest.base.json` + JS/pytest/build pre-flight + tag push triggering AMO/CRX3 `release.yml`).

### Component 2 — Central GitHub Actions Control Plane (`development.kanso/.github/workflows/`)
- **`ecosystem-dashboard.yml`:** `cron: '0 */6 * * *'` + `workflow_dispatch` (`update_issue`, `fail_on_drift`, `include_docs_only`); writes 17-repo matrix to `$GITHUB_STEP_SUMMARY` and updates the single pinned issue `Kanso Ecosystem Status Dashboard` in-place.
- **`dispatch-workflows.yml`:** `workflow_dispatch` hub supporting `run-ci-single`, `run-ci-all`, `run-doc-sync-check`, `run-drift-audit`, `run-dashboard`, `rebuild-anime-db`, `sync-repo-pages`, `run-megacloud-autobuild`, and `sync-github-org` (`dry_run: true` default), plus optional `wait_for_completion`.
- **`manual-release.yml`:** `workflow_dispatch` orchestrator reusing `kanso_release.py` and `release_webext.py`, supporting `targets=auto-unreleased`, `bump`/`explicit_version`, auto-generated commit highlights, and defaulting safely to `dry_run: true`.

### Component 3 — Enable `workflow_dispatch:` on Remaining 11 `ci.yml` Workflows
- `context.kanso`, `gatecrasher-webext`, `metadata.anime.kanso`, `plugin.autowidget.kanso`, `repository.kanso`, `resource.images.studios.kanso.{coloured,white}`, `service.kanso.gatecrasher`, `service.kanso.megacloud`, `service.scraper.kanso`, `service.subtitles.kanso`.

### Component 4 — Offline Unit Tests & Documentation
- `tests/test_kanso_dashboard.py` (unreleased classification, rendering, `release_webext.py`, workflow linter + `dry_run: true` defaults).
- Update `scripts/SCRIPTS.md`, `docs/AUTOMATION.md` (Section 4), and `README.md`.

---

## Verification Plan
- `yaml.safe_load` across all 14 new/modified workflows.
- `verify_kanso_ecosystem.py --checks-only` (`failures=0`, `warnings=12`, `pragmas=0`).
- `render_ecosystem_docs.py --check` & `check_doc_triggers.py --mode strict`.
- `pytest -W default development.kanso/tests`.
- Local `kanso_dashboard.py --cdn --ci --issues --hygiene` smoke test.
- Live `workflow_dispatch` smoke tests across `ecosystem-dashboard.yml`, `dispatch-workflows.yml`, and `manual-release.yml` (`dry_run: true`).

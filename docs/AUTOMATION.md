# Kanso-Project CI/CD & Release Automation (`docs/AUTOMATION.md`)

## 1. Streamlined GitHub-Native Multi-Channel Release Pipeline

Every add-on repository uses tag-driven releases (`v*`) via `.github/workflows/release.yml` (backed by shared reusable workflows in `Kanso-Project/.github`):

1. **Branch CI (`ci.yml` on `main` only):**
   - Full Python `3.11`, `3.12`, and `3.13` verification with pip caching (`actions/cache` / `setup-python` `cache: pip`).
   - `plugin.video.kanso` runs `verify_all.py --fail-below 95 --workers auto` (AST-cached lints + parallel `pytest-xdist` PEP 669 coverage) and `e2e_v630_suite.py` in **parallel jobs** so E2E runtime never stacks on top of unit tests.
   - Mechanical `omega`/`piers` channel merges do not re-trigger `ci.yml`.
2. **Fast Tag Release Gate (`release.yml`):**
   - `plugin.video.kanso` detects whether a channel tag (`.omega.N` / `.piers.N`) has zero code/test diff vs `origin/main`:
     - **Mechanical channel merge:** runs single-Python `3.12` fast gate (`verify_all.py --fast` + `release_addon.py --dry-run --skip-tests` metadata/`<import>` parity, ~15–20s).
     - **Bare `vX.Y.Z` tag or diverged channel hotfix:** runs full single-Python `3.12` parallel `verify_all.py --fail-below 95 --workers auto` + `e2e_v630_suite.py`.
3. **Deterministic Asset Optimization & GitHub Release (`reusable-kodi-release.yml`):**
   - Copies runtime files into a clean stage directory (excluding `tests/`, `docs/`, `teamwork/`, `scratch/`, `__pycache__/`), optimizes PNGs with `oxipng -o 4 --strip safe`, builds a **deterministic** `<addon_id>-<version>.zip` (fixed ZIP timestamps & sorted entries), and publishes ZIP + `SHA256SUMS.txt` + `MD5SUMS.txt` to GitHub Releases.
   - **Zero bare-tag `channel=repo` errors:** Bare `vX.Y.Z` tags on `omega`/`piers` add-ons publish to GitHub Releases only and skip `repository.kanso` dispatch (universal/repo add-ons declare explicit `channel: repo`). Tags annotated with `[skip-repo-dispatch]` skip individual dispatch so multi-addon/multi-channel releases publish in a single batch.
4. **Incremental Batched Aggregator (`repository.kanso` → `kanso-project.github.io`):**
   - `repository.kanso/.github/workflows/update_modules.yml` accepts both single `update` and batched `batch_update` dispatches (plus `workflow_dispatch` `pins` JSON), committing all updated submodule pointers in **one commit** and **one Pages deploy**.
   - `repository.kanso/.github/workflows/ci.yml` is **path-filtered** so automated submodule pointer commits never trigger redundant CI runs.
   - `_repo_generator.py --previous-dir prev_pages --prefer-gh-release` reuses unchanged add-on ZIPs verbatim from the current `kanso-project.github.io` tree and downloads newly released ZIPs directly from GitHub Releases (byte-for-byte SHA-256 parity with GitHub Releases, deterministic local zip fallback when offline), validates `addons.xml.gz` + `.sha256` + ZIPs inline, and deploys a zero-bloat orphan build to `https://kanso-project.github.io/`.

---

## 2. Unified Workspace Release & Status CLIs

Run from `<workspace-root>/`:
- **Workspace & CDN Parity Dashboard:**
  ```bash
  python3 development.kanso/scripts/kanso_status.py --cdn
  ```
- **Multi-Addon / Multi-Channel Release Orchestrator:**
  ```bash
  python3 development.kanso/scripts/kanso_release.py plugin.autowidget.kanso plugin.video.kanso \
      --bump patch --title "Short Banner" -m "Highlight 1;Highlight 2"
  ```
  Automatically runs pre-flight gates, bumps `main`, merges `main -> omega/piers` while preserving channel-pinned `<import>` versions, verifies zero code drift, pushes `[skip-repo-dispatch]` tags, sends **one `batch_update` dispatch** to `repository.kanso`, monitors GitHub Pages (with automatic retry on stall), verifies live CDN ZIPs, and syncs local `repository.kanso`.

---

## 3. Automated Dependency, DB & Continuous Doc-Sync Pipelines

- **Dependabot & Secret Scanning:** Every repo includes `.github/dependabot.yml` for GitHub Actions updates + auto-merge for minor/patch action bumps. Org metadata, labels, and GitHub Secret Scanning + Push Protection are synchronized idempotently via `python3 development.kanso/scripts/sync_github_org.py --sync-security`.
- **`database.anime.kanso`:** Runs daily at `06:00 UTC` via `.github/workflows/update-mappings.yml` to harvest all 15 sources, correlate/validate `anime_mappings.db` + `anime_metadata.db`, publish to `latest` + dated release tags, and refresh `README.md` metrics automatically.
- **`gatecrasher-webext`:** Tag-driven (`v*`) `.github/workflows/release.yml` validates JS + pytest + `web-ext lint --self-hosted`, signs the Firefox `.xpi` via Mozilla AMO unlisted channel (`AMO_JWT_ISSUER` / `AMO_JWT_SECRET`, with resumable `scripts/amo_fetch_signed.py`), optionally packs the Chrome CRX3 (`CHROME_CRX_PRIVATE_KEY`) alongside the unpacked `.zip`, updates `updates.json` / `updates.xml` on `main`, and publishes assets + `SHA256SUMS.txt` to GitHub Releases.
- **Continuous Documentation & Alignment Sync:**
  - **Portable Workspace Lifecycle Guard Hooks (`.agents/hooks.json`):** Tracked inside `development.kanso/.agents/` and wired to `<workspace-root>/.agents` by `setup_workspace.py` (alongside all shared skills in `.agents/skills/`, with zero user-profile config). `hooks/guard.py` mechanically blocks live-device mutations, manual Kodi add-on release tagging/pushing (requiring `kanso_release.py`), and `git commit`/`git push` when strict doc triggers, marker-rendered tables, `plans/INDEX.md` archival parity, modified workflow security/Node 24 checks, or portability/hygiene gates fail, and blocks turn completion (`Stop`) on unresolved dirty-repo drift or unarchived `walkthrough*.md` artifacts.
  - **Marker-Driven Tables:** `development.kanso/scripts/render_ecosystem_docs.py` (`--write` / `--check`) renders `<!-- ECOSYSTEM-CATALOG:START/END -->` and `<!-- CHANNEL-MATRIX:START/END -->` blocks across `development.kanso/README.md`, `development.kanso/WORKSPACE_AGENTS.md`, and `.github/profile/README.md`, enforced by `verify_kanso_ecosystem.py`.
  - **Per-Repo PR / Push Hook:** `.github/workflows/reusable-kodi-test.yml` runs `verify_kanso_ecosystem.py --checks-only --repo <addon_id>` and advisory `check_doc_triggers.py` on Python `3.12` (opt-out via `run_doc_checks: false`).
  - **Pre-Tag Release Gate:** `kanso_release.py` executes `run_doc_preflight()` (`verify_kanso_ecosystem.py --checks-only --repo <target>` + `render_ecosystem_docs.py --check`) prior to any version/tag mutation (emergency bypass `--skip-doc-check`).
  - **Weekly Drift Audit:** `development.kanso/.github/workflows/ecosystem-drift.yml` runs every Monday at `07:00 UTC` (and via `workflow_dispatch`), shallow-cloning all public sibling repos via `setup_workspace.py --clone-all --shallow`, running `--checks-only` + `render_ecosystem_docs.py --check` + `pytest`, and automatically opening/updating or closing the `Ecosystem Documentation & Alignment Drift Report` issue.

---

## 4. Centralized Actions Control Plane (`development.kanso`)

All routine monitoring, manual test/workflow triggers, and version rolls can be operated from **`development.kanso` → Actions** (authenticated across sibling repos via the org-level `KANSO_REPO_TOKEN` secret and `gh auth setup-git`; zero tokens in URLs and `env:`-only expressions throughout):

| Workflow | Trigger | Purpose & Key Inputs |
| :--- | :--- | :--- |
| **`ci.yml`** (*CI* — in both `development.kanso` and `.github`) | `push` / `pull_request` (`main`) + `workflow_dispatch` | Runs on every governance/template commit: `ruff`, `compileall`, CMS schema validation, `--checks-only --repo <repo>`, Issue Form round-trip tests (`.github`), and full `development.kanso` pytest suite. |
| **`ecosystem-dashboard.yml`** (*Ecosystem Health & Release Monitor*) | `cron: '0 */6 * * *'` + `workflow_dispatch` | Runs `scripts/kanso_dashboard.py --cdn --ci --issues --hygiene` across all 17 repos (per-workflow CI failure detection + channel-tag release reconciliation), publishes a full matrix to `$GITHUB_STEP_SUMMARY`, and updates a single pinned **`Kanso Ecosystem Status Dashboard`** issue in-place (`update_issue`, `fail_on_drift`, `include_docs_only`). |
| **`dispatch-workflows.yml`** (*Manual Workflow Trigger Hub*) | `workflow_dispatch` | One-stop trigger for `run-ci-single`, `run-ci-all` (all 15 CI repos including `development.kanso` and `.github` expose `workflow_dispatch:`), `run-doc-sync-check`, `run-drift-audit`, `run-dashboard`, `rebuild-anime-db` (`db_full_seed`), `sync-repo-pages` (`repo_channel`, `repo_sync_remote`), `run-megacloud-autobuild`, `sync-github-org` (`sync_security`, `dry_run: true` default), and `sync-project-cms` (`dry_run: true` default), with optional `wait_for_completion`. |
| **`project-sync.yml`** (*Kanso-Project CMS Sync*) | `cron: '15 */6 * * *'` + `workflow_dispatch` | Single-repo-only (`permissions: { contents: read }`, `concurrency: project-cms-sync`, `timeout-minutes: 10`) automation running `scripts/sync_project_cms.py` against [`Kanso-Project/projects/2`](https://github.com/orgs/Kanso-Project/projects/2). Defaults safely to `dry_run: true`; `force_status: true` implies `--post-status --status-cadence always`; never invokes local-only `--sync-issue-types`/`--sync-issue-fields`. |
| **`manual-release.yml`** (*Manual Release & Version Roll Orchestrator*) | `workflow_dispatch` | Rolls versions from `main` via `scripts/kanso_release.py` (Kodi add-ons, dependency-ordered + single batched `repository.kanso` publish) and `scripts/release_webext.py` (`gatecrasher-webext`). Supports `targets=auto-unreleased` (skips docs/CI-only commits unless `include_docs_only: true`), `bump` / `explicit_version`, auto-generated commit highlights when `message` is blank, and defaults safely to **`dry_run: true`**. |

---

## 5. GitHub Project #2 CMS, Native Org Issue Types & Org Issue Fields

[`Kanso-Project Management` (Project #2)](https://github.com/orgs/Kanso-Project/projects/2) is governed declaratively from [`scripts/project_cms_schema.json`](../scripts/project_cms_schema.json) (validated offline by `verify_kanso_ecosystem.py --checks-only` and `sync_project_cms.py --validate-schema`). Binding rules live in [AGENTS_GITHUB_CMS.md](AGENTS_GITHUB_CMS.md); the operational runbook is [.agents/skills/kanso-project-cms/SKILL.md](../.agents/skills/kanso-project-cms/SKILL.md). Skills over `~8,000 B` keep bulky reference material in `.agents/skills/<name>/references/` (e.g., `kanso-onn-log-review/references/concern_taxonomy.md`, `kanso-release-and-verification/references/manual_recovery.md`).

- **Local-Only Org Planning (`admin:org`, never run in CI):**
  ```bash
  python3 development.kanso/scripts/sync_github_org.py --sync-org-planning
  ```
  Reconciles all **11 native Org Issue Types** (`Task`, `Bug`, `Feature`, `Idea`, `Concern`, `Performance`, `Refactor`, `Release`, `Security`, `Docs`, `Monitor`) and **10 native Org Issue Fields** (`Priority`, `Effort`, `Start date`, `Target date`, `Channel`, `Component`, `Environment`, `Release Stage`, `Target Version`, `Concern ID` — all with `visibility: "all"` so they render read-only on public repositories and Public Project #2 while restricting writes to Triage+), checks live `in_use_count > 0` before blocking dropped options, and prints a read-only `pinnedFields` drift audit.
- **Automated Project & Issue Sync (`scripts/sync_project_cms.py` + `project-sync.yml`):**
  - Keeps **only `Status`** as a Project-scoped field (`Backlog`, `Todo`, `Blocked`, `In Progress`, `In Review / QA`, `Release Pending`, `Done`), attaches all 10 Org Issue Fields via `createProjectV2IssueField`, and writes per-issue values atomically via `setIssueFieldValue` (with `rationale` <= 280 chars).
  - Parses deterministic `### <Heading>` blocks from `.github/ISSUE_TEMPLATE/01..04-*.yml` ahead of `repo_defaults` (explicitly ignoring `### Graduation Target` so new `Concern` issues default to `Release Stage: Not Started`), auto-extracts `C-\d+` tokens into `Concern ID`, enforces native `blockedBy` dependencies (auto-block/auto-unblock + open `repo#N` refs beside stale `Blocked` > 7d items in Status Updates), recovers reopened issues (`unarchiveProjectV2Item`), handles `stateReason` (`COMPLETED` -> `Done`, `NOT_PLANNED` -> archive), auto-advances linked PRs without card duplication, and auto-stamps `Start date` (`In Progress`) / `Target date` (`Done`).
- **Future Least-Privilege GitHub App / Dedicated Token (`KANSO_PROJECT_TOKEN`):**
  `project-sync.yml` prefers `secrets.KANSO_PROJECT_TOKEN` and falls back to `secrets.KANSO_REPO_TOKEN` (requiring the `project` + `repo` scopes). When migrating off a classic PAT, install an org-owned GitHub App using `actions/create-github-app-token` with minimal permissions: `organization_projects: write`, `issues: write`, `pull_requests: read` (and optionally `organization_issue_types: write` + `organization_issue_fields: write` for local org-planning automation only).
- **UI-Only Org & Project #2 Settings (Applied & Verified on [`Project #2`](https://github.com/orgs/Kanso-Project/projects/2)):**
  - [x] **Pin Org Issue Fields to Issue Types** (`https://github.com/organizations/Kanso-Project/settings/issue-types`): all 11 Issue Types match `project_cms_schema.json` (`0` `pinnedFields` drift verified via `sync_github_org.py --only-issue-fields --dry-run`).
  - [x] **Surface built-in `Type` column** across `All Items`, `Kanban Board`, `Active Work`, and `Ideas & Backlog`.
  - [x] **Bind `Roadmap Timeline` Date fields:** `Start date` and `Target date` bound on `/views/3`.
  - [x] **Kanban WIP limits** (`/views/2`): `Blocked: 2`, `In Progress: 3`, `In Review / QA: 3`, `Release Pending: 5`.
  - [x] **Built-in Project Workflows** (`/workflows`): **`Item added to project`** -> `Status: Backlog`, **`Item reopened`** -> `Status: Todo`, **`Pull request merged`** -> `Status: Done`, and **`Auto-archive items`** (`is:closed updated:<@today-1m`) all enabled.
  - [x] **3 Native Insights Charts** (`/insights`): ***WIP by Status*** (`/insights/1`), ***Open Bugs & Concerns by Priority*** (`/insights/2`), and ***30d Burnup*** (`/insights/3?period=1M`).
  - [x] **View Tweaks:** `Slice by: Repository` (`All Items`), `Slice by: Component` (`Kanban Board`), `Group by: Repository` (`Active Work`), `Group by: Priority` (`Telemetry & Concerns`).

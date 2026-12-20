# Kanso-Project GitHub Secrets, Workflows, Release Pipeline & Project #2 CMS Rules (`docs/AGENTS_GITHUB_CMS.md`)

Supporting domain rules referenced from [AGENTS.md](../AGENTS.md) (pointer-extracted to keep the always-on rules file `<= 18,500 B`). These rules are binding exactly as if they were inline in `AGENTS.md`. Operational runbooks: [.agents/skills/kanso-project-cms/SKILL.md](../.agents/skills/kanso-project-cms/SKILL.md) and [.agents/skills/kanso-release-and-verification/SKILL.md](../.agents/skills/kanso-release-and-verification/SKILL.md). Workflow internals: [AUTOMATION.md](AUTOMATION.md).

---

## 1. Secrets, Tokens & Explicit Consent

- **No Silent Secret Uploads:** **Don't** upload a user-supplied token (e.g., one labelled `GH_TOKEN`) into GitHub Actions secrets (`gh secret set`), rename it, or mutate secret scopes/visibility without explicit user confirmation of the exact secret name and target repos. **Do** clarify first when intent is ambiguous, scope Actions secrets minimally (`--visibility selected --repos <repo>`), and never echo, log, or commit raw tokens.
- **Local-Only Org Admin Ops:** **Don't** invoke `sync_github_org.py --sync-issue-types`, `--sync-issue-fields`, or `--sync-org-planning` inside GitHub Actions (they require `admin:org`). **Do** run them locally **before** pushing `.github/ISSUE_TEMPLATE/*.yml` that reference new native `type:` names, and keep CI workflows on `KANSO_PROJECT_TOKEN || KANSO_REPO_TOKEN` (`project` + `repo` scopes only).

## 2. GitHub Actions Security, YAML Hygiene & Node 24 Parity

- **Expression & Shell Safety:** **Don't** interpolate `${{ ... }}` directly in shell `run:` blocks or write multiline strings to `$GITHUB_OUTPUT`. **Do** pass all dynamic values via step `env:`, write multiline outputs to `"$RUNNER_TEMP/..."` files, declare explicit `permissions:`, `concurrency:`, and `timeout-minutes:`, and default mutating `workflow_dispatch` inputs to `dry_run: true`.
- **YAML `#` Quoting:** **Don't** leave an unquoted `#` inside YAML scalars such as `name:` (YAML treats ` #...` as a comment, truncating `Project #2 CMS Sync` to `Project`). **Do** single-quote any scalar containing `#` (e.g., `name: 'Project #2 CMS Sync'`).
- **Node 24 Action Majors:** **Don't** pin Node 20 action majors. **Do** keep workflows on `actions/checkout@v6`, `actions/setup-python@v6`, `actions/setup-node@v6`, `actions/upload-artifact@v6`, `actions/download-artifact@v6`, `actions/cache@v5`, and `actions/github-script@v8`.
- **GitHub CLI REST Preference:** **Don't** rely on `gh issue view` when classic-Projects GraphQL deprecation errors occur. **Do** query and comment via REST (`gh api repos/Kanso-Project/<repo>/issues/<n>{,/comments}`).

## 3. 100% GitHub-Native Multi-Channel Release Pipeline

- **Tag-Driven Publishing:** **Don't** mutate `kanso-project.github.io` manually or bypass GitHub Releases. **Do** publish via `v*` tags (`reusable-kodi-release.yml` -> GitHub Releases -> `repository_dispatch` `update`/`batch_update` -> `repository.kanso` `v2.0.0` incremental `--previous-dir prev_pages --prefer-gh-release` orphan Pages deploy to `https://kanso-project.github.io/` across `repo/`, `omega/` `.omega.N`, and `piers/` `.piers.N`; never `+`).
- **Orchestrator & Dependency Order:** **Don't** release `plugin.video.kanso` before updated companion add-ons or reuse published tags/versions. **Do** use `development.kanso/scripts/kanso_release.py` (dependency order, pre-flight gates, `main -> omega/piers` merges preserving channel-suffixed `<import>` pins, `[skip-repo-dispatch]` + single `batch_update`, Pages retry, live CDN verification) and increment `.omega.N+1`/`.piers.N+1` on every release.
- **Metadata Parity:** **Don't** edit bare `version="..."` globally or let `addon.xml` `<news>` exceed `1,500` characters. **Do** target `<addon\b[^>]*\bversion="[^"]+"` (`count=1`), trim older `<news>` entries into `changelog.txt`, keep `addon.xml`, `changelog.txt`/`CHANGELOG.md`, and `news.txt` (`=`/`-` dividers `<= 32` chars) synchronized, run `git -C repository.kanso submodule update --init` after pulling post-release, and keep `requirements-dev.txt` complete in repos calling `reusable-kodi-test.yml`.

## 4. Project #2 CMS, Native Org Issue Types & Issue Fields

- **Single-Source Schema & No Duplicate Fields:** **Don't** hardcode duplicate repo lists or define custom Project fields named `Type`, `Work Type`, or matching any native Org Issue Field (`Priority`, `Effort`, `Start date`, `Target date`, `Channel`, `Component`, `Environment`, `Release Stage`, `Target Version`, `Concern ID`). **Do** drive everything from `scripts/project_cms_schema.json` + `scripts/_workspace.py`, keeping only `Status` as a Project-scoped field.
- **Verified GraphQL / REST Contracts:** Send `-H "GraphQL-Features: issue_types,issue_fields,sub_issues"` on GraphQL calls:
  - `UpdateProjectV2ViewInput` takes `{ viewId, name, layout, filter, ... }` — **no `projectId`**.
  - `view.visibleFields` returns fields in creation order and rewrites `PVTSSF_*` to `PVTF_*` under `ProjectV2FieldCommon` — diff by **field-name set** to keep `mutations=0` idempotency.
  - Resolve Org Issue Field option catalogs strictly from `organization.issueFields` (never `ProjectV2SingleSelectField.options`).
  - Built-in `Type` (`ISSUE_TYPE`) is omitted from `projectV2.fields` even when enabled in the UI; omit it from `visibleFieldIds` gracefully without clobbering the UI setting.
- **Concern Intake & PR Linkage:** **Don't** map `### Graduation Target` from Issue Forms into `Release Stage`, or use `Closes #N` on PRs fixing `Concern` issues still awaiting `PRODUCTION_CONFIRMED` telemetry. **Do** default new `Concern` issues to `Release Stage: Not Started` and use **`Refs #N`** on their PRs.

## 5. GitHub UI-Only Settings via Isolated Browser

- **API Boundary:** GitHub exposes no write API for `issueTypes.pinnedFields`, `Type` column visibility, Roadmap `Date fields`, Kanban WIP limits, built-in Project Workflows, `Slice by`/`Group by` view tweaks, or Insights charts. **Don't** hand these back to the user as a manual checklist when they have asked for completion. **Do** offer browser completion.
- **Isolated Browser Workflow:** **Do** launch Chromium with an isolated temp profile (`chmod 700`, inside the session scratch dir) and CDP bound to `127.0.0.1`, let the user sign in interactively (never handle their credentials), verify every saved UI state (including named charts via the `[role="dialog"] input[name="chartName"]` modal outside `<main>`), then close Chromium, **delete the temp profile**, and verify `0` drift (`sync_github_org.py --only-issue-fields --dry-run`) and `mutations=0` (`sync_project_cms.py --apply-schema --sync-items`).
- **Post-UI Archival Sync:** **Do** flip any `[ ]` items to `[x]` in `docs/AUTOMATION.md` and the archived `walkthrough_*.md` (and touch `plans/INDEX.md`) after post-commit UI/CI steps complete.

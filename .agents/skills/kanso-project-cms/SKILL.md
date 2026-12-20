---
name: kanso-project-cms
description: "Use when managing Kanso-Project Management (GitHub Project #2), native Org Issue Types and Org Issue Fields, .github Issue/PR templates, sync_project_cms.py, sync_github_org.py --sync-org-planning, or completing GitHub UI-only Project/Org settings."
---

# Kanso-Project GitHub Project #2 CMS & Org Planning Runbook (`kanso-project-cms`)

Execute from `<workspace-root>/`. Follow every invariant in [docs/AGENTS_GITHUB_CMS.md](../../../docs/AGENTS_GITHUB_CMS.md). Single source of truth: `development.kanso/scripts/project_cms_schema.json` + `development.kanso/scripts/_workspace.py`. Workflow details: [docs/AUTOMATION.md §5](../../../docs/AUTOMATION.md).

## 1. Strict Rollout & Sync Sequence

1. **Local-only org planning FIRST (`admin:org`, never in CI):**
   ```bash
   python3 development.kanso/scripts/sync_github_org.py --sync-org-planning
   ```
   Run **before** pushing `.github/ISSUE_TEMPLATE/*.yml` that reference new native `type:` names. Blocks dropping options only when live `in_use_count > 0` and prints `pinnedFields` drift.
2. **Offline gates:**
   ```bash
   python3 development.kanso/scripts/sync_project_cms.py --validate-schema
   python3 -W default -m pytest -q development.kanso/tests
   python3 development.kanso/scripts/verify_kanso_ecosystem.py --checks-only
   ```
3. **Dry-run, apply, zero-mutation re-run:**
   ```bash
   python3 development.kanso/scripts/sync_project_cms.py --apply-schema --sync-items --post-status --dry-run
   python3 development.kanso/scripts/sync_project_cms.py --apply-schema --sync-items --post-status
   python3 development.kanso/scripts/sync_project_cms.py --apply-schema --sync-items
   ```
   - The final re-run must report **`mutations=0`** and **`untyped_open_warnings=0`**.
   - `--backfill-all-closed` only for one-time historical scans (closed > 30 days).
   - `--migrate-project-fields --prune-migrated-project-fields` is fail-closed: it refuses to delete a legacy Project field if any non-empty value failed to map.
4. **CI smoke test:** `gh workflow run project-sync.yml -R Kanso-Project/development.kanso -f dry_run=true`, then confirm the run succeeds with `mutations=0`.

## 2. Completing GitHub UI-Only Settings (When the User Asks)

1. Launch Chromium with an isolated `0700` profile in the session scratch dir, `--remote-debugging-address=127.0.0.1 --remote-debugging-port=<port>`, opened to GitHub sign-in. The user signs in; never handle their credentials.
2. Drive via local CDP and verify each save:
   - **Pin fields to Issue Types:** `/organizations/Kanso-Project/settings/issue-types/<id>` -> `button[data-add-pinned-field="true"]` -> toggle `li[role="option"]` -> `Save`.
   - **Views (`Type` column, `Slice by`, `Group by`):** `View` menu -> toggle -> **`Save view`**.
   - **Roadmap dates:** Roadmap view -> `Date fields` -> `Start date` + `Target date` -> **`Save view`**.
   - **Kanban WIP limits:** column menu (`button[data-telemetry-action="projects.group_menu.open_menu"]`) -> `Set limit`.
   - **Built-in workflows:** `/workflows` -> sidebar item -> `Edit` -> `Save and turn on workflow`.
   - **Insights charts:** `/insights` -> `New chart` -> pencil (`main h2 svg.octicon-pencil`) -> set `[role="dialog"] input[name="chartName"]` -> `Save`; then filter + `Configure` -> `Save`. Re-read chart titles to confirm names stuck.
3. Close Chromium, delete the temp profile, then verify `0` drift (`sync_github_org.py --only-issue-fields --dry-run`) and `mutations=0`.
4. Flip completed `[ ]` items to `[x]` in `docs/AUTOMATION.md` and the archived `walkthrough_*.md`, touch `plans/INDEX.md`, and commit.

## 3. Common Pitfalls

- `UpdateProjectV2ViewInput` has no `projectId`; `visibleFields` must be diffed by field-name set.
- Built-in `Type` is absent from `projectV2.fields`; don't treat that as drift.
- Org Issue Field options come from `organization.issueFields`, not Project single-select options.
- Concern PRs use `Refs #N`; `### Graduation Target` never sets `Release Stage`.
- Quote workflow `name:` values containing `#`.

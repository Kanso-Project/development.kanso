# Implementation Plan: `Kanso-Project Management` CMS Expansion (Project #2 — Native Org Issue Types & Issue Fields)

## Goal Description

Transform [`Kanso-Project/projects/2`](https://github.com/orgs/Kanso-Project/projects/2) (**Kanso-Project Management**) into a **comprehensive, automated, continuous-Kanban CMS environment** covering all **17** Kanso-Project repositories (dynamically deriving and linking all `16` editable non-CDN repos from `development.kanso/scripts/_workspace.py`) using GitHub's **native Organization Issue Types (`11`)** and **native Organization Issue Fields (`10`, `visibility: "all"`)** so structured metadata renders read-only across **every public repo's Issue sidebar AND Public Project #2** while restricting edits to Triage+, leaving **only `Status`** as a Project-scoped workflow field.

Every piece is **declarative, idempotent, diff-checked, and Git-tracked** inside `development.kanso` and `.github`:
1. **Single-Source CMS Schema** (`development.kanso/scripts/project_cms_schema.json`) declaring Project #2 (`"public": true`, 1 custom `Status` field, 7 views, Kanban governance README), `11` native Org `issue_types`, `10` native Org `issue_fields` (with `visibility: "all"` and `pinned_issue_types`), `repo_defaults`, `legacy_label_issue_type`, and `title_prefix_issue_type` — validated offline via `--validate-schema` inside `verify_kanso_ecosystem.py --checks-only` and `doc_triggers.json`.
2. **Local-Only Org Planning Sync** (`development.kanso/scripts/sync_github_org.py --sync-issue-types` / `--sync-issue-fields` / `--sync-org-planning`) reconciling native Org Issue Types and Org Issue Fields (reusing GitHub's 4 default org fields by exact name/ID, preserving existing option `id`s, checking live issue usage `in_use_count > 0` before blocking option deletion so 0-use default options replace cleanly, and auditing `pinnedFields` drift).
3. **Idempotent Project & Issue Field Sync Engine** (`development.kanso/scripts/sync_project_cms.py`) resolving Org Issue Field option catalogs directly from `organization.issueFields`, performing fail-closed migration of legacy Project-scoped `Priority`/`Channel`/`Component` values before `deleteProjectV2Field` and `createProjectV2IssueField`, parsing `### <Heading>` sections from Issue Form bodies ahead of `repo_defaults`, writing Org Issue Fields atomically via `setIssueFieldValue` (with `rationale` ≤ 280 chars + `C-\d+` `Concern ID` auto-extraction), enforcing native `blockedBy` dependencies (auto-block + auto-unblock when all blockers close), handling `Backlog` intake / reopened-issue recovery / `stateReason` / linked-PR auto-advance / orphan-PR-only ingestion / auto `Start date` & `Target date`, and posting cadence/transition-gated **ProjectV2 Status Updates** surfacing stale `Blocked` items (> 7 days) alongside their open `blockedBy` references (`repo#N`).
4. **Hardened Org Community Health Files & CI Workflow** (`.github/ISSUE_TEMPLATE/{config,01..04-*}.yml`, `.github/SECURITY.md`, `.github/CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md`, and `development.kanso/.github/workflows/project-sync.yml` + `dispatch-workflows.yml`).
5. **Real Active Backlog Backfill & Archival** (syncing all `6` existing org issues + seeding `3` workstation-agnostic operational issues, verifying strict `0`-mutation no-op idempotency, documenting the complete Manual UI Post-Setup Checklist in both Walkthrough and `docs/AUTOMATION.md`, archiving sanitized plan & walkthrough into `development.kanso/plans/2026-12-20/ecosystem/` + `plans/INDEX.md`, and running a live `dry_run: true` CI smoke test).

```mermaid
flowchart LR
    TPL["Org Templates (.github/)\n01..04 Issue Forms + SECURITY.md + CONTRIBUTING.md + PR Template"] --> ISS["Issues (11 Native Types + 10 Org Issue Fields +\nblockedBy Deps + Form Body) & PRs"]
    WS["scripts/_workspace.py\n(Canonical 16 Editable Repos)"] --> SCH["project_cms_schema.json\n(11 Issue Types + 10 Org Issue Fields + 1 Status Field + 7 Views)"]
    SCH --> SGO["scripts/sync_github_org.py\n(--sync-org-planning, local-only)"]
    SCH --> SYNC["scripts/sync_project_cms.py\n(Fail-Closed Migration + Form Parser + setIssueFieldValue + blockedBy)"]
    DASH["scripts/kanso_dashboard.py\n(CI, CDN & Release Health)"] --> SYNC
    ISS --> SYNC
    SYNC --> P2["GitHub Project #2\nKanso-Project Management (public: true)"]
    P2 --> V1["7 Views: All / Kanban / Roadmap /\nActive Work / Concerns / Release Queue / Backlog"]
    P2 --> SU["Native Status Updates\n(Weekly or Transition + Stale Blocked > 7d w/ repo#N)"]
    WF["project-sync.yml\n(cron 6h, contents:read, concurrency, 10m)"] --> SYNC
```

---

## Live API Pre-Check Findings (Completed Read-Only — Zero Guesswork)

> [!IMPORTANT]
> **Verified Live Against `Kanso-Project` REST (`X-GitHub-Api-Version: 2026-03-10`) & GraphQL (`GraphQL-Features: issue_types,issue_fields,sub_issues`):**
> 1. **Existing 4 Default Org Issue Fields (`GET /orgs/Kanso-Project/issue-fields`, all currently `visibility: "organization_members_only"` / `ORG_ONLY`, `0` issues populated):**
>    - `Priority` (`id: 49869947`, `node_id: IFSS_kgDOAvj0ew`, `single_select` — currently `Urgent`/`High`/`Medium`/`Low`, `in_use_count == 0`)
>    - `Start date` (`id: 49869951`, `node_id: IFD_kgDOAvj0fw`, `date`)
>    - `Target date` (`id: 49869952`, `node_id: IFD_kgDOAvj0gA`, `date`)
>    - `Effort` (`id: 49869953`, `node_id: IFSS_kgDOAvj0gQ`, `single_select` — currently `High`/`Medium`/`Low`, `in_use_count == 0`)
> 2. **Project Attachment & Legacy Retirement Are Automated via GraphQL:**
>    - `createProjectV2IssueField(input: { projectId, issueFieldId })` attaches Org Issue Fields to Project #2; `ProjectV2Field.isIssueField` identifies them; `deleteProjectV2Field(input: { fieldId })` retires legacy Project-scoped duplicates after fail-closed migration.
> 3. **Verified Live `Issue.issueFieldValues` & `Issue.blockedBy` GraphQL Fragments (200 OK on `plugin.video.kanso#1`):**
>    - `blockedBy(first: 20) { totalCount nodes { state number repository { name } } }` works live with zero errors (`blocking` and `issueDependenciesSummary` also present).
>    - `issueFieldValues(first: 25) { nodes { __typename ... on IssueFieldSingleSelectValue { optionId name field { ... on IssueFieldSingleSelect { id name } } } ... on IssueFieldTextValue { value field { ... on IssueFieldText { id name } } } ... on IssueFieldDateValue { value field { ... on IssueFieldDate { id name } } } } }` works live with zero errors.
>    - `setIssueFieldValue(input: { issueId, issueFields: [{ fieldId, singleSelectOptionId | textValue | dateValue, rationale }] })` batches all changed Org Issue Fields on an issue in **1** mutation (option catalogs resolved directly from `organization.issueFields`, never `ProjectV2SingleSelectField.options`).
> 4. **Pinning Org Issue Fields to Issue Types (`pinned_issue_types`) Is Read-Only in API:**
>    - `organization.pinnedIssueFields` and `issueTypes.pinnedFields` are queryable in GraphQL (no write mutation exists). `--sync-issue-fields` / `--apply-schema` audit & print pinning drift; exact one-time clicks are in the Manual UI Post-Setup Checklist.
> 5. **Existing `.github` Health Files & Links:**
>    - `grep -rn "template="` across the workspace returned **`0` matches**; `.github/SECURITY.md` and `.github/CONTRIBUTING.md` already exist and will be upgraded in place.

---

## User Review Required

> [!IMPORTANT]
> **Strict Rollout Ordering & Token Scopes**
> - **Local-only (`admin:org` required, never run in CI):** `sync_github_org.py --sync-org-planning` (runs `--sync-issue-types` + `--sync-issue-fields`) executes locally **FIRST** so all 11 Org Issue Types and 10 Org Issue Fields (`visibility: "all"`) exist before pushing `.github` Issue Forms or migrating Project #2.
> - **CI (`KANSO_REPO_TOKEN` / future GitHub App):** `project-sync.yml` never calls `--sync-issue-types` or `--sync-issue-fields`. We will smoke-test `project-sync.yml` (`dry_run: true`) after pushing and document future migration to a least-privilege org GitHub App (`actions/create-github-app-token` with `organization_projects: write`, `issues: write`, `pull_requests: read`, plus optional local `organization_issue_types`/`organization_issue_fields`) in `docs/AUTOMATION.md`.

---

## Open Questions

> [!NOTE]
> **All design decisions resolved and all live API endpoints verified.** Ready to execute upon approval.

---

## Proposed Changes

### Component 1 — Single-Source CMS Schema & Offline Validation (`development.kanso/scripts/`)

#### [NEW] `development.kanso/scripts/project_cms_schema.json`
Single source of truth for Project #2 (`number: 2`, `org: Kanso-Project`, `"public": true`), `11` native Org Issue Types, and `10` native Org Issue Fields (zero hardcoded repo list duplication — linked repositories and the Project #2 README repo table are generated dynamically from `_workspace.ECOSYSTEM_REPOS` where `not spec.is_pages_cdn`):

- **`issue_types` (`11` native Org Issue Types — consumed by `sync_github_org.py --sync-issue-types`):**
  1. `Task` (`yellow`, `"A specific piece of work"`, `is_enabled: true`)
  2. `Bug` (`red`, `"An unexpected problem or behavior"`, `is_enabled: true`)
  3. `Feature` (`blue`, `"A request, idea, or new functionality"`, `is_enabled: true`)
  4. `Idea` (`purple`, `"Brainstorming proposal or roadmap concept"`, `is_enabled: true`)
  5. `Concern` (`orange`, `"Production telemetry concern or device stability audit item"`, `is_enabled: true`)
  6. `Performance` (`yellow`, `"Latency, memory, startup, or throughput optimization"`, `is_enabled: true`)
  7. `Refactor` (`blue`, `"Internal architecture cleanup or modularization"`, `is_enabled: true`)
  8. `Release` (`green`, `"Version roll, channel promotion, or CDN publishing operation"`, `is_enabled: true`)
  9. `Security` (`red`, `"Non-sensitive security hardening, secret hygiene, or workflow permission fix"`, `is_enabled: true`)
  10. `Docs` (`gray`, `"Documentation, AGENTS.md, or skill alignment"`, `is_enabled: true`)
  11. `Monitor` (`pink`, `"Automated status dashboard or recurring drift monitor"`, `is_enabled: true`)

- **`issue_fields` (`10` native Org Issue Fields, ALL `"visibility": "all"` — consumed by `sync_github_org.py --sync-issue-fields` and attached to Project #2 via `createProjectV2IssueField`):**
  1. **`Priority`** *(reuses default `49869947` / `IFSS_kgDOAvj0ew`, `single_select`)*: `P0 Critical` (`red`), `P1 High` (`orange`), `P2 Normal` (`blue`), `P3 Nice-to-Have` (`gray`) — `pinned_issue_types`: all 10 except `Monitor`
  2. **`Effort`** *(reuses default `49869953` / `IFSS_kgDOAvj0gQ`, `single_select`)*: `XS (<1h)` (`green`), `S (Half-day)` (`blue`), `M (1-2d)` (`yellow`), `L (3-5d)` (`orange`), `XL (Epic)` (`red`) — `pinned_issue_types`: `["Task", "Bug", "Feature", "Idea", "Concern", "Performance", "Refactor", "Security", "Docs"]`
  3. **`Start date`** *(reuses default `49869951` / `IFD_kgDOAvj0fw`, `date` — auto-stamped UTC date on `In Progress`)* — `pinned_issue_types`: `["Task", "Bug", "Feature", "Concern", "Performance", "Refactor", "Release", "Security"]`
  4. **`Target date`** *(reuses default `49869952` / `IFD_kgDOAvj0gA`, `date` — auto-stamped UTC date on `Done` when blank)* — `pinned_issue_types`: `["Task", "Bug", "Feature", "Concern", "Performance", "Refactor", "Release", "Security"]`
  5. **`Channel`** *(new Org Issue Field, `single_select`, release/distribution channel ONLY)*: `repo (Universal)` (`green`), `omega (Kodi 21)` (`blue`), `piers (Kodi 22)` (`purple`), `omega + piers` (`pink`), `webext (Browser)` (`orange`), `data (Releases)` (`yellow`), `infra / dev` (`gray`) — `pinned_issue_types`: all 11 types
  6. **`Component`** *(new Org Issue Field, `single_select`)*: `Core Video` (`blue`), `Services` (`green`), `Gatecrasher & WebExt` (`orange`), `Scrapers` (`yellow`), `Subtitles` (`pink`), `Metadata & DB` (`purple`), `Widgets & Context` (`blue`), `Artwork & UI` (`pink`), `Repo & CI` (`gray`), `Docs & Dev` (`gray`) — `pinned_issue_types`: all 11 types
  7. **`Environment`** *(new Org Issue Field, `single_select` — strictly OS / hardware runtime)*: `All Platforms` (`gray`), `Android ARM (32-bit)` (`red`), `Android ARM64 (64-bit)` (`orange`), `Linux` (`blue`), `Windows` (`green`), `macOS` (`purple`) — `pinned_issue_types`: `["Bug", "Concern", "Performance"]`
  8. **`Release Stage`** *(new Org Issue Field, `single_select`)*: `Not Started` (`gray`), `Local Dev` (`blue`), `LOCAL_E2E_VERIFIED` (`yellow`), `Released (CDN)` (`orange`), `PRODUCTION_CONFIRMED` (`green`) — `pinned_issue_types`: `["Task", "Bug", "Feature", "Concern", "Performance", "Refactor", "Release", "Security"]`
  9. **`Target Version`** *(new Org Issue Field, `text`)* — `pinned_issue_types`: `["Task", "Bug", "Feature", "Concern", "Performance", "Refactor", "Release", "Security"]`
  10. **`Concern ID`** *(new Org Issue Field, `text` — auto-extracted from `C-\d+` tokens on `Concern` titles or Issue Form `### Concern ID` when blank)* — `pinned_issue_types`: `["Concern"]`

- **Project #2 Custom Fields (`fields` — 1 field ONLY):**
  - **`Status`** (`PVTSSF_lADOFT3pxc4BuybMzhs1OEg`, `SINGLE_SELECT`): `Backlog` (`GRAY`), `Todo` (`GREEN`, preserved `f75ad846`), `Blocked` (`RED`), `In Progress` (`YELLOW`, preserved `47fc9ee4`), `In Review / QA` (`BLUE`), `Release Pending` (`ORANGE`), `Done` (`PURPLE`, preserved `98236657`).
  - **Retired legacy Project-scoped duplicates (`migrated_project_fields`):** `["Priority", "Channel", "Component"]` — migrated fail-closed to Org Issue Fields first, then deleted via `deleteProjectV2Field` (`--prune-migrated-project-fields`) before attaching the 10 Org Issue Fields.

- **Metadata & Kanban Governance README:**
  - `"public": true`, `title: "Kanso-Project Management"`, `shortDescription`, and `readme_template` rendered dynamically with the live 16-repo table from `_workspace.py`, CDN/Dashboard/Actions Console links, and explicit **Kanban Governance**:
    - **Definition of Ready (DoR — `Backlog` → `Todo`)**
    - **Definition of Done (DoD — `Done` / two-stage `PRODUCTION_CONFIRMED` for `Concern`):** linked PR merged, offline tests + `verify_kanso_ecosystem.py` green, `doc_triggers.json` synced; for `Concern` PRs awaiting live passive telemetry (`audit_onn_logs.py`), use **`Refs #N`** instead of `Closes #N` so GitHub does not auto-close the issue before `PRODUCTION_CONFIRMED` graduation.
    - **`Blocked` dependency requirement** (native **Blocked by** issue relationship; auto-blocked/auto-unblocked by `sync_project_cms.py`; stale `Blocked` > 7 days flagged in Status Updates with open `repo#N` refs)
    - **`XL (Epic)` Sub-Issues decomposition** (native Sub-Issues feeding `Parent issue` & `Sub-issues progress`)
    - **WIP limits** (`In Progress: 3`, `In Review / QA: 3`, `Blocked: 2`, `Release Pending: 5`)

- **7 Curated Continuous-Kanban Views (exact `Start date` / `Target date` casing, built-in `Type` [`ISSUE_TYPE`], `Linked pull requests`, `Parent issue`, `Sub-issues progress`):**
  1. **`All Items`** (`TABLE_LAYOUT`, renamed from `Default`, filter: `""`) — Title, Repository, Status, Priority, Type, Component, Channel, Release Stage, Target Version, Concern ID, Effort, Linked pull requests, Parent issue, Sub-issues progress, Labels
  2. **`Kanban Board`** (`BOARD_LAYOUT`, filter: `-type:Monitor -label:status`) — Title, Priority, Type, Component, Repository, Channel, Effort, Linked pull requests
  3. **`Roadmap Timeline`** (`ROADMAP_LAYOUT`, filter: `-type:Monitor -label:status`) — Title, Status, Priority, Component, Channel, `Start date`, `Target date`
  4. **`Active Work`** (`TABLE_LAYOUT`, filter: `status:"In Progress","In Review / QA","Blocked","Release Pending"`) — Title, Repository, Status, Priority, Type, Release Stage, Target Version, Linked pull requests, Sub-issues progress
  5. **`Telemetry & Concerns`** (`TABLE_LAYOUT`, filter: `type:Concern,Bug -status:Done`) — Title, Repository, Concern ID, Status, Priority, Environment, Release Stage, Target Version, Linked pull requests
  6. **`Release Queue`** (`TABLE_LAYOUT`, filter: `status:"Release Pending","In Review / QA"`) — Title, Repository, Status, Target Version, Channel, Release Stage, Priority, Linked pull requests
  7. **`Ideas & Backlog`** (`TABLE_LAYOUT`, filter: `status:Backlog,Todo -type:Monitor -label:status`) — Title, Repository, Type, Priority, Component, Channel, Effort, Parent issue

- **Inference, Form-Body & Defaults Maps:**
  - `repo_defaults`: maps all 16 editable repos in `_workspace.ECOSYSTEM_REPOS` to default `Component`, `Channel`, and `Environment`.
  - `legacy_label_issue_type` (ordered): `status` → `Monitor`, `type:concern` → `Concern`, `type:scraper` / `bug` / `type:bug` → `Bug`, `type:idea` → `Idea`, `enhancement` → `Feature`, `documentation` → `Docs`.
  - `title_prefix_issue_type` (case-insensitive `[Tag...]` fallback): `[Concern]`/`[Verify]` → `Concern`, `[Release]` → `Release`, `[Bug]` → `Bug`, `[Perf]`/`[Performance]` → `Performance`, `[Refactor]` → `Refactor`, `[Docs]` → `Docs`, `[Security]` → `Security`, `[Idea]` → `Idea`.
  - Label → Org Issue Field rules: `priority:critical` → `P0 Critical`, `priority:high` → `P1 High`, `channel:*` → `Channel` (zero `status:*` labels).

---

#### [NEW] `development.kanso/scripts/sync_project_cms.py`
Idempotent CLI engine (pure Python stdlib + `gh api`, reusing `_workspace.py` and `kanso_dashboard.py`; all GraphQL calls send `-H "GraphQL-Features: issue_types,issue_fields,sub_issues"`):
- **Flags:** `--project-number 2`, `--schema scripts/project_cms_schema.json`, `--workspace-dir`, `--validate-schema`, `--apply-schema`, `--migrate-project-fields`, `--prune-migrated-project-fields`, `--allow-option-delete`, `--sync-items`, `--backfill-all-closed`, `--force-fields`, `--post-status`, `--status-cadence {auto,always}`, `--dry-run`.
- **`--validate-schema` (100% offline):**
  - Validates `"public"` is a boolean and every editable repo in `_workspace.ECOSYSTEM_REPOS` (excluding `is_pages_cdn`) has a `repo_defaults` entry referencing valid `Component`, `Channel`, and `Environment` options in `schema["issue_fields"]`.
  - Validates `schema["issue_types"]` (valid lowercase REST colors, unique names, non-empty descriptions).
  - Validates `schema["issue_fields"]`: every field has `"visibility": "all"`, valid `data_type`, valid lowercase option colors & unique names, and every `pinned_issue_types` entry exists in `schema["issue_types"]`.
  - **Forbids** defining any custom Project field named `Type`, `Work Type`, or sharing a name with any field in `schema["issue_fields"]` (only `Status` lives in `schema["fields"]`).
  - Validates every target in `legacy_label_issue_type` & `title_prefix_issue_type`, every `type:` / `-type:` view filter token, view layout enums, and every view column name against built-in fields + `schema["fields"]` + `schema["issue_fields"]`.
- **Org Issue Field Option Catalog Resolution:**
  - Always loads Org Issue Field definitions (`id`, `name`, `dataType`, `options { id name color priority }`) directly from `organization.issueFields` (never from `ProjectV2SingleSelectField.options`).
  - Provides a deterministic normalizer (`normalize_option_name()`) supporting exact match, case-insensitive match, explicit alias map (e.g., `omega` → `omega (Kodi 21)`, `piers` → `piers (Kodi 22)`, `repo` → `repo (Universal)`, `webext` → `webext (Browser)`, `data` → `data (Releases)`, `high` → `P1 High`, `critical` → `P0 Critical`, `normal` → `P2 Normal`, `low` → `P3 Nice-to-Have`), and unambiguous case-insensitive prefix matching.
- **Fail-Closed Legacy Migration (`--migrate-project-fields` & `--prune-migrated-project-fields`):**
  - Reads all legacy Project-scoped field values (`Priority`, `Channel`, `Component` where `isIssueField == false`) on existing Project #2 issue items, normalizes each value against `organization.issueFields` option catalogs, writes missing values into the Org Issue Fields via `setIssueFieldValue` (with `rationale`), and records any non-empty legacy value that failed to map cleanly.
  - **Fail-closed guard:** `--prune-migrated-project-fields` **refuses to call `deleteProjectV2Field`** (exiting non-zero with a detailed unmapped-value report) if **any** non-empty legacy item value across any item failed to map cleanly or failed to write!
- **`--apply-schema`:**
  - Strict no-op diffing across Project #2 `title`, `shortDescription`, `public`, dynamically-rendered `readme`, 16 repo links, Project-scoped `Status` field options (with in-use option deletion guard unless `--allow-option-delete`), attaching missing Org Issue Fields via `createProjectV2IssueField` (degrading gracefully with an info log if an unattached field collides with an unpruned legacy field or fails), auditing `issueTypes.pinnedFields` drift against `pinned_issue_types`, and reconciling all 7 views (`visibleFieldIds` omits unattached/unexposed fields cleanly with an info log).
- **`--sync-items`:**
  - Paginated per-repo GraphQL queries (`first: 50`, cursor loop, exponential retry/backoff) fetching `body`, `issueType`, `issueFieldValues(first: 25)` (using the verified `IssueFieldSingleSelectValue` / `IssueFieldTextValue` / `IssueFieldDateValue` inline fragments), `blockedBy(first: 20) { totalCount nodes { state number repository { name } } }`, `stateReason`, `labels`, `closedByPullRequestsReferences`, and open PRs (`closingIssuesReferences`, `isDraft`).
  - **Bounded closed-issue scanning:** scans all open issues, items already on Project #2, and issues closed in the last **30 days** (`--backfill-all-closed` removes the 30-day cutoff for one-time historical backfill).
  - **Complete native `issueType` backfill:** `legacy_label_issue_type` → `title_prefix_issue_type` fallback → GraphQL `updateIssueIssueType` (with REST `PATCH /repos/{org}/{repo}/issues/{number}` `{"type": "..."}` fallback); never overwrites an existing `issueType`; logs explicit **`[WARN]`** to CLI + `$GITHUB_STEP_SUMMARY` for any open issue still `issueType == null`. Orphan PRs remain untyped.
  - **Deterministic Issue Form Body Parser (precedence ahead of `repo_defaults`):**
    - Parses `### <Heading>\n\n<Value>` blocks emitted by GitHub Issue Forms (`01..04-*.yml`), ignoring `_No response_` / blank lines, mapping headings (`Channel` / `Target Channel` → `Channel`, `Component` / `Sub-Project / Component` → `Component`, `Environment` / `Runtime OS / Hardware` → `Environment`, `Priority` / `Severity` → `Priority`, `Concern ID` → `Concern ID`) via `normalize_option_name()` to populate blank Org Issue Fields **before** falling back to `repo_defaults` (priority order: explicit labels → Issue Form body → `Concern` title `C-\d+` extraction → `repo_defaults`; never overwrites existing values unless `--force-fields`).
    - **Explicitly ignores `### Graduation Target`** (it describes the desired target state, not the current state) so newly created `Concern` issues default cleanly to `Release Stage: Not Started`.
  - **Single-repo CI safety:** derives the 16 editable repos purely from `_workspace.ECOSYSTEM_REPOS` in memory and fetches live data via GitHub APIs, requiring **zero** sibling repository checkouts on disk when running inside `project-sync.yml`.
  - **Atomic Org Issue Field writes via `setIssueFieldValue`:** batches all unset/updated Org Issue Fields per issue in 1 GraphQL call, passing a concise `rationale` string (`<= 280` chars, e.g., `"Auto-populated by sync_project_cms.py (form body / repo defaults)"`) on each `IssueFieldCreateOrUpdateInput`. Orphan PRs keep only Project `Status`.
  - **Native `blockedBy` Dependency Enforcement:**
    - If an open issue has `>= 1` `OPEN` `blockedBy` dependency and its `Status` is in `{"Backlog", "Todo", "In Progress"}`, sets `Status: Blocked`.
    - If an open issue has `Status == "Blocked"` AND `blockedBy.totalCount > 0` AND `0` `OPEN` blockers remain (all blockers `CLOSED`), auto-unblocks to `In Progress` (+ `Start date`) if a linked open draft PR exists, `In Review / QA` if a linked open ready PR exists, otherwise `Todo` (preserving manually-marked `Blocked` items with `blockedBy.totalCount == 0`).
  - **Default intake, reopened recovery, closed `stateReason` & Linked PR flow:**
    - Newly ingested untriaged open issues default to `Status: Backlog` (unless blocked by an open `blockedBy` dep or auto-advanced by a linked open PR).
    - Reopened `OPEN` issues with `isArchived == true` or `Status == Done` call `unarchiveProjectV2Item` (when archived) and reset `Status` to `Blocked` (if open `blockedBy`), `In Progress` (+ `Start date`) if linked draft PR, `In Review / QA` if linked ready PR, else `Todo`.
    - Closed `COMPLETED` → `Done` (+ `Target date` if blank); closed `NOT_PLANNED` → `archiveProjectV2Item` (without setting `Done`).
    - Linked open draft PR advances `Backlog`/`Todo` → `In Progress` (+ `Start date`); linked open ready PR advances `Backlog`/`Todo`/`In Progress` → `In Review / QA`; only orphan PRs (no `closingIssuesReferences`) are added as board cards.
- **`--post-status` (`--status-cadence auto` default):** computes `ON_TRACK` / `AT_RISK` / `OFF_TRACK` from `kanso_dashboard.py` + **stale `Blocked` items (> 7 days)** (via `Status` field value `updatedAt` / `item.updatedAt`), listing each stale `Blocked` item alongside its open `blockedBy` issue references (`repo#N`) in the Status Update body; posts only on `>= 7 days` cadence, health transition, or `--status-cadence always`.

#### [MODIFY] `development.kanso/scripts/verify_kanso_ecosystem.py` & `development.kanso/scripts/doc_triggers.json`
- Add `check_project_cms_schema()` static gate to `verify_kanso_ecosystem.py`, respecting `--repo <other-repo>` scoping cleanly (only executes when unscoped or when `development.kanso` is in the selected repo filter).
- Add `project-cms-schema` rule to `doc_triggers.json` (`scripts/project_cms_schema.json`, `scripts/sync_project_cms.py` → `scripts/SCRIPTS.md`, `docs/AUTOMATION.md`).

---

### Component 2 — Local-Only Org Planning Sync & Hardened `.github` Templates

#### [MODIFY] `development.kanso/scripts/sync_github_org.py`
- Add **only** `("priority:critical", "b60205", "Critical defect, crash, or release blocker")` to `STANDARD_LABELS` (zero redundant `type:*` or `status:*` labels).
- Add **local-only** flags (never called in CI):
  - `--sync-issue-types` / `--only-issue-types`: reconciles `schema["issue_types"]` via REST `GET`/`POST`/`PUT /orgs/Kanso-Project/issue-types`.
  - `--sync-issue-fields` / `--only-issue-fields` (with `--allow-option-delete` guard): reconciles `schema["issue_fields"]` via REST `GET`/`POST`/`PATCH /orgs/Kanso-Project/issue-fields` (`X-GitHub-Api-Version: 2026-03-10`, with GraphQL `createIssueField`/`updateIssueField` fallback if needed), reusing the 4 default org fields (`Priority`, `Effort`, `Start date`, `Target date`) by exact name/ID, setting `visibility: "all"`, preserving existing option `id`s, checking **actual live issue usage (`in_use_count > 0`)** across org repositories before blocking dropped option IDs (so replacing GitHub's 0-use default `Priority` & `Effort` options succeeds cleanly in Step 1 without `--allow-option-delete`!), and printing a read-only `pinnedFields` drift report comparing live `issueTypes.pinnedFields` against `schema["issue_fields"][*]["pinned_issue_types"]`.
  - `--sync-org-planning`: convenience flag combining `--sync-issue-types` + `--sync-issue-fields`.

#### [MODIFY / RENAME] Org-Wide Community Health Files at `Kanso-Project/.github` Root
*(Verified `0` `?template=` references across workspace; `SECURITY.md` & `CONTRIBUTING.md` already exist and are upgraded in place. Issue Form dropdown labels & option strings align cleanly with `sync_project_cms.py`'s deterministic `### <Heading>` parser.)*
- **[NEW] `.github/ISSUE_TEMPLATE/config.yml`**: `blank_issues_enabled: true` + contact links for **Report a Security Vulnerability** (directing real vulnerabilities to `.github/SECURITY.md` / GitHub Private Vulnerability Reporting instead of public issues), **Project #2 Board**, **Live Status Dashboard** (`development.kanso#3`), and **Kodi Repo CDN**.
- **[NEW] `.github/ISSUE_TEMPLATE/01-bug-report.yml`** *(replaces `bug_report.yml`)*: `type: Bug`, no `type:bug` label, `Channel` / `Component` / `Environment` dropdowns aligned with Org Issue Field options, `render: text` logs textarea, required log-redaction checkbox.
- **[NEW] `.github/ISSUE_TEMPLATE/02-feature-request.yml`** *(replaces `idea_feature.yml`)*: `type: Idea`, no `type:idea` label, `Channel` / `Component` / `Priority` dropdowns, Problem & Proposed Solution.
- **[NEW] `.github/ISSUE_TEMPLATE/03-concern-telemetry.yml`**: `type: Concern`, no `type:concern` label, `Concern ID` (`C-xx`), `Priority`, `Channel`, `Environment`, `render: text` telemetry evidence textarea, Graduation Target, required log-redaction checkbox.
- **[NEW] `.github/ISSUE_TEMPLATE/04-scraper-broken.yml`** *(replaces `scraper_broken.yml`)*: `type: Bug`, `labels: ["type:scraper"]`, `Channel`, `Environment`, Provider, Anime/Episode, `render: text` logs textarea, required log-redaction checkbox.
- **[DELETE]** legacy `.github/ISSUE_TEMPLATE/{bug_report,idea_feature,scraper_broken}.yml`.
- **[MODIFY] `.github/SECURITY.md`**: explicitly direct real vulnerabilities to GitHub **Private Vulnerability Reporting** (`https://github.com/Kanso-Project/<repo>/security/advisories/new`) rather than public `type: Security` issues (reserving `type: Security` for non-sensitive hardening/CI hygiene).
- **[MODIFY] `.github/CONTRIBUTING.md`**: add explicit links to [`development.kanso` Contributor Quickstart](https://github.com/Kanso-Project/development.kanso/blob/main/README.md) and [`Kanso-Project Management` (Project #2)](https://github.com/orgs/Kanso-Project/projects/2), plus Issue Forms (`01..04`) and `Closes #` PR linkage guidance.
- **[MODIFY] `.github/PULL_REQUEST_TEMPLATE.md`**: add `## Linked Issue` (`Closes #` / `Fixes #` for standard issues; explicitly note **`Refs #N`** instead of `Closes #N` for PRs fixing `Concern` issues awaiting live `PRODUCTION_CONFIRMED` telemetry confirmation so GitHub does not auto-close them prematurely on merge), expanded Channel Target, and full QA + redaction checklist.

---

### Component 3 — Hardened Automated Sync Workflow (`development.kanso/.github/workflows/`)

#### [NEW] `development.kanso/.github/workflows/project-sync.yml`
- **Triggers:** `schedule: [{ cron: '15 */6 * * *' }]` + `workflow_dispatch` (`apply_schema: false`, `sync_items: true`, `backfill_all_closed: false`, `post_status_update: false`, `force_status: false`, `dry_run: true`).
- **Hardening & input safety:** `permissions: { contents: read }`, `concurrency: { group: project-cms-sync, cancel-in-progress: false }`, `timeout-minutes: 10`, strict step `env:` indirection, Node 24 action majors (`actions/checkout@v6`, `actions/setup-python@v6`), single-repo checkout only (zero sibling repo checkouts required), `force_status: true` automatically implies `--post-status --status-cadence always`, and never calls `--sync-issue-types` or `--sync-issue-fields`.

#### [MODIFY] `development.kanso/.github/workflows/dispatch-workflows.yml`
- Add `sync-project-cms` to `action` choices dispatching `project-sync.yml`.

---

### Component 4 — Seed 3 Operational Issues, Tests, Docs & Archival

#### Seed 3 Real Tracked Issues (100% workstation-agnostic, zero RFC 1918 IPs / local paths)
1. **`plugin.video.kanso`** (`type: Concern`, `priority:critical`, `channel:piers`): `[Concern] C-55/C-59: Steady-state 32-bit Android ARM SIGABRT/SIGSEGV exits` — Status: `Todo`; Org Issue Fields: `Priority: P0 Critical`, `Environment: Android ARM (32-bit)`, `Concern ID: C-55 / C-59` (auto-extracted!), `Release Stage: Not Started`.
2. **`service.kanso.gatecrasher`** (`type: Concern`, `priority:high`, `channel:piers`): `[Verify] C-61: Confirm v2.1.7 Web UI settings.xml save-race fix live on device` — Status: `Release Pending`; Org Issue Fields: `Priority: P1 High`, `Environment: Android ARM (32-bit)`, `Concern ID: C-61` (auto-extracted!), `Target Version: v2.1.7`, `Release Stage: LOCAL_E2E_VERIFIED`.
3. **`development.kanso`** (`type: Release`): `[Release] Reconcile unreleased main commits on service.kanso.megacloud, metadata.anime.kanso, and service.subtitles.kanso` — Status: `Release Pending`; Org Issue Fields: `Priority: P2 Normal`, `Channel: omega + piers`, `Release Stage: Local Dev`.

#### [NEW] `development.kanso/tests/test_sync_project_cms.py` & [MODIFY] `development.kanso/tests/test_sync_github_org.py`
Hermetic offline tests (2:1 negative/edge-to-happy ratio):
- `--validate-schema` validates `project_cms_schema.json` and rejects: non-`"all"` `visibility`, invalid `pinned_issue_types` target, custom Project field sharing a name with `issue_fields` or named `Type`/`Work Type`, unknown `type:` filter token, non-boolean `public`, missing `_workspace` repo, invalid color/type.
- Strict no-op diffing (`0` mutations on already-synced state, including `public: true` and attached `isIssueField` columns).
- **Fail-closed legacy migration:** alias/prefix normalization succeeds on valid legacy `Priority`/`Channel`/`Component` values and calls `setIssueFieldValue` before `deleteProjectV2Field` + `createProjectV2IssueField`; **refuses to call `deleteProjectV2Field`** (exits non-zero) if **any** non-empty legacy item value fails to map cleanly.
- **Issue Form body parser & live form-to-parser round-trip test:** extracts `### Channel`, `### Component`, `### Environment`, `### Priority`, `### Concern ID` ahead of `repo_defaults`, skips `_No response_`, preserves existing field values without `--force-fields`, passes `rationale` (`<= 280` chars) in `setIssueFieldValue`, **ignores `### Graduation Target`** (defaulting new `Concern` issues to `Release Stage: Not Started`), and renders sample Markdown bodies directly from `.github/ISSUE_TEMPLATE/01..04-*.yml`'s live `attributes.label` / `options` to verify end-to-end round-trip parsing cleanly (skipping cleanly only if sibling `.github` is absent in standalone CI checkouts).
- **Native `blockedBy` enforcement:** auto-blocks `Backlog`/`Todo`/`In Progress` issues with `>= 1` open `blockedBy` issue; auto-unblocks `Blocked` issues with `blockedBy.totalCount > 0` and all blockers `CLOSED` to `Todo` (or `In Progress` + `Start date` when linked open draft PR exists); preserves manual `Blocked` when `blockedBy.totalCount == 0`; includes open `repo#N` blocker refs beside stale `Blocked` (> 7d) items in `--post-status`.
- Complete native `issueType` backfill (label priority → title-prefix fallback → `[WARN]` to CLI + `$GITHUB_STEP_SUMMARY` for untyped open issues, `--backfill-all-closed`), `C-\d+` `Concern ID` auto-extraction, `Start date`/`Target date` auto-stamping, `Status: Backlog` default intake, reopened-issue unarchiving + reset, `stateReason` (`COMPLETED`/`NOT_PLANNED`), linked PR auto-advance, orphan-PR-only ingestion, and Status Update cadence gate.
- `project-sync.yml` linting + `.github` templates/policies validation.
- `test_sync_github_org.py`: `--sync-issue-types`, `--sync-issue-fields`, `--sync-org-planning` (default org field reuse, live usage check `in_use_count == 0` allowing unused default option replacement vs. `in_use_count > 0` blocking without `--allow-option-delete`, `pinnedFields` drift audit, `--dry-run`, lean `STANDARD_LABELS`).

#### [MODIFY] `development.kanso/scripts/SCRIPTS.md`, `docs/AUTOMATION.md`, `docs/IDEAS_AND_ROADMAP.md`
- Register `sync_project_cms.py` & `project_cms_schema.json` in `SCRIPTS.md`.
- Document Org Issue Types, Org Issue Fields (`visibility: "all"`, local-only `--sync-org-planning`), Project #2 CMS sync, `project-sync.yml`, future GitHub App permissions (`organization_projects: write`, `issues: write`, `pull_requests: read`, plus optional local `organization_issue_types`/`organization_issue_fields`), and the complete **Manual UI Post-Setup Checklist** in `docs/AUTOMATION.md`.
- Link `docs/IDEAS_AND_ROADMAP.md` to Project #2.

#### [ARCHIVE] `development.kanso/plans/2026-12-20/ecosystem/` + `plans/INDEX.md`
- Archive both the sanitized implementation plan and walkthrough into `development.kanso/plans/2026-12-20/ecosystem/` and index them in `plans/INDEX.md`.

---

## Verification Plan

### Automated Tests & Static Gates
1. `python3 development.kanso/scripts/sync_project_cms.py --validate-schema`
2. `python3 -W default -m pytest -v development.kanso/tests`
3. `python3 development.kanso/scripts/verify_kanso_ecosystem.py --checks-only` (`failures=0`, `warnings=12`, `0` workflow warnings, `pragmas=0`)
4. `python3 development.kanso/scripts/check_doc_triggers.py --repo development.kanso --working-tree --mode strict` & `render_ecosystem_docs.py --check`

### Live Execution Sequence (strict order)
1. **Local Org Planning Sync FIRST:** `python3 development.kanso/scripts/sync_github_org.py --sync-org-planning` (registers all 11 Org Issue Types + 10 Org Issue Fields with `visibility: "all"` — cleanly replacing 0-use default `Priority`/`Effort` options — + `priority:critical` label before pushing `.github` forms).
2. **Dry-run preview:** `python3 development.kanso/scripts/sync_project_cms.py --migrate-project-fields --prune-migrated-project-fields --apply-schema --sync-items --backfill-all-closed --dry-run`.
3. **Live migration, schema apply, full historical backfill & initial Status Update:** run live with `--migrate-project-fields --prune-migrated-project-fields --apply-schema --sync-items --backfill-all-closed --post-status --status-cadence always` — verify all 4 legacy items' values migrated fail-closed into Org Issue Fields, 3 legacy Project-scoped fields retired, all 10 Org Issue Fields attached to Project #2, and all 6 existing issues typed with zero `[WARN]` untyped open issues.
4. **Seed the 3 real operational issues** (workstation-agnostic), re-run `--sync-items`, apply exact initial `Status` / `Target Version` / `Release Stage` values, and confirm `Concern ID` auto-extracted (`C-55 / C-59` and `C-61`).
5. **Strict no-op idempotency check:** re-run `sync_project_cms.py --apply-schema --sync-items --post-status` and confirm **`0` mutations**!
6. **Archive plan & walkthrough, commit & push `.github` and `development.kanso`** (`--no-gpg-sign`).
7. **Live CI smoke test:** trigger `project-sync.yml` (`dry_run: true`) via `gh workflow run` to verify `KANSO_REPO_TOKEN` scope and clean execution.

### Manual Verification (GitHub Project #2 & Org UI Post-Setup Checklist — mirrored in Walkthrough & `docs/AUTOMATION.md`)
For the UI-only settings GitHub's API does not expose for writes:
- [ ] **Pin Org Issue Fields to Issue Types** (`https://github.com/organizations/Kanso-Project/settings/issue-fields`): apply the exact `pinned_issue_types` map printed by `--sync-issue-fields` (e.g., `Concern ID` → `Concern` only; `Environment` → `Bug`, `Concern`, `Performance`; `Release Stage`/`Target Version`/`Start date`/`Target date` → active engineering types; `Priority` → all except `Monitor`; `Channel`/`Component` → all)
- [ ] **Surface hidden built-in `Type` column (and any unattached Org Issue Field if API attachment needed UI toggle)** on [`Project #2`](https://github.com/orgs/Kanso-Project/projects/2), then re-run `python3 development.kanso/scripts/sync_project_cms.py --apply-schema` so `visibleFieldIds` places `Type` cleanly across all 5 views
- [ ] **Bind `Roadmap Timeline` Date fields** (`Roadmap Timeline` view → click `Date fields` in top right → select `Start date` and `Target date`)
- [ ] **Kanban WIP limits** (`Kanban Board` view): `In Progress: 3`, `In Review / QA: 3`, `Blocked: 2`, `Release Pending: 5`
- [ ] **Built-in Automation workflows** (`... → Workflows`):
  - Enable **`Item added to project`** → Set `Status: Backlog`
  - Enable **`Item reopened`** and **`Pull request merged`**
  - Enable **`Auto-archive items`** with filter **`is:closed updated:<@today-1m`**
- [ ] **Native Insights charts** (`Insights` tab): add 3 charts — ***WIP by Status***, ***Open Bugs & Concerns by Priority***, and ***30d Burnup***
- [ ] **Optional view tweaks**: enable **`Slice by` panel** (e.g., `Repository` or `Component` on `All Items` / `Kanban Board`) and optional **`Group by`** tweaks (e.g., `Active Work` by `Repository`, `Telemetry & Concerns` by `Priority`)

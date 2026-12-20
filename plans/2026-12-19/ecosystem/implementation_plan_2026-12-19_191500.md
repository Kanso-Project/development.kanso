# Kanso-Project Continuous Documentation & Agentic Sync System — Implementation Plan (v5)

## Goal Description

Build an automated, low-maintenance documentation and `AGENTS.md` synchronization pipeline across **`development.kanso`** (plus targeted hooks in **`.github`** and **`plugin.video.kanso`**) so future code changes, releases, and external PRs never silently drift from `AGENTS.md`, `.agents/skills/*/SKILL.md`, `README.md`, or `docs/`.

Pre-flight ground-truth verification confirmed the post-alignment baseline was **100% green** (`verify_kanso_ecosystem.py --checks-only` passed with `0` failures and `0` inline pragmas), with all 15 editable repositories clean and synchronized with `origin/main`.

```mermaid
flowchart LR
    SRC["_workspace.py (ECOSYSTEM_REPOS)\nrepository.kanso/.gitmodules\n<repo>/addon.xml"] --> REND["render_ecosystem_docs.py\n(--write / --check)"]
    REND --> DOCS["development.kanso/README.md\nWORKSPACE_AGENTS.md\n.github/profile/README.md"]
    TRIG["doc_triggers.json"] --> DIFF["check_doc_triggers.py\n(--mode advisory|strict)"]
    REND --> VKE["verify_kanso_ecosystem.py\n(--repo <name> / full)"]
    VKE --> REL["kanso_release.py\n(pre-tag doc gate)"]
    VKE --> CI[".github/reusable-kodi-test.yml\n(per-repo PR/push hook)"]
    DIFF --> CI
    DIFF --> SKILL[".agents/skills/doc-sync/SKILL.md"]
    VKE --> CRON["development.kanso/.github/workflows/\necosystem-drift.yml (Mon 07:00 UTC)"]
    REND --> CRON
```

---

## Key Design Decisions (v5)

1. **Structural-Only Marker Tables (Zero Patch-Version Churn):** `render_ecosystem_docs.py` validates every `addon.xml` via `read_addon_xml_meta()` and extracts structural extension points **in exact `addon.xml` declaration order** (never alphabetically sorted, preserving Kodi `CAddonInfo::MainType()` semantics), without rendering volatile patch version numbers into `development.kanso/README.md` or `.github/profile/README.md`. All writes use `encoding="utf-8", newline="\n"` and `0644` permissions.
2. **Hardened Single-Repo CI in `.github/.github/workflows/reusable-kodi-test.yml`:** Runs on the Python `3.12` matrix leg under opt-in `run_doc_checks` (default `true`, using `inputs.addon_id`). Passes **all** dynamic expressions (`ADDON_ID`, `BASE_REF`, `EVENT_BEFORE`, `EVENT_NAME`, `PR_BODY`) strictly via `env:` (zero `${{ ... }}` interpolation inside shell `run:` blocks), sets `GIT_TERMINAL_PROMPT=0` on the shallow clone into `"$RUNNER_TEMP/kanso-doc-ws/development.kanso"`, guards the symlink when `ADDON_ID != "development.kanso"`, deepens push/PR history safely before `check_doc_triggers.py`, and degrades cleanly in advisory mode when no merge base exists.
3. **Fast, Flake-Free Weekly `ecosystem-drift.yml`:** Uses `actions/checkout@v6`, `actions/setup-python@v6`, and `actions/github-script@v7` with `timeout-minutes: 15`, `concurrency: { group: ecosystem-drift, cancel-in-progress: false }`, and `<= 60,000`-char issue body truncation. Step 4 (`id: audit`) runs with `set +e`, writes combined stdout/stderr to `"$RUNNER_TEMP/drift_report.txt"`, records `audit_ran=true` and `exit_code=$rc` to `$GITHUB_OUTPUT`, and exits `0` so Step 5 reads the report via `fs.readFileSync(process.env.DRIFT_REPORT_PATH, 'utf8')`, paginates open issues without a label filter, updates or auto-closes the drift report issue (auto-closing strictly on `exit_code === '0'`), and calls `core.setFailed(...)` after posting on failure.
4. **Preserved Status Notices:** Enriched `RepoSpec` metadata in `_workspace.py` preserves the `Alpha Phase` notice (`metadata.anime.kanso`) and `Proof of Concept ... NOT RECOMMENDED FOR PRODUCTION USE` notice (`service.kanso.flaresolverr`).

---

## Workstreams

### WS-1: Marker-Driven Cross-Repo Doc Renderer (`development.kanso` & `.github`)
- Extend `development.kanso/scripts/_workspace.py` (`RepoSpec` metadata + `read_addon_xml_meta()` preserving XML extension order).
- Implement `development.kanso/scripts/render_ecosystem_docs.py` (`--write` / `--check`, strict missing/duplicate/inverted marker rejection, structural-only tables).
- Wrap and render marker blocks in `development.kanso/README.md` (`<!-- ECOSYSTEM-CATALOG:START/END -->`), `development.kanso/WORKSPACE_AGENTS.md` (`<!-- CHANNEL-MATRIX:START/END -->`), and `.github/profile/README.md` (`<!-- CHANNEL-MATRIX:START/END -->`).
- Wire `render_ecosystem_docs.sync_workspace_docs(..., check_only=True)` into `development.kanso/scripts/verify_kanso_ecosystem.py` as a `FAIL` check and document in `development.kanso/scripts/SCRIPTS.md`.

### WS-2: Declarative Code -> Doc Trigger Map & Diff Guard (`development.kanso`)
- Create `development.kanso/scripts/doc_triggers.json` with 16 recursive `**`-capable glob rules covering manifests, settings, routes, providers, DB sync, `kanso_service`, `kanso_scraper`, harvesters, services, workspace registry, skills, skins, `strings.po`, `.gitmodules`, scripts, and CI workflows.
- Implement `development.kanso/scripts/check_doc_triggers.py` (`--repo`, `--base`, `--working-tree` including untracked non-ignored files, `--mode {advisory,strict}`, `--no-renames`, multi-commit `base..HEAD` + `PR_BODY` `[no-doc-impact]` bypass, deleted/renamed file safety, graceful advisory degradation).

### WS-3: Reusable `doc-sync` Agent Skill & Agentic Definition of Done (`development.kanso`)
- Create `development.kanso/.agents/skills/doc-sync/SKILL.md` with single-line YAML frontmatter scalars (`name: doc-sync`, `description: ...`) and a 5-step command-first close-out workflow.
- Add Section 10 (**Documentation Definition of Done**) to `development.kanso/AGENTS.md` while staying `<= 18,500 B`.
- Update `development.kanso/docs/AUTOMATION.md` and `development.kanso/docs/README.md`.

### WS-4: Pre-Tag Release Gate, Per-Repo CI Hook & Fact-Parity Lint Assertions
- Add repeatable `--repo <name>` scoping, logical `workspace_root` sibling link resolution, and explicit `[SKIP]` logging to `development.kanso/scripts/verify_kanso_ecosystem.py`.
- Add `run_doc_preflight()` and `--skip-doc-check` to `development.kanso/scripts/kanso_release.py` before any version/commit/tag mutation.
- Add hardened single-repo `Verify Docs, Portability & Trigger Advisory` step to `.github/.github/workflows/reusable-kodi-test.yml`.
- Add standalone-CI-safe `test_documented_architecture_fact_parity` to `plugin.video.kanso/tests/lint/test_docs_and_customizations.py`.

### WS-5: Weekly Automated Ecosystem Drift Audit (`development.kanso`)
- Create `development.kanso/.github/workflows/ecosystem-drift.yml` (`cron: '0 7 * * 1'` + `workflow_dispatch`, `contents: read`, `issues: write`, `set +e` report capture in `$RUNNER_TEMP/drift_report.txt`, paginated issue lookup, safe auto-close only on `exit_code === '0'`).

---

## Verification & Archival Policy

1. Hermetic offline unit tests (`2:1` negative/edge-to-happy ratio) across `development.kanso/tests/test_render_ecosystem_docs.py`, `test_check_doc_triggers.py`, `test_verify_ecosystem.py`, and `test_release_tools.py`.
2. Full validation gates: `pytest development.kanso/tests`, `render_ecosystem_docs.py --check`, `check_doc_triggers.py`, `verify_kanso_ecosystem.py`, `kanso_status.py --hygiene`, and `plugin.video.kanso/scripts/verify_all.py --fail-below 95 --workers 4`.
3. Clean conventional local commits (`--no-gpg-sign`, zero pushes/tags), archival under `development.kanso/plans/2026-12-19/ecosystem/` indexed in `plans/INDEX.md`, and a final post-archive `verify_kanso_ecosystem.py` pass.

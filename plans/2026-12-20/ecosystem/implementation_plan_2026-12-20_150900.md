# Implementation Plan: Workflow Warning Cleanup, Live Telemetry Audit & Sprint Archival

## Goal Description

Execute three high-leverage maintenance and verification tasks in one clean pass:
1. **Eliminate all 61 GitHub Actions workflow warnings** reported by `development.kanso/scripts/verify_kanso_ecosystem.py --checks-only` (`60` `[WORKFLOW:run-expr]` inline `${{ ... }}` interpolations inside `run:` blocks + `1` `[WORKFLOW:node20]` `actions/cache@v4`), leaving only the `12` pre-existing `kodi-addon-checker` advisories.
2. **Run a strictly read-only live Kodi telemetry audit (Review #8)** using `development.kanso/scripts/audit_onn_logs.py` (following `.agents/skills/kanso-onn-log-review/SKILL.md`) to verify `plugin.video.kanso v1.4.6`, `service.kanso.gatecrasher v2.1.7`, and steady-state `C-55`/`C-59` stability, then record results in `development.kanso/docs/CONCERNS.md` using `<device-ip>` placeholders only.
3. **Archive today's remaining `2026-12-20` milestones** into `development.kanso/plans/2026-12-20/` and `development.kanso/plans/INDEX.md` (portable paths, zero `file:///` links or RFC 1918 IPs), and remove the stale `(v2.1.0)` label from `development.kanso/docs/IDEAS_AND_ROADMAP.md`.

---

## Proposed Changes

### Component 1 — Clear All 61 Workflow Warnings Across 4 Repositories
Move every `${{ ... }}` expression inside `run:` blocks into explicit step `env:` variables (including Python heredocs, switching them to `os.environ[...]`), and upgrade `actions/cache@v4` → `actions/cache@v5`.
- `.github/.github/workflows/reusable-kodi-release.yml` (`16` warnings) & `reusable-kodi-test.yml` (`12` warnings)
- `database.anime.kanso/.github/workflows/update-mappings.yml` (`24` warnings)
- `plugin.video.kanso/.github/workflows/ci.yml` (`1` warning), `release.yml` (`3` warnings), and `docs/AUTOMATION.md`
- `repository.kanso/.github/workflows/ci.yml` (`actions/cache@v4` → `@v5`) & `update_modules.yml` (`4` warnings)

### Component 2 — Read-Only Live Kodi Telemetry Audit (Review #8)
- Read-only `adb pull` of `kodi.old.log` / `kodi.log` + `dumpsys activity exit-info org.xbmc.kodi` into `<scratch>/review8/`.
- Audit with `development.kanso/scripts/audit_onn_logs.py` and update `development.kanso/docs/CONCERNS.md` using `<device-ip>` placeholders only.

### Component 3 — Archive `2026-12-20` Walkthroughs & Clean `IDEAS_AND_ROADMAP.md`
- Archive walkthroughs for `service.kanso.gatecrasher` (`v2.1.1`–`v2.1.7`), `gatecrasher-webext` (`v2.2.0`–`v2.2.3`), `plugin.video.kanso` (`v1.4.1`–`v1.4.6`), and `ecosystem`.
- Index in `development.kanso/plans/INDEX.md` and remove stale `(v2.1.0)` from `development.kanso/docs/IDEAS_AND_ROADMAP.md`.

---

## Verification Plan
- `yaml.safe_load` across all 7 modified workflows.
- `python3 development.kanso/scripts/verify_kanso_ecosystem.py --checks-only` (`failures=0`, `warnings=12`, `pragmas=0`).
- `render_ecosystem_docs.py --check` & `check_doc_triggers.py --mode strict`.
- `pytest development.kanso/tests` & `pytest repository.kanso/tests`.
- Live `workflow_dispatch` smoke tests (`service.kanso`, `development.kanso`) and push CI checks (`plugin.video.kanso`, `repository.kanso`, `database.anime.kanso`).

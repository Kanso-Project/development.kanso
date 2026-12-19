# Kanso-Project Ecosystem Alignment, Instruction Portability & Documentation Cleanup Plan

> Archived execution plan (strictly path-normalized; placeholders only).

## 1. Objective & Scope

Execute a bottom-up alignment, local-path normalization, license parity, release-packaging hygiene, and documentation cleanup pass across all 15 editable **Kanso-Project** repositories (`development.kanso`, `.github`, `repository.kanso`, `database.anime.kanso`, `plugin.video.kanso`, `service.kanso`, `service.scraper.kanso`, `context.kanso`, `service.subtitles.kanso`, `plugin.autowidget.kanso`, `metadata.anime.kanso`, `service.kanso.megacloud`, `service.kanso.flaresolverr`, `resource.images.studios.kanso.coloured`, `resource.images.studios.kanso.white`) while keeping `kanso-project.github.io` and live Kodi test devices 100% read-only.

## 2. Guardrails & Policy Decisions

- **No Remote Mutations:** Local conventional commits only (`--no-gpg-sign`); zero `git push`, zero tags, zero workflow triggers, zero remote `gh` mutations.
- **Plain Non-Git Workspace Root:** Keep `<workspace-root>/` as a plain directory; track the workspace router as `development.kanso/WORKSPACE_AGENTS.md` and wire `<workspace-root>/AGENTS.md -> development.kanso/WORKSPACE_AGENTS.md` via `setup_workspace.py`.
- **Portability Standard:** Eliminate absolute workstation paths, personal home directories, hardcoded RFC 1918 LAN IPs, legacy private-archive paths, and stale private-repo wording from all tracked docs, skills, scripts, changelogs, and archived plans. Allowlist `127.0.0.1`, `localhost`, RFC 5737 (`192.0.2.x`), and `<lan-host>`.
- **Per-Repo License & File Hygiene:** Ensure every editable repo ships a tracked `LICENSE` (non-add-on) or `LICENSE.txt` (Kodi add-on) matching `addon.xml` (`GPL-3.0-or-later`, `LGPL-3.0-or-later`, or `MIT`), with UNIX LF, no UTF-8 BOM, and `0644` permissions across all tracked changelogs and licenses.
- **Release ZIP Exclusions:** Exclude `AGENTS.md`, `WORKSPACE_AGENTS.md`, `AGENTS.local.md`, `.agents/`, and `.gemini/` from packaged release ZIPs in `.github/workflows/reusable-kodi-release.yml`.
- **Deferrals:** Defer `context.kanso` duplicate icon PNG deduplication and studio-pack mixed-case filename cleanup to `development.kanso/docs/IDEAS_AND_ROADMAP.md` to avoid cross-repo runtime drift.

## 3. Executed Waves

1. **Wave 1 (Security, Audit & `repository.kanso` Hygiene):**
   - Full HEAD + Git history secrets/PII/raw-log sweep on public `development.kanso` (halt on real credentials) and HEAD sweep on all other editable repos.
   - Ecosystem inventory (licenses, changelogs, `addon.xml`, skills frontmatter, `strings.po`, ZIP exclusions, 3-channel matrix from `.gitmodules`).
   - Verify dirty `repository.kanso` submodule pointers before committing; untrack committed `__pycache__/*.pyc` artifacts.
2. **Wave 2 (Shared Tooling & Hermetic Gates in `development.kanso`):**
   - Implement `scripts/_workspace.py` (canonical 16-repo `ECOSYSTEM_REPOS` including `.github`, validated `resolve_workspace_root()`, `clone_url()`, `resolve_log_url()`).
   - Implement `scripts/setup_workspace.py` (idempotent router symlink + copy fallback, dangling/wrong-target refusal unless `--force-router`, fail-soft `--clone-all` with `GIT_TERMINAL_PROMPT=0`).
   - Parameterize all workspace scripts and upgrade `scripts/verify_kanso_ecosystem.py` + `scripts/kanso_status.py` (`--hygiene`) with full portability, size, relative-link, 3-channel, changelog, license, skill-frontmatter, stateless text-hygiene, ZIP-exclusion, `strings.po`, and advisory `kodi-addon-checker` checks.
   - Gate Wave 2 via offline hermetic unit tests under `development.kanso/tests/`.
3. **Wave 3 (Public Governance):**
   - Compact `development.kanso/AGENTS.md` (`<= 18,500 B`), create `development.kanso/WORKSPACE_AGENTS.md` (backtick paths + canonical GitHub links), wire root symlink via `setup_workspace.py --force-router`, rewrite `README.md` (3-command Contributor Quickstart + Gemini CLI note), add `LICENSE`, and sanitize all skills, `docs/`, and `plans/`.
   - Update `.github` release/test workflows (agent-file ZIP exclusions), sync `profile/README.md`, `CONTRIBUTING.md`, `README.md`, and `.gitignore`.
4. **Wave 4 (Data Pipeline & Library Scraper):**
   - Align `database.anime.kanso/AGENTS.md` to slim `v2.9`, `service.kanso` / `routes/tools_db.py`, committed `data/*.db` baselines + `cache-snapshot`/packfile policy, add `LICENSE`, preserve auto-generated `PIPELINE-METRICS` in `README.md`, run unit tests.
   - Expand `metadata.anime.kanso/AGENTS.md`, add `v2.1.0` changelog parity (`CHANGELOG.md` + `changelog.txt`), set `<website>` in `addon.xml`, run tests.
5. **Wave 5 (Flagship & Companion Add-ons):**
   - Compact `plugin.video.kanso/AGENTS.md` (`<= 18,500 B`), rewrite `README.md`, clean `changelog.txt`, remove provably dead `migration.txt` (document retained `Instructions.txt`/`service.py`/root PNGs in `docs/ARCHITECTURE.md`), normalize docs/skills/scripts, add `LICENSE.txt` and standalone portability lint test (`tests/lint/test_docs_and_customizations.py`), verify `verify_all.py --fail-below 95 --workers 4` + `e2e_v630_suite.py`.
   - Expand `AGENTS.md`, align docs/licenses/gitignore, and run test suites across `service.kanso`, `service.scraper.kanso`, `context.kanso`, `service.subtitles.kanso`, and `plugin.autowidget.kanso`. Audit `context.kanso` icon PNG duplicates for the roadmap.
6. **Wave 6 (Infrastructure, Solvers & Studio Packs):**
   - Expand `AGENTS.md`, align `v2.0.0` multi-channel docs (`repository.kanso`, explicit staging), dual-mode docs (`service.kanso.megacloud`), Experimental / Linux-Only PoC notices + MIT `LICENSE.txt` + `0644` fix (`service.kanso.flaresolverr`), and 185-logo parity docs (`resource.images.studios.kanso.{coloured,white}`).
7. **Wave 7 (Verification, Archival & Final Gate):**
   - Record deferred items in `docs/IDEAS_AND_ROADMAP.md`, archive plan & walkthrough, register in `plans/INDEX.md`, and run `verify_kanso_ecosystem.py` one final time on the committed tree.

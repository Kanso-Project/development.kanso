# Kanso-Project Master Engineering Rules (`AGENTS.md`)

Authoritative engineering invariants, Kodi naming & SWIG standards, and release mandates across the **Kanso-Project** GitHub organization (`https://github.com/Kanso-Project`). `development.kanso` is the **public** workspace governance, documentation, verification tooling, source artwork, and shared agent-skills repository. Every sibling repo under `<workspace-root>/` enforces these master rules alongside its own `<repo>/AGENTS.md` and `<repo>/docs/`. See [docs/README.md](docs/README.md) for the workspace documentation index.

> **Local Overrides:** Place machine-specific notes (local test device IPs, Git signing preferences, local paths) in gitignored `AGENTS.local.md` (or `<workspace-root>/AGENTS.local.md`) instead of editing tracked `AGENTS.md` files.

> **Pointer-Extracted Rule Docs (binding as if inline — read the matching doc before working in that domain):**
> - [docs/AGENTS_GITHUB_CMS.md](docs/AGENTS_GITHUB_CMS.md) — secrets/token consent, GitHub Actions YAML & Node 24 hygiene, release pipeline, Project #2 CMS, UI-only settings via isolated browser.
> - [docs/AGENTS_KODI_RUNTIME.md](docs/AGENTS_KODI_RUNTIME.md) — Kodi packaging & file hygiene, Kodi 21/22 SWIG & subtitles, settings & 64 KB memory safeguards, SQLite/GUI/AutoWidget, abort loops, scrapers & HTTP resilience.

---

## 0. Verification & Workspace Commands

Run from `<workspace-root>/` (the directory containing `development.kanso/` and sibling repos; override with `KANSO_WORKSPACE_DIR`):

```bash
# Bootstrap workspace router symlink (and optionally clone all missing sibling repos)
python3 development.kanso/scripts/setup_workspace.py [--clone-all] [--protocol ssh] [--shallow]

# Full bottom-up portability, anti-drift, lint, and test gate
python3 development.kanso/scripts/verify_kanso_ecosystem.py

# Fast workspace status, channel pin parity, and optional live CDN / hygiene check
python3 development.kanso/scripts/kanso_status.py [--cdn] [--hygiene]

# Read-only telemetry audit (requires --host <device-ip>, KANSO_LOG_HOST, or offline --input <kodi.log>)
python3 development.kanso/scripts/audit_onn_logs.py --host "$KANSO_LOG_HOST" --json -
```

---

## 1. Repository Catalog & Acyclic Dependency Graph

All 17 repositories live as siblings under `<workspace-root>/`. The canonical catalog and channel matrix are auto-rendered in [WORKSPACE_AGENTS.md](WORKSPACE_AGENTS.md) and [README.md](README.md) from `scripts/_workspace.py`; topology and hosting live in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). **Don't** hand-maintain a duplicate repo table here.

- **Tiering:** `plugin.video.kanso` is the Tier 2 flagship and `<requires>` `service.kanso`, `service.kanso.megacloud`, `service.scraper.kanso`, `context.kanso`, and `service.subtitles.kanso`. `repository.kanso` aggregates `repo`/`omega`/`piers` channels into the read-only `kanso-project.github.io` CDN. `database.anime.kanso` publishes SQLite data via GitHub Releases only.
- **Acyclic Dependency Invariant (`C-27`):** **Don't** add `<import addon="plugin.video.kanso"/>` or import `resources.*` from `plugin.video.kanso` inside any companion add-on. **Do** communicate via `kanso.*` window properties, `KANSO_METRIC`, and `kanso.{service,subtitle,scraper}_settings_epoch`.

---

## 2. Kodi Official Naming, Packaging & File Hygiene

Full rules: [docs/AGENTS_KODI_RUNTIME.md §1](docs/AGENTS_KODI_RUNTIME.md#1-kodi-official-naming-packaging--file-hygiene) and [docs/KODI_STANDARDS.md](docs/KODI_STANDARDS.md). Never-violate invariants:

- Directory name == `addon.xml` `id` (lowercase `[a-z0-9.-]`); `strings.po` only; zero bundled binaries; `xbmc.service`/`xbmc.python.pluginsource` declared **before** `xbmc.python.module`; no `default.py`/`service.py` inside `lib/`.
- Release ZIPs exclude `AGENTS.md`, `WORKSPACE_AGENTS.md`, `AGENTS.local.md`, `.agents/`, `.gemini/`, `tests/`, `docs/`, `teamwork/`, `scratch/`.
- Changelogs/licenses are UNIX LF, no BOM, `0644`; replaced artwork gets a **new** `<assets>` filename (`Textures13.db` cache).

---

## 3. Workspace Governance, Portability & Network Boundaries

- **Portability & No Private Leaks:** **Don't** commit local workstation paths (Unix `/mnt/...`, user home directories, or Windows user profile paths), personal archive paths, or RFC 1918 LAN IPs into tracked docs, skills, scripts, changelogs, or plans, or write relative `../sibling-repo/` Markdown links inside standalone repo `AGENTS.md`/`README.md` (breaks single-repo CI). **Do** use repo-relative paths inside a repo, inline code backticks + canonical `https://github.com/Kanso-Project/<repo>` links across repos, `$KANSO_LOG_HOST` / `--host <device-ip>`, and RFC 5737 (`192.0.2.x`) or `<lan-host>` for examples.
- **Git Commits & Signing:** **Do** use conventional commits signed or unsigned per your local Git configuration; automated agent environments without GPG access should pass `--no-gpg-sign` on `git commit` and `--no-sign` on `git tag`.
- **GitHub Secrets, CLI, Workflows & Project #2 CMS:** **Don't** upload, rename, or rescope a user-supplied token as a GitHub secret without explicit confirmation of the exact secret name and target repos. **Do** follow [docs/AGENTS_GITHUB_CMS.md](docs/AGENTS_GITHUB_CMS.md) and [.agents/skills/kanso-project-cms/SKILL.md](.agents/skills/kanso-project-cms/SKILL.md).
- **Read-Only Telemetry & Non-Interference:** **Don't** push files, sideload, run `UpdateAddonRepos`, mutate `Addons33.db`, or restart any live Kodi test device. **Do** inspect live test devices strictly read-only via `audit_onn_logs.py` (`HTTP GET /tail?offset=<N>` with `--host`/`KANSO_LOG_HOST`) or read-only `adb pull` / `dumpsys activity exit-info`. Local E2E fixes graduate to `FIXED_VERIFIED_LOCAL_E2E`, and advance to `PRODUCTION_CONFIRMED` only after passive read-only log verification post-update.
- **Workspace Bootstrap & Mechanical Guardrails:** **Do** run `python3 development.kanso/scripts/setup_workspace.py` so `<workspace-root>/AGENTS.md` and `<workspace-root>/.agents` (shared skills + portable `PreToolUse`/`Stop` hooks incl. `plans/INDEX.md` & `walkthrough*.md` archival enforcement) are wired from Git with zero profile config.
- **Documentation, Pointer Extraction & Archival Split:** **Don't** grow any `AGENTS.md` past `18,500 B` (soft `19,500 B` / hard `22,000 B`), append new domain rule blocks inline when near the target, or duplicate README prose. **Do** extract domain rules into `<repo>/docs/AGENTS_<DOMAIN>.md` with a 1-line pointer + never-violate invariant left in `AGENTS.md`, move reference tables from any `SKILL.md` over `~8,000 B` into `skills/<name>/references/*.md`, keep cross-repo rules/docs/scripts/artwork/skills in `development.kanso` and repo-specific internals in `<repo>/docs/`, and archive Kanso plans/walkthroughs under `development.kanso/plans/YYYY-MM-DD/<subproject>/` (indexed in [plans/INDEX.md](plans/INDEX.md)) using portable placeholders only (strip all IDE `file:///` links and re-run `verify_kanso_ecosystem.py` post-archive).

---

## 4. 100% GitHub-Native Multi-Channel Release Pipeline

Full rules: [docs/AGENTS_GITHUB_CMS.md §2–§3](docs/AGENTS_GITHUB_CMS.md#3-100-github-native-multi-channel-release-pipeline); internals: [docs/AUTOMATION.md](docs/AUTOMATION.md). Never-violate invariants:

- Publish **only** via `v*` tags -> GitHub Releases -> `repository.kanso` -> `https://kanso-project.github.io/`; never mutate the Pages repo by hand.
- Release with `development.kanso/scripts/kanso_release.py` in dependency order (companions before `plugin.video.kanso`); never reuse tags/versions; channel suffixes are `.omega.N`/`.piers.N` (never `+`).
- Workflows pass `${{ ... }}` via `env:` only, single-quote scalars containing `#`, and use Node 24 majors.

---

## 5–8. Kodi Runtime Invariants

Full rules: [docs/AGENTS_KODI_RUNTIME.md §2–§5](docs/AGENTS_KODI_RUNTIME.md#2-dual-kodi-21-omega--kodi-22-piers-compatibility). Never-violate invariants:

- **Kodi 21/22 SWIG:** never `ListItem.setInfo()`; use `getVideoInfoTag()` typed setters, `hasattr`-guard Kodi 22+ setters, never pass `None` to C++ setters; subtitles written via `atomic_write_text(..., vfs_path='special://temp/...')`.
- **Python 3.11–3.14:** no PEP 594 modules, no bare `print()`, `ssl.PROTOCOL_TLS_CLIENT`, `None` sentinels for mutable defaults.
- **Settings & Memory:** all settings access via coercing `control.py` accessors in `try...except`; UI strings in `#30000–#30999`; never write `> 65,536 B` window properties; always `try...finally` modal disposal.
- **SQLite & GUI:** no `*.db.lock` files; RO pools via `file:...?mode=ro`; never `list_control.reset()` for refreshes; no `[Sort:]`/`[Filter:]` items in AutoWidget leaf lists.
- **Abort & HTTP:** never sleep `> 500ms` without `waitForAbort()`; zero `.select()` (no `soupsieve`); verify scraper domains against live endpoints before committing; `float(timeout)`; capped jittered 429 retries.

---

## 9. Hermetic Offline Testing & Verification Gates

See [docs/TESTING.md](docs/TESTING.md) for full test policy.

- **Offline & Warning-Clean:** **Don't** make live network calls in `pytest`/`unittest` or ignore `DeprecationWarning`/`ResourceWarning`. **Do** import `conftest` (offline socket guard + Kodi 21/22 SWIG mocks), enforce non-vacuous linter scanned-file floors, run `-W default`, and maintain `2:1` negative/edge-to-happy coverage on new code.
- **Parallel `pytest-xdist` Isolation:** **Don't** share mutable `Window(10000)` state across tests or mock `_init_cache_table` before `database.get()`. **Do** provide realistic `conftest.py` stubs, autouse cleanup of transient `kanso.*` window properties, 2-arg `getBool(k, default=False)` lambdas, and verify locally with `--workers 4` (`python3 scripts/verify_all.py --fail-below 95` in `plugin.video.kanso`).
- **New-File Gate Coverage:** **Do** run `git add -N <new-files>` before `verify_kanso_ecosystem.py --checks-only` (it scans tracked files only).

---

## 10. Documentation Definition of Done (`doc-sync`)

Before closing any feature sprint, structural refactor, or release tag, run [`.agents/skills/doc-sync/SKILL.md`](.agents/skills/doc-sync/SKILL.md):
1. Run `python3 development.kanso/scripts/check_doc_triggers.py --repo <repo> --working-tree` and update affected `docs/`/`README.md` (or add `[no-doc-impact]` if none).
2. Distill repeatable new failure modes into paired **Don't / Do** rules in `<repo>/AGENTS.md` (`<= 18,500 B`, zero volatile patch versions) — or into the matching `docs/AGENTS_<DOMAIN>.md` when `AGENTS.md` is near target.
3. Run `render_ecosystem_docs.py --check` (or `--write` if catalogs/channels changed) and pass `verify_kanso_ecosystem.py --repo <repo>`.

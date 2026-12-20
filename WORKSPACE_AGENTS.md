# Kanso-Project Workspace Router (`AGENTS.md`)

> **Entry Point:** Master engineering rules, cross-repository documentation, verification/release scripts, source artwork, and shared AI agent skills live in the public `development.kanso` repository ([`Kanso-Project/development.kanso`](https://github.com/Kanso-Project/development.kanso)).
>
> **Local Overrides:** Place optional machine-specific notes (local test device IPs, signing preferences, custom workspace paths) in an untracked `<workspace-root>/AGENTS.local.md` — never commit machine-local edits to tracked `AGENTS.md` files.

---

## Expected Sibling Workspace Layout

`<workspace-root>/` is a plain non-Git parent directory containing `AGENTS.md` (`AGENTS.md -> development.kanso/WORKSPACE_AGENTS.md`) and `.agents/` (`.agents -> development.kanso/.agents`, activating all shared Kanso skills and portable lifecycle guard hooks) wired by `setup_workspace.py`, alongside sibling Kanso-Project clones:

```text
<workspace-root>/
├── AGENTS.md -> development.kanso/WORKSPACE_AGENTS.md
├── .agents -> development.kanso/.agents     # shared skills & PreToolUse/Stop guard hooks
├── AGENTS.local.md                          # optional, untracked machine-local notes
├── development.kanso/                       # public governance, docs, scripts, plans, skills
├── .github/                                 # org profile & reusable CI/release workflows
├── repository.kanso/                        # multi-channel Kodi repo aggregator (v2.0.0)
├── database.anime.kanso/                    # automated SQLite mapping & metadata pipeline
├── plugin.video.kanso/                      # flagship Kodi video add-on
├── plugin.autowidget.kanso/                 # Kodi 21/22 dynamic widget engine
├── service.kanso/                           # background daemon & kanso_service module
├── service.scraper.kanso/                   # standalone Torrent & Embed scraper module
├── context.kanso/                           # widget-aware global context menu
├── service.subtitles.kanso/                 # native VideoOSD subtitle service
├── metadata.anime.kanso/                    # Kodi library TV/Movie anime scraper
├── service.kanso.megacloud/                 # dual-mode MegaCloud decryptor
├── service.kanso.gatecrasher/               # 100% pure-Python HTTP/2 /v1 proxy, DoH, Session Vault & QR Web UI
├── gatecrasher-webext/                      # MV3 Firefox & Chrome companion extension for Gatecrasher
├── resource.images.studios.kanso.coloured/  # coloured studio logo pack
├── resource.images.studios.kanso.white/     # monochrome white studio logo pack
└── kanso-project.github.io/                 # optional read-only Pages CDN mirror
```

---

## Quick Verification & Bootstrap Commands

```bash
# Wire router symlink and clone all missing sibling repositories
python3 development.kanso/scripts/setup_workspace.py --clone-all

# Run the full bottom-up portability, anti-drift, lint, and test gate
python3 development.kanso/scripts/verify_kanso_ecosystem.py

# Check branch, dirty state, channel pins, and optional live CDN / hygiene status
python3 development.kanso/scripts/kanso_status.py [--cdn] [--hygiene]

# Read-only telemetry audit (requires --host <device-ip>, KANSO_LOG_HOST, or --input <kodi.log>)
python3 development.kanso/scripts/audit_onn_logs.py --host "$KANSO_LOG_HOST" --json -
```

---

## Always-On Workspace Invariants

- **Master Rules & Portable Archival:** Consult `development.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/AGENTS.md)) for all shared Kodi/Kanso invariants. Archive Kanso plans/walkthroughs under `development.kanso/plans/YYYY-MM-DD/<subproject>/` (indexed in `development.kanso/plans/INDEX.md`, [GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/plans/INDEX.md)), cross-repo docs in `development.kanso/docs/`, and reusable scripts in `development.kanso/scripts/`.
- **Target Device Non-Interference & Release Boundary:** **Don't** push files, run `UpdateAddonRepos`, mutate `Addons33.db`, or issue remote commands on live Kodi test devices (telemetry is 100% read-only via `audit_onn_logs.py` using `$KANSO_LOG_HOST` / `--host <device-ip>`). **Do** publish all releases strictly via GitHub Actions tag-based releases (`v*`) to GitHub Releases and `https://kanso-project.github.io/`.
- **Acyclic Dependency DAG (`C-27`):** **Don't** `<import addon="plugin.video.kanso"/>` or import `resources.*` from `plugin.video.kanso` in any companion add-on.
- **Git Signing:** Use standard signed or unsigned commits per your local Git config; automated agent environments without GPG access should pass `--no-gpg-sign` on `git commit` and `--no-sign` on `git tag`.

---

## Core Workspace References

- **Master Engineering Rules:** `development.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/AGENTS.md))
- **Workspace Documentation Index:** `development.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/README.md))
  - Architecture & Channel Graph: `development.kanso/docs/ARCHITECTURE.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/ARCHITECTURE.md))
  - CI/CD & Release Automation: `development.kanso/docs/AUTOMATION.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/AUTOMATION.md))
  - Kodi Naming & Packaging Standards: `development.kanso/docs/KODI_STANDARDS.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/KODI_STANDARDS.md))
  - Testing & Verification Policy: `development.kanso/docs/TESTING.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/TESTING.md))
  - Ideas & Roadmap: `development.kanso/docs/IDEAS_AND_ROADMAP.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/IDEAS_AND_ROADMAP.md))
- **Plans & Walkthroughs Archive:** `development.kanso/plans/INDEX.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/plans/INDEX.md))
- **Automation & Verification Scripts:** `development.kanso/scripts/SCRIPTS.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/scripts/SCRIPTS.md))
- **Master Source Artwork:** `development.kanso/images/` ([GitHub](https://github.com/Kanso-Project/development.kanso/tree/main/images))
- **Shared Agent Skills:** `development.kanso/.agents/skills/` ([GitHub](https://github.com/Kanso-Project/development.kanso/tree/main/.agents/skills))

---

## Repository-Specific Guides & Live Channel Matrix

<!-- CHANNEL-MATRIX:START -->
<!-- Generated by scripts/render_ecosystem_docs.py. Do not edit inside these markers by hand. -->

| Repository | Channel(s) | Local Paths & Canonical GitHub Links |
| :--- | :--- | :--- |
| `plugin.video.kanso` | `omega`, `piers` | `plugin.video.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/plugin.video.kanso/blob/main/AGENTS.md)) · `plugin.video.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/plugin.video.kanso/blob/main/docs/README.md)) |
| `plugin.autowidget.kanso` | `omega`, `piers` | `plugin.autowidget.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/plugin.autowidget.kanso/blob/main/AGENTS.md)) · `plugin.autowidget.kanso/README.md` ([GitHub](https://github.com/Kanso-Project/plugin.autowidget.kanso/blob/main/README.md)) |
| `service.kanso` | `omega`, `piers` | `service.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/service.kanso/blob/main/AGENTS.md)) · `service.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/service.kanso/blob/main/docs/README.md)) |
| `service.scraper.kanso` | `omega`, `piers` | `service.scraper.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/service.scraper.kanso/blob/main/AGENTS.md)) · `service.scraper.kanso/README.md` ([GitHub](https://github.com/Kanso-Project/service.scraper.kanso/blob/main/README.md)) |
| `context.kanso` | `omega`, `piers` | `context.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/context.kanso/blob/main/AGENTS.md)) · `context.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/context.kanso/blob/main/docs/README.md)) |
| `service.subtitles.kanso` | `omega`, `piers` | `service.subtitles.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/service.subtitles.kanso/blob/main/AGENTS.md)) · `service.subtitles.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/service.subtitles.kanso/blob/main/docs/README.md)) |
| `metadata.anime.kanso` | `omega`, `piers` | `metadata.anime.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/metadata.anime.kanso/blob/main/AGENTS.md)) · `metadata.anime.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/metadata.anime.kanso/blob/main/docs/README.md)) |
| `service.kanso.megacloud` | `omega`, `piers` | `service.kanso.megacloud/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/service.kanso.megacloud/blob/main/AGENTS.md)) · `service.kanso.megacloud/docs/README.md` ([GitHub](https://github.com/Kanso-Project/service.kanso.megacloud/blob/main/docs/README.md)) |
| `service.kanso.gatecrasher` | `omega`, `piers` | `service.kanso.gatecrasher/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/service.kanso.gatecrasher/blob/main/AGENTS.md)) · `service.kanso.gatecrasher/docs/README.md` ([GitHub](https://github.com/Kanso-Project/service.kanso.gatecrasher/blob/main/docs/README.md)) |
| `gatecrasher-webext` | WebExt Releases | `gatecrasher-webext/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/gatecrasher-webext/blob/main/AGENTS.md)) · `gatecrasher-webext/README.md` ([GitHub](https://github.com/Kanso-Project/gatecrasher-webext/blob/main/README.md)) |
| `repository.kanso` | `repo` (aggregator) | `repository.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/repository.kanso/blob/main/AGENTS.md)) · `repository.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/repository.kanso/blob/main/docs/README.md)) |
| `resource.images.studios.kanso.coloured` | `repo` | `resource.images.studios.kanso.coloured/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/resource.images.studios.kanso.coloured/blob/main/AGENTS.md)) · `resource.images.studios.kanso.coloured/docs/README.md` ([GitHub](https://github.com/Kanso-Project/resource.images.studios.kanso.coloured/blob/main/docs/README.md)) |
| `resource.images.studios.kanso.white` | `repo` | `resource.images.studios.kanso.white/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/resource.images.studios.kanso.white/blob/main/AGENTS.md)) · `resource.images.studios.kanso.white/docs/README.md` ([GitHub](https://github.com/Kanso-Project/resource.images.studios.kanso.white/blob/main/docs/README.md)) |
| `database.anime.kanso` | Data Releases | `database.anime.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/database.anime.kanso/blob/main/AGENTS.md)) · `database.anime.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/database.anime.kanso/blob/main/docs/README.md)) |
| `development.kanso` | Governance & Tooling | `development.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/AGENTS.md)) · `development.kanso/docs/README.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/docs/README.md)) |
| `.github` | Org Profile & Reusable CI | `.github/profile/README.md` ([GitHub](https://github.com/Kanso-Project/.github/blob/main/profile/README.md)) |
| `kanso-project.github.io` | GitHub Pages CDN | Auto-deployed by `repository.kanso` ([GitHub](https://github.com/Kanso-Project/kanso-project.github.io)) — read-only |
<!-- CHANNEL-MATRIX:END -->

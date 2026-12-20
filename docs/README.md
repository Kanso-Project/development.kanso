# Kanso-Project Workspace Documentation Hub

Central workspace documentation for the **Kanso-Project** Kodi 20 / 21 / 22 ecosystem (`https://github.com/Kanso-Project`). Cross-repository standards and contracts live here; repository-specific architecture, schemas, routes, and tests live inside each repository's `<repo>/docs/` folder.

---

## 1. Workspace-Wide Documents

| Document | Purpose |
|---|---|
| [AGENTS.md](../AGENTS.md) | Authoritative cross-repo engineering invariants, Kodi naming & SWIG rules, and release mandates (lean always-on core with pointers to the `AGENTS_*.md` rule docs below). |
| [AGENTS_GITHUB_CMS.md](AGENTS_GITHUB_CMS.md) | Pointer-extracted binding rules: secrets/token consent, GitHub Actions YAML & Node 24 hygiene, release pipeline, Project #2 CMS, UI-only settings via isolated browser. |
| [AGENTS_KODI_RUNTIME.md](AGENTS_KODI_RUNTIME.md) | Pointer-extracted binding rules: Kodi packaging & file hygiene, Kodi 21/22 SWIG & subtitles, settings & memory safeguards, SQLite/GUI/AutoWidget, abort loops, scrapers & HTTP. |
| [.agents/skills/kanso-project-cms/SKILL.md](../.agents/skills/kanso-project-cms/SKILL.md) | Project #2 CMS & org-planning runbook (rollout order, `mutations=0` checks, isolated-browser UI completion). |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 17-repo topology, acyclic dependency DAG, and 100% GitHub-native hosting model. |
| [KODI_STANDARDS.md](KODI_STANDARDS.md) | Official Kodi Wiki (`Add-on structure`, `Add-on rules`, `About Add-ons`), `xbmc/AddonInfo.cpp`, and `kodi-addon-checker` standards. |
| [INTEGRATIONS.md](INTEGRATIONS.md) | Cross-repo IPC (`kanso.*` window properties, `KANSO_METRIC`), 3-way settings epochs, local solvers, and `database.anime.kanso` sync. |
| [TESTING.md](TESTING.md) | Shared hermetic offline test contract, Kodi 21/22 SWIG mock harness, anti-placeholder standards, and `verify_kanso_ecosystem.py`. |
| [AUTOMATION.md](AUTOMATION.md) | Reusable `.github` workflows, tag-based `v*` release flow, `kanso-project.github.io` repo generator, Dependabot, and continuous doc-sync/weekly drift audit. |
| [.agents/skills/doc-sync/SKILL.md](../.agents/skills/doc-sync/SKILL.md) | End-of-sprint agentic runbook for keeping `AGENTS.md`, `docs/`, `README.md`, and marker blocks synced against `git diff`. |
| [.agents/hooks.json](../.agents/hooks.json) | Portable workspace `PreToolUse` + `Stop` lifecycle guard hooks ([hooks/guard.py](../.agents/hooks/guard.py)) enforcing doc-triggers, workflow hygiene, `plans/INDEX.md` parity, and `walkthrough*.md` archival; wired to `<workspace-root>/.agents` by `setup_workspace.py`. |
| [CONCERNS.md](CONCERNS.md) | Read-only live Kodi test device (`$KANSO_LOG_HOST`) production telemetry audit cursor and resolved/open issue ledger. |
| [PLANS.md](PLANS.md) | Rebrand & migration roadmap and milestone ledger. |
| [teamwork/README.md](teamwork/README.md) | Multi-agent sprint coordination, [REVIEW_PROCESS.md](teamwork/REVIEW_PROCESS.md), and [TESTING_PROCESS.md](teamwork/TESTING_PROCESS.md). |

---

## 2. Per-Repository Documentation (`<repo>/docs/`)

| Repository | Scope of Repo-Local `docs/` |
|---|---|
| `kanso-project.github.io` | GitHub Pages publishing, `tools/generate_repo.py` nginx-compatible index generation. |
| `repository.kanso` | Kodi repository XML manifest, installer ZIP layout, update channel checks. |
| `database.anime.kanso` | 14 upstream harvesters, correlation rules, SQLite schema, validation & README metrics pipeline. |
| `resource.images.studios.kanso.coloured` | Studio icon normalization & PNG asset optimization. |
| `resource.images.studios.kanso.white` | Monochrome white studio icon normalization & PNG optimization. |
| `plugin.autowidget.kanso` | Dynamic Kodi 21/22 widget rotator, merger & shortcut manager (`README.md`). |
| `service.kanso.gatecrasher` | 100% pure-Python HTTP/2 `kanso_gatecrasher` module, `:8191` `/v1` proxy, stdlib DoH, WAL Session Vault & local QR Web UI. |
| `gatecrasher-webext` | Manifest V3 Firefox (Desktop & Android, AMO-signed XPI) & Chrome companion extension for 1-click Gatecrasher sync (`README.md`). |
| `service.kanso.megacloud` | Local Megacloud/Vidcloud solver HTTP API (`:4000`) & key handling. |
| `metadata.anime.kanso` | Kodi TV show & movie library scraper + S01E01 filename standardizer. |
| `service.kanso` | Background daemon, 62 service settings, and 10 zero-plugin `kanso_service` leaves. |
| `service.scraper.kanso` | Standalone 6-Torrent + 5-Embed anime scraper module, CLI & optional `:5124` HTTP API (`README.md`). |
| `context.kanso` | Widget-aware context menu actions & read-only SQLite URI lookups. |
| `service.subtitles.kanso` | Native Kodi VideoOSD `xbmc.subtitle.module` bridge & 29 subtitle settings. |
| `plugin.video.kanso` | Complete plugin architecture, `@Route` map, algorithms, scrapers, debrid, `1080i` UI, and coverage matrices. |

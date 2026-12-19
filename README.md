# Kanso-Project Development & Governance (`development.kanso`)

**Kanso-Project** (`https://github.com/Kanso-Project`) is a modular, open-source suite of Kodi 21 (**Omega**) and Kodi 22 (**Piers**) anime streaming add-ons, library metadata scrapers, subtitle services, dynamic widget engines, studio artwork packs, and automated SQLite mapping pipelines.

Named after the Zen principle of *Kanso* (簡素 — simplicity and elimination of clutter), every component lives in a single-responsibility GitHub repository and publishes 100% natively through GitHub Actions to GitHub Releases and the SHA-256-verified multi-channel repository at **`https://kanso-project.github.io/`**.

This public `development.kanso` repository is the central home for cross-repository engineering standards ([AGENTS.md](AGENTS.md)), the workspace router ([WORKSPACE_AGENTS.md](WORKSPACE_AGENTS.md)), shared architecture and release docs ([docs/README.md](docs/README.md)), bootstrap and verification scripts ([scripts/SCRIPTS.md](scripts/SCRIPTS.md)), archived design plans ([plans/INDEX.md](plans/INDEX.md)), master artwork ([images/](images/)), and shared AI agent skills ([.agents/skills/](.agents/skills/)).

---

## Contributor Quickstart

### Full Multi-Repo Workspace (3 Commands)

```bash
mkdir Kanso-Project && cd Kanso-Project
git clone https://github.com/Kanso-Project/development.kanso.git
python3 development.kanso/scripts/setup_workspace.py --clone-all
```

Tips:
- Use `--protocol ssh` if you push via SSH keys, and `--shallow` (`--depth 1`) for a fast lightweight checkout.
- `setup_workspace.py` idempotently links `<workspace-root>/AGENTS.md -> development.kanso/WORKSPACE_AGENTS.md` (with automatic copy fallback on Windows) and skips `kanso-project.github.io` unless `--include-pages` is passed.
- Machine-specific notes (local test device IPs, Git signing preferences) belong in gitignored `AGENTS.local.md` (never commit machine-local edits to tracked `AGENTS.md` files).

### Single-Repository Clone

You can also clone and test any individual repository standalone (for example `plugin.video.kanso`, `service.kanso`, or `database.anime.kanso`) and follow its own `AGENTS.md` and `README.md`.

### Gemini CLI Interoperability

Gemini CLI users can auto-load every repository's existing `AGENTS.md` (no duplicate `GEMINI.md` files required) by adding the following to `.gemini/settings.json` or `~/.gemini/settings.json`:

```json
{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}
```

---

## Ecosystem Repository Catalog (16 Repositories)

| Tier | Repository | Channel(s) | Role / Extension Points |
| :--- | :--- | :---: | :--- |
| **Governance** | [`development.kanso`](https://github.com/Kanso-Project/development.kanso) | — | Public workspace governance, cross-repo docs, scripts, source artwork, plans, shared skills |
| **Org CI** | [`.github`](https://github.com/Kanso-Project/.github) | — | Organization profile, reusable Kodi CI/release workflows, community health templates |
| **Infra** | [`repository.kanso`](https://github.com/Kanso-Project/repository.kanso) | `repo` | Multi-channel Kodi repository aggregator (`v2.0.0`, SHA-256 verified) |
| **CDN** | [`kanso-project.github.io`](https://github.com/Kanso-Project/kanso-project.github.io) | — | Auto-deployed GitHub Pages CDN (`repo/`, `omega/`, `piers/`) — read-only locally |
| **Data** | [`database.anime.kanso`](https://github.com/Kanso-Project/database.anime.kanso) | Releases | Automated 14-source SQLite anime ID mapping & slim `v2.9` metadata DB pipeline |
| **Resource** | [`resource.images.studios.kanso.coloured`](https://github.com/Kanso-Project/resource.images.studios.kanso.coloured) | `repo` | Coloured anime production studio logo pack (`kodi.resource.images`) |
| **Resource** | [`resource.images.studios.kanso.white`](https://github.com/Kanso-Project/resource.images.studios.kanso.white) | `repo` | Monochrome white anime production studio logo pack (`kodi.resource.images`) |
| **Tier 1** | [`plugin.autowidget.kanso`](https://github.com/Kanso-Project/plugin.autowidget.kanso) | `omega` · `piers` | Dynamic Kodi 21/22 widget rotator, merger & shortcut manager (LGPL-3.0-or-later) |
| **Tier 1** | [`service.kanso`](https://github.com/Kanso-Project/service.kanso) | `omega` · `piers` | Background sync/OAuth daemon + shared `kanso_service` zero-plugin runtime leaves |
| **Tier 1** | [`service.scraper.kanso`](https://github.com/Kanso-Project/service.scraper.kanso) | `omega` · `piers` | Standalone 6-Torrent + 5-Embed anime scraper module, CLI & optional `:5124` HTTP API |
| **Tier 1** | [`context.kanso`](https://github.com/Kanso-Project/context.kanso) | `omega` · `piers` | Widget-aware global Kodi context menu with RO SQLite URI lookups |
| **Tier 1** | [`service.subtitles.kanso`](https://github.com/Kanso-Project/service.subtitles.kanso) | `omega` · `piers` | Native Kodi VideoOSD subtitle bridge across 8 anime subtitle providers |
| **Tier 1** | [`metadata.anime.kanso`](https://github.com/Kanso-Project/metadata.anime.kanso) | `omega` · `piers` | Kodi TV/Movie anime library metadata scraper backed by `database.anime.kanso` |
| **Tier 1** | [`service.kanso.megacloud`](https://github.com/Kanso-Project/service.kanso.megacloud) | `omega` · `piers` | Dual-mode MegaCloud/Rabbitstream decryptor (`kanso_megacloud` + optional `:4000` daemon) |
| **Tier 1** | [`service.kanso.flaresolverr`](https://github.com/Kanso-Project/service.kanso.flaresolverr) | `omega` | Experimental Linux-only headless FlareSolverr PoC (not recommended for Android TV) |
| **Tier 2** | [`plugin.video.kanso`](https://github.com/Kanso-Project/plugin.video.kanso) | `omega` · `piers` | Flagship anime streaming, Discover Hub, Zero-Wait SmartPlay & multi-tracker watchlist add-on |

---

## Verification & Workspace Tooling

Run from `<workspace-root>/`:

```bash
# Full bottom-up portability, anti-drift, lint, and test gate
python3 development.kanso/scripts/verify_kanso_ecosystem.py

# Fast workspace status, channel pin parity, and optional CDN / hygiene report
python3 development.kanso/scripts/kanso_status.py --hygiene

# Test development.kanso tooling offline
python3 -m pytest development.kanso/tests -v
```

See [scripts/SCRIPTS.md](scripts/SCRIPTS.md) for the complete automation registry.

---

## Kodi File Manager Installation

1. Open **Kodi** → **Settings** (gear icon) → **File Manager** → **Add source**.
2. Enter **`https://kanso-project.github.io/`** and name it **`kanso`**.
3. Go to **Settings** → **Add-ons** → **Install from zip file** → **`kanso`** → **`repository.kanso-2.0.0.zip`**.
4. Select **Install from repository** → **Kanso Project Repository** → **Video add-ons** → **Kanso**.

---

## License

Unless noted otherwise in an individual repository's `LICENSE`/`LICENSE.txt`, Kanso-Project repositories are licensed under **GPL-3.0-or-later** (see [LICENSE](LICENSE)).

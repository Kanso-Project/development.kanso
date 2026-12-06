# Kanso-Project: Modular Kodi 20 / 21 / 22 Anime & Streaming Ecosystem

**Kanso-Project** (`https://github.com/Kanso-Project`) is a modular suite of Kodi add-ons, metadata scrapers, subtitle services, local solver daemons, studio artwork packs, and automated mapping databases engineered for **Kodi 20 (Nexus)**, **Kodi 21 (Omega)**, and **Kodi 22 (Piers)**.

Named after the Zen principle of *Kanso* (簡素 — simplicity and elimination of clutter), every component is rebuilt from our battle-tested `Otaku-RPDev` codebase into **standalone, single-responsibility GitHub repositories** starting cleanly at **`v1.0.0`**, hosted 100% on GitHub (`github.com/Kanso-Project` + `https://kanso-project.github.io/`) with zero custom domains or external proxies.

---

## Ecosystem Repository Catalog (`v1.0.0`)

All Kodi add-on releases are published automatically via tag-based GitHub Actions workflows to GitHub Releases and the official GitHub Pages Kodi repository at **`https://kanso-project.github.io/`** (`Kanso-Project/kanso-project.github.io`).

| Tier | Add-on / Repo ID | Extension Point | Description | Initial Version |
|---|---|---|---|---|
| **Infra** | [`kanso-project.github.io`](https://github.com/Kanso-Project/kanso-project.github.io) | GitHub Pages Repo | Official Kodi add-on repository index (`addons.xml`, `addons.xml.md5`, `index.html`, ZIP archives). | — |
| **Infra** | [`repository.kanso`](https://github.com/Kanso-Project/repository.kanso) | `xbmc.addon.repository` | Official Kanso Project Kodi repository installer pointing to `https://kanso-project.github.io/`. | `1.0.0` |
| **Data** | [`database.anime.kanso`](https://github.com/Kanso-Project/database.anime.kanso) | Data Pipeline | Automated multi-source SQLite anime correlation & metadata DB (`anime_mappings.db`, `anime_metadata.db`) published via GitHub Releases. | `v1.0.0` / `latest` |
| **Tier 1** | [`resource.images.studios.kanso.coloured`](https://github.com/Kanso-Project/resource.images.studios.kanso.coloured) | `kodi.resource.images` (`studios`) | Coloured anime production studio logo pack. | `1.0.0` |
| **Tier 1** | [`resource.images.studios.kanso.white`](https://github.com/Kanso-Project/resource.images.studios.kanso.white) | `kodi.resource.images` (`studios`) | Monochrome white anime production studio logo pack. | `1.0.0` |
| **Tier 1** | [`service.kanso.flaresolverr`](https://github.com/Kanso-Project/service.kanso.flaresolverr) | `xbmc.service` | Local headless FlareSolverr service for solving Cloudflare/DDoS-Guard challenges inside Kodi. | `1.0.0` |
| **Tier 1** | [`service.kanso.megacloud`](https://github.com/Kanso-Project/service.kanso.megacloud) | `xbmc.service`, `xbmc.python.script`, `xbmc.python.module` | Local Megacloud/Vidcloud HTTP solver daemon (`:4000`) for native stream decryption. | `1.0.0` |
| **Tier 1** | [`metadata.anime.kanso`](https://github.com/Kanso-Project/metadata.anime.kanso) | `xbmc.metadata.scraper.tvshows`, `xbmc.metadata.scraper.movies`, `kodi.context.item` | Kodi library anime metadata scraper & S01E01 filename standardizer. | `1.0.0` |
| **Tier 1** | [`service.kanso`](https://github.com/Kanso-Project/service.kanso) | `xbmc.service`, `xbmc.python.module` (`kanso_service`) | Background daemon (OAuth refresh, daily DB sync, passive WAL checkpoints) + zero-plugin shared runtime leaves. | `1.0.0` |
| **Tier 1** | [`context.kanso`](https://github.com/Kanso-Project/context.kanso) | `kodi.context.item` | Standalone widget-aware context menu extension supporting Kodi home widgets and read-only SQLite URI lookups. | `1.0.0` |
| **Tier 1** | [`service.subtitles.kanso`](https://github.com/Kanso-Project/service.subtitles.kanso) | `xbmc.subtitle.module` | Native Kodi VideoOSD subtitle service bridging 8 subtitle providers. | `1.0.0` |
| **Tier 2** | [`plugin.video.kanso`](https://github.com/Kanso-Project/plugin.video.kanso) | `xbmc.python.pluginsource` (`video`) | Flagship anime streaming, Zero-Wait SmartPlay, multi-debrid failover, and multi-tracker watchlist add-on. | `1.0.0` |

---

## Documentation Architecture

Documentation is split cleanly into two tiers:

- **Workspace-Wide Standards & Ecosystem Docs (`Kanso-Project/docs/`):** See [docs/README.md](docs/README.md) and [AGENTS.md](AGENTS.md) for cross-repo architecture, Kodi naming & SWIG standards, IPC contracts, testing/CI rules, and release orchestration.
- **Per-Repository Technical Docs (`Kanso-Project/<repo>/docs/`):** Each repository owns its own `AGENTS.md` and `docs/` directory covering module internals, schemas, routes, scrapers, and repository-specific tests.

---

## Kodi File Manager Installation

1. Open **Kodi** → **Settings** (gear icon) → **File Manager** → **Add source**.
2. Enter **`https://kanso-project.github.io/`** and name it **`kanso`**.
3. Go to **Settings** → **Add-ons** → **Install from zip file** → **`kanso`** → **`repository.kanso-1.0.0.zip`**.
4. Select **Install from repository** → **Kanso Project Repository** → **Video add-ons** → **Kanso**.

---

## Local Ecosystem Verification

Run the bottom-up multi-repository verification gate from `/mnt/sharedroot/projects/Kanso-Project`:

```bash
python3 /mnt/sharedroot/projects/Kanso-Project/scripts/verify_kanso_ecosystem.py
```

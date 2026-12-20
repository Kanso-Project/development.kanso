# Kanso-Project Ecosystem Architecture (`docs/ARCHITECTURE.md`)

## 1. Repository Topology (17 Standalone Repositories)

Every component lives in its own single-purpose GitHub repository under `https://github.com/Kanso-Project` and as a sibling directory under `<workspace-root>/`:

```text
<workspace-root>/
├── AGENTS.md -> development.kanso/WORKSPACE_AGENTS.md
├── development.kanso/                      # Public governance, docs, scripts, plans, artwork, skills
├── .github/                                # Org profile, reusable CI/release workflows, templates
├── kanso-project.github.io/                # Auto-deployed GitHub Pages CDN (https://kanso-project.github.io/)
├── repository.kanso/                       # xbmc.addon.repository installer (v2.0.0, SHA-256)
├── database.anime.kanso/                   # Automated 14-source SQLite DB builder -> GitHub Releases
├── resource.images.studios.kanso.coloured/ # kodi.resource.images (coloured studio logos)
├── resource.images.studios.kanso.white/    # kodi.resource.images (monochrome white studio logos)
├── plugin.autowidget.kanso/                # Dynamic Kodi 21/22 widget engine (LGPL-3.0-or-later)
├── service.kanso.gatecrasher/              # 100% pure-Python HTTP/2 kanso_gatecrasher module, :8191 proxy, DoH, Session Vault & QR Web UI
├── gatecrasher-webext/                     # MV3 Firefox (AMO-signed XPI) & Chrome (CRX3) companion extension for Gatecrasher
├── service.kanso.megacloud/                # Dual-mode kanso_megacloud module + optional :4000 daemon
├── metadata.anime.kanso/                   # xbmc.metadata.scraper.tvshows + movies (v2.1.0)
├── service.kanso/                          # xbmc.service + xbmc.python.module (kanso_service)
├── service.scraper.kanso/                  # Standalone 6-Torrent + 5-Embed scraper module + optional :5124 API
├── context.kanso/                          # kodi.context.item widget-aware global context menu
├── service.subtitles.kanso/                # xbmc.subtitle.module VideoOSD bridge (8 providers)
└── plugin.video.kanso/                     # Flagship Tier 2 xbmc.python.pluginsource video add-on
```

---

## 2. Acyclic Dependency Hierarchy (`C-27`)

1. **Zero-Internal-Dependency & Shared-Module Tier 1:**
   - `service.kanso` (`xbmc.service` + `xbmc.python.module`) imports **only** `xbmc.python` and Kodi script modules (`beautifulsoup4`, optional `soupsieve`, optional `web-pdb`, optional `inputstreamhelper`, `pyqrcode`). Its `kanso_service` package contains 10 AST-enforced zero-plugin leaf modules.
   - `service.scraper.kanso` declares `<requires>` on `service.kanso` and `service.kanso.megacloud` only (zero `plugin.video.kanso` dependency).
   - `context.kanso`, `service.subtitles.kanso`, `metadata.anime.kanso`, `plugin.autowidget.kanso`, `service.kanso.megacloud`, `service.kanso.gatecrasher`, `resource.images.studios.kanso.*`, and `repository.kanso` declare **zero** `<import>` dependencies on `plugin.video.kanso`.
2. **Consumer Tier 2 (`plugin.video.kanso`):**
   - Declares `<import>` dependencies on `service.kanso`, `service.kanso.megacloud`, `service.scraper.kanso`, `context.kanso`, and `service.subtitles.kanso`.
   - Consumes `kanso_service`, `kanso_megacloud`, and `lib/kanso` via `xbmc.python.module`, and syncs offline SQLite DBs (`anime_mappings.db`, slim `v2.9` `anime_metadata.db`) from `database.anime.kanso` GitHub Releases.

---

## 3. 100% GitHub-Native Multi-Channel Hosting Model

- **Zero Custom Domains & Zero Edge Proxies:** `repository.kanso` (`v2.0.0`) points directly to `https://kanso-project.github.io/{repo,omega,piers}/zips/addons.xml.gz` with SHA-256 verification. GitHub Pages serves static assets and TLS natively.
- **Multi-Channel Separation (`repo/` · `omega/` · `piers/`):**
  - `repo/` (all Kodi versions): `repository.kanso`, `resource.images.studios.kanso.coloured`, `resource.images.studios.kanso.white`.
  - `omega/` (`minversion="20.9.1" maxversion="21.89.999"`, `.omega.N` suffixes): `plugin.video.kanso`, `plugin.autowidget.kanso`, `service.kanso`, `service.scraper.kanso`, `service.kanso.megacloud`, `context.kanso`, `service.subtitles.kanso`, `metadata.anime.kanso`, and `service.kanso.gatecrasher`.
  - `piers/` (`minversion="21.90.701"`, `.piers.N` suffixes): `plugin.video.kanso`, `plugin.autowidget.kanso`, `service.kanso`, `service.scraper.kanso`, `service.kanso.megacloud`, `context.kanso`, `service.subtitles.kanso`, `metadata.anime.kanso`, and `service.kanso.gatecrasher`.
- **Dual Artifact Availability:** Each add-on repository publishes `<addon_id>-<version>.zip` + `SHA256SUMS.txt` / `MD5SUMS.txt` permanently to its own **GitHub Releases**, while `repository.kanso` aggregates verified release tags into a zero-bloat orphan build on `kanso-project.github.io`.

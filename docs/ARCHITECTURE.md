# Kanso-Project Ecosystem Architecture (`docs/ARCHITECTURE.md`)

## 1. Repository Topology (12 Standalone Repositories)

Every component that previously lived inside the legacy monorepo, addon repo, mapping DB, and CDN is separated into its own single-purpose GitHub repository under `Kanso-Project/` starting at **`v1.0.0`**:

```
Kanso-Project/
├── kanso-project.github.io/              # GitHub Pages Kodi repo (https://kanso-project.github.io/)
├── repository.kanso/                     # xbmc.addon.repository installer pointing to kanso-project.github.io
├── database.anime.kanso/                 # Automated multi-source SQLite DB builder -> GitHub Releases
├── resource.images.studios.kanso.coloured/
├── resource.images.studios.kanso.white/
├── service.kanso.flaresolverr/           # xbmc.service Cloudflare/WAF solver
├── service.kanso.megacloud/              # xbmc.service + script + module (:4000)
├── metadata.anime.kanso/                 # xbmc.metadata.scraper.tvshows + movies + context
├── service.kanso/                        # xbmc.service + xbmc.python.module (kanso_service)
├── context.kanso/                        # kodi.context.item widget-aware menu
├── service.subtitles.kanso/              # xbmc.subtitle.module VideoOSD bridge
└── plugin.video.kanso/                   # xbmc.python.pluginsource flagship video add-on
```

---

## 2. Acyclic Dependency Hierarchy

1. **Zero-Internal-Dependency Tier 1:**
   - `service.kanso` (`xbmc.service` + `xbmc.python.module`) imports **only** `xbmc.python` and Kodi script modules (`beautifulsoup4`, optional `soupsieve`, optional `web-pdb`, optional `inputstreamhelper`, `pyqrcode`). Its `kanso_service` package contains 10 AST-enforced zero-plugin leaf modules.
   - `context.kanso`, `service.subtitles.kanso`, `metadata.anime.kanso`, `service.kanso.megacloud`, `service.kanso.flaresolverr`, `resource.images.studios.kanso.*`, and `repository.kanso` declare **zero** `<import>` dependencies on `plugin.video.kanso`.
2. **Consumer Tier 2 (`plugin.video.kanso`):**
   - Declares `<import addon="service.kanso" version="1.0.0"/>`, `<import addon="context.kanso" version="1.0.0"/>`, and `<import addon="service.subtitles.kanso" version="1.0.0"/>`.
   - Consumes `kanso_service` via `xbmc.python.module` (`service.kanso/resources/lib`).
   - Optionally calls local HTTP services (`service.kanso.megacloud`, `service.kanso.flaresolverr`) and syncs offline SQLite DBs from `database.anime.kanso` GitHub Releases.

---

## 3. 100% GitHub-Native Hosting Model

- **Zero Custom Domains & Zero Cloudflare Edge Proxies:** `repository.kanso` (`v2.0.0`) points directly to `https://kanso-project.github.io/{repo,omega,piers}/zips/addons.xml.gz` with SHA-256 verification. GitHub Pages manages TLS certificates and HTTP serving natively.
- **Multi-Channel Separation (`repo/` · `omega/` · `piers/`):**
  - `repo/` (all Kodi versions): `repository.kanso` + static studio image packs (`resource.images.studios.kanso.{coloured,white}`).
  - `omega/` (`minversion="20.9.1" maxversion="21.89.999"`): All 7 Omega-tested runtime add-ons (5 dual-channel `.omega` builds + `metadata.anime.kanso`, `service.kanso.flaresolverr`).
  - `piers/` (`minversion="21.90.701"`): All 5 Piers-tested runtime add-ons (`plugin.video.kanso`, `service.kanso`, `context.kanso`, `service.subtitles.kanso`, `service.kanso.megacloud`).
  - `piers/` (`minversion="21.90.701"`): The 4 core Piers-tested add-ons (`plugin.video.kanso`, `service.kanso`, `context.kanso`, `service.subtitles.kanso`) using `+piers` Debian suffixes (`'o' < 'p'`) for automatic Kodi 21 → 22 upgrades.
- **Dual Artifact Availability:** Each add-on repository publishes `<addon_id>-<version>.zip` + checksums permanently to its own **GitHub Releases**, while `repository.kanso` aggregates verified release tags into a zero-bloat orphan build on `kanso-project.github.io`.

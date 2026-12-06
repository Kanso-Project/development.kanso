# Kanso-Project Ideas & Roadmap (`docs/IDEAS_AND_ROADMAP.md`)

Central backlog of upcoming add-on features, channel promotions, performance improvements, and engineering cleanup synced with the **Kanso-Project Roadmap** GitHub Project.

## Active Initiatives

1. **Piers (Kodi 22) Promotion for Omega-Only Add-ons**
   - Test and promote `metadata.anime.kanso` and `service.kanso.flaresolverr` onto the `piers/` channel in `repository.kanso` once verified on live Kodi 22 hardware *(note: `service.kanso.megacloud` `v1.1.0.piers.1` is promoted to `piers/` as a dual-mode `kanso_megacloud` Python module + optional `:4000` HTTP webservice)*.
2. **Fresh Kanso UI Screenshots (`plugin.video.kanso`)**
   - Replace the 8 legacy screenshots (`resources/screenshots/screenshot-01.jpg`..`screenshot-08.jpg`) with fresh Kodi 22 captures showing the Kanso branding, icons, and custom dialogs.
3. **Navigation, Back-Button & Home-Widget Speed Optimization**
   - Analyze `KANSO_METRIC event=route` timing logs (`init_ms`, `build_ms`, `draw_ms`, `post_ms`) from live Kodi hardware to cut back-navigation latency and speed up home-screen widget loading.
4. **v1.1.0 Internal Code Symbol Cleanup (`OtakuBrowser` → `KansoBrowser`)**
   - Dedicated refactor with backward-compatible shims and SQLite/backup schema migration to rename internal non-user-facing symbols (`OtakuBrowser.py`, `resources/lib/indexers/otaku.py`, `browser.api`, `otaku_version`, `otaku_backup_version`).

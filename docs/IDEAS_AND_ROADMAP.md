# Kanso-Project Ideas & Roadmap (`docs/IDEAS_AND_ROADMAP.md`)

Central backlog of upcoming add-on features, channel promotions, performance improvements, and engineering cleanup synced with the **Kanso-Project Roadmap** GitHub Project.

## Active Initiatives

1. **Piers (Kodi 22) Promotion & Experimental Solver Status**
   - `metadata.anime.kanso` (`v2.1.0`) and `service.kanso.megacloud` (`v1.1.0.piers.1`) are live on both `omega/` and `piers/`. `service.kanso.flaresolverr` remains an **Experimental / Linux-Only PoC** on `omega/` only (not recommended for Android TV production).
2. **Fresh Kanso UI Screenshots (`plugin.video.kanso`)**
   - Replace the 8 legacy screenshots (`resources/screenshots/screenshot-01.jpg`..`screenshot-08.jpg`) with fresh Kodi 22 captures showing the Kanso branding, icons, and custom dialogs.
3. **Navigation, Back-Button & Home-Widget Speed Optimization**
   - Analyze `KANSO_METRIC event=route` timing logs (`init_ms`, `build_ms`, `draw_ms`, `post_ms`) from live Kodi hardware to cut back-navigation latency and speed up home-screen widget loading.
4. **v1.1.0 Internal Code Symbol Cleanup (`OtakuBrowser` → `KansoBrowser`)**
   - Dedicated refactor with backward-compatible shims and SQLite/backup schema migration to rename internal non-user-facing symbols (`OtakuBrowser.py`, `resources/lib/indexers/otaku.py`, `browser.api`, `otaku_version`, `otaku_backup_version`).

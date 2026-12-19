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
5. **SeaDex & TsukiHime Full Consolidation (`plugin.video.kanso` → `service.scraper.kanso`)**
   - `service.scraper.kanso/lib/kanso/sources_kanso/torrents/{seadex.py,tsukihime.py}` already hosts the full implementations; retire the remaining legacy bridge copies in `plugin.video.kanso/resources/lib/pages/{seadex.py,tsukihime.py}` in a coordinated release once all callers route solely through `service.scraper.kanso`.
6. **`context.kanso` Icon Theme PNG Deduplication (261,566 B / 255.4 KB Savings)**
   - Deferred from docs-alignment to avoid cross-repo runtime/skin drift. Six byte-identical duplicate PNG pairs exist across the 8 icon themes (`coloured`, `colouredv2`, `exodus`, `exodusv2`, `seren`, `serenv2`, `white`, `whitev2`):
     - `current.png` = `currently_watching.png` (8 themes, `81,002 B` redundant)
     - `on_hold.png` = `paused.png` (7 themes, `72,988 B` redundant)
     - `sort_select.png` = `watch_history.png` (8 themes, `52,117 B` redundant)
     - `onas.png` = `ovas.png` (8 themes, `47,282 B` redundant)
     - `latest.png` = `upcoming.png` (1 theme, `4,454 B` redundant)
     - `airing_anime.png` = `airing_dubbed_anime.png` (1 theme, `3,723 B` redundant)
   - Plan: introduce a small icon alias lookup table in `plugin.video.kanso` / `context.kanso` with regression tests in the next coordinated minor release.
7. **Studio Resource Pack Lowercase Deduplication (`resource.images.studios.kanso.{coloured,white}`)**
   - Both `repo/` studio packs have 100% parity at `185` PNG logos each, including 36 legacy mixed-case filename pairs (e.g. `A-1 Pictures.png` vs `a-1 pictures.png`). Normalize to lowercase slugs and expand toward `context.kanso`'s 494-studio set in a coordinated `v1.1.0` pack release.

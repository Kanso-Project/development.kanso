# Kanso-Project Ideas & Roadmap (`docs/IDEAS_AND_ROADMAP.md`)

Central backlog of upcoming add-on features, channel promotions, performance improvements, and engineering cleanup synced with the **Kanso-Project Roadmap** GitHub Project.

## Active Initiatives

1. **Piers (Kodi 22) Promotion & Cross-OS Solver Parity**
   - `metadata.anime.kanso` (`v2.1.0`), `service.kanso.megacloud` (`v1.1.0.piers.1`), and `service.kanso.gatecrasher` (`v2.1.0`, 100% self-contained pure-Python HTTP/2, stdlib DoH, WAL Session Vault & local QR Web UI with zero external software) are live on both `omega/` and `piers/`.
2. **Fresh Kanso UI Screenshots (`plugin.video.kanso`)**
   - Replace the 8 legacy screenshots (`resources/screenshots/screenshot-01.jpg`..`screenshot-08.jpg`) with fresh Kodi 22 captures showing the Kanso branding, icons, and custom dialogs.
3. **Navigation, Back-Button & Home-Widget Speed Optimization**
   - Analyze `KANSO_METRIC event=route` timing logs (`init_ms`, `build_ms`, `draw_ms`, `post_ms`) from live Kodi hardware to cut back-navigation latency and speed up home-screen widget loading (tracked in `plugin.video.kanso#2`; `plugin.autowidget.kanso v1.3.3` shipped per-plugin-host serialization + 1.5s stagger).

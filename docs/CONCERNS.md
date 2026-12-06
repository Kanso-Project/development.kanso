# Kanso-Project Production Concerns & Telemetry Ledger (`docs/CONCERNS.md`)

Tracks production log audits from the ONN 4K Pro (`10.13.0.16`, Kodi 22) once `plugin.video.kanso` v1.0.0+ is deployed via `https://kanso-project.github.io/`.

Source: strictly read-only HTTP GET `http://10.13.0.16:8081/tail?offset=<N>` via [`development.kanso/scripts/audit_onn_logs.py`](../scripts/audit_onn_logs.py).

## Review Cursor

| Field | Value |
|---|---|
| Log session started | 2026-12-06 01:05:26 (Kodi 22.0-RC2, Android ARM 32-bit) |
| **Last line reviewed** | **2026-12-06 12:43:58.887** (primary durable timestamp cursor) |
| **Next review offset** | **228506** (same-session `/tail?offset=228506` seek fast-path; auto-resets to `0` on rotation) |
| Add-on versions at last review | `plugin.video.kanso v1.0.0.piers.3` + `service.kanso.megacloud v1.1.0.piers.1` + `service.kanso v1.0.0.piers.2` + `context.kanso v1.0.0.piers.2` + `service.subtitles.kanso v1.0.0.piers.2` |

## Review History

| # | Reviewed | Log range | Scope & Result |
|---|---|---|---|
| 2 | 2026-12-06 12:44 | `01:27:05` to `12:43:58` (`110,061` → `228,506` B, 945 lines) | Multi-episode overnight/morning playback & standby session. **`0` Kanso errors, `0` Kanso warnings, `0` canonical concerns (`C-06`–`C-38`).** `standby_throttle` (`standby_throttled` → `resumed`) worked cleanly; warm `root` route `1,906 ms` (`build_ms=68 ms`), cached `animes` `2,655–4,769 ms`. |
| 1 | 2026-12-06 01:13 | `01:05:26` to `01:13:31` (`0` → `110,061` B, 879 lines) | First live `Kanso` Piers baseline after auto-update to `plugin.video.kanso v1.0.0.piers.3` + `service.kanso.megacloud v1.1.0.piers.1`. **`0` Kanso errors, `0` canonical concerns (`C-06`/`C-11`/`C-14`/`C-34`–`C-38`), `0` SQLite errors, `0` orphaned settings.** Auto-changelog (`textviewer.xml`) and resolver failover (`anikoto` dead `fetch.nexabloom.top` → Premiumize MKV + Python chapters + AniSkip `101-191s` auto-skip) confirmed working. |

## Carried-Forward Watch Items

- **Route & Widget Latency (`KANSO_METRIC event=route`):** Measured cold `root` `init_ms=11,446 ms` (Android ARM CPythonInvoker import) and cached `animes` episode lists at `2,996–3,824 ms`. Tracked under `plugin.video.kanso#2` for menu/widget optimization.
- **Dead Mirror Negative Caching:** Observed `anikoto` dead stream `fetch.nexabloom.top` (`media.anix.re` connection refused); resolver failed over cleanly (`advancing to next candidate (14 left)`).
- **SQLite Pool Concurrency:** `0` `sqlite3.ProgrammingError` events observed (`PRODUCTION_CONFIRMED` clean on this session).
- **Legacy Add-ons on Device:** `service.otaku.rpdev v1.3.6` logged 1 harmless exit warning (`plugin.video.otaku.rpdev not ready or disabled; exiting cleanly`) because legacy `otaku.rpdev` add-ons are still installed alongside `Kanso`.

# Kanso-Project Production Concerns & Telemetry Ledger (`docs/CONCERNS.md`)

Tracks production log audits from a live Kodi 22 test device (configured via `$KANSO_LOG_HOST` / `--host <device-ip>`) once `plugin.video.kanso` v1.0.0+ is deployed via `https://kanso-project.github.io/`.

Source: strictly read-only HTTP GET `http://<device-ip>:8081/tail?offset=<N>` via [`development.kanso/scripts/audit_onn_logs.py`](../scripts/audit_onn_logs.py).

## Review Cursor

| Field | Value |
|---|---|
| Log session started | 2026-12-20 10:01:58 (Kodi 22.0-RC2, Android ARM 32-bit) |
| **Last line reviewed** | **2026-12-20 15:08:11.157** (primary durable timestamp cursor) |
| **Next review offset** | **467200** (full `adb pull` of `kodi.old.log` [6,496 lines / 948,121 B; 5,694 new lines after cursor] + `kodi.log` [2,955 lines / 467,200 B] from `<device-ip>`; use `--since "2026-12-20 15:08:11.157"`) |
| Add-on versions at last review | `plugin.video.kanso v1.4.5.piers.1`, `service.kanso.gatecrasher v2.1.6` (updated from `2.1.5` at `10:02:24`; `v1.4.6.piers.1` & `v2.1.7` pending auto-update), `plugin.autowidget.kanso v1.3.3.piers.2`, `service.kanso v1.1.5.piers.1`, `service.scraper.kanso v1.3.0.piers.1`, `service.kanso.megacloud v1.1.0.piers.1`, `context.kanso v1.1.0.piers.1`, `service.subtitles.kanso v1.0.0.piers.2`, `metadata.anime.kanso v2.1.0`, `repository.kanso v2.0.0` |

## Review History

| # | Reviewed | Log range | Scope & Result |
|---|---|---|---|
| 3 | 2026-12-06 15:36 | `12:44:17` to `15:35:51` (`228,506` → `317,270` B, 715 lines) | Active afternoon viewing (`Zero-Wait` 2/2 100%, `HiAnime` `kanso_megacloud`/megaplay extraction, `play_movie`). **`0` Kanso errors; `2` Kanso warnings** (`CPythonInvoker(78)` SWIG leak + 3.4s thread wait on `play_movie` exit; 1 transient `simkl` ep 1 update `False` → queued retry); `1` external CDN `C-14` (`peer(56)`). Surfaced concrete optimization targets (see Watch Items). |
| 2 | 2026-12-06 12:44 | `01:27:05` to `12:43:58` (`110,061` → `228,506` B, 945 lines) | Multi-episode overnight/morning playback & standby session. **`0` Kanso errors, `0` Kanso warnings, `0` canonical concerns (`C-06`–`C-38`).** `standby_throttle` (`standby_throttled` → `resumed`) worked cleanly; warm `root` route `1,906 ms` (`build_ms=68 ms`), cached `animes` `2,655–4,769 ms`. |
| 1 | 2026-12-06 01:13 | `01:05:26` to `01:13:31` (`0` → `110,061` B, 879 lines) | First live `Kanso` Piers baseline after auto-update to `plugin.video.kanso v1.0.0.piers.3` + `service.kanso.megacloud v1.1.0.piers.1`. **`0` Kanso errors, `0` canonical concerns (`C-06`/`C-11`/`C-14`/`C-34`–`C-38`), `0` SQLite errors, `0` orphaned settings.** Auto-changelog (`textviewer.xml`) and resolver failover (`anikoto` dead `fetch.nexabloom.top` → Premiumize MKV + Python chapters + AniSkip `101-191s` auto-skip) confirmed working. |
| 4 | 2026-12-11 21:40 | `01:31:32` to `21:32:02` (full session, 12,191 lines, via `adb pull`) | Re-review of a ~20h session under `plugin.video.kanso v1.3.0.piers.3`. **`0` Kanso `error` lines, `0` `plugin.autowidget.kanso`/`service.kanso`/`service.scraper.kanso` errors or warnings, `0` Python tracebacks from Kanso.** `~45` Kanso `warning` lines, all resolver/playback-failover related (see C-50..C-53). SeaDex/TsukiHime/Zero-Wait (`72` events) healthy. 11 `failover` metrics: 9 succeeded, 2 failed (`premature_eof`). New concerns C-50..C-58 logged below. All 11 Python tracebacks, 31 `Empty batch call`, 186 `Passing None` are third-party (see Non-Kanso table). |
| 5 | 2026-12-12 18:05 | `kodi.old.log` `12-11 21:32:02` → `12-12 00:14:11` (1,737 lines) + `kodi.log` `12-12 02:54:09` → `18:02:58` (5,863 lines) | **CRITICAL C-55 confirmation:** `kodi.old.log` ended in a **native 32-bit `SIGABRT` crash (`status=6`, `pss=1.9GB`, `rss=1.2GB`) at `2026-12-12 00:14:13`** after `MemoryWatermarkGuard` fired **11 more times** (`VmSize` climbed `3538.2MB → 3703.6MB`, `138` `OutputPicture` timeouts). In the new 15h `kodi.log` session: **`0` Kanso errors, `0` Kanso Python tracebacks, `0` `plugin.autowidget.kanso`/`service.kanso`/`service.scraper.kanso` errors or warnings**, `5` Kanso warnings (C-50/C-51/C-52/C-53). New `C-59` logged for `SIGABRT` exit confirmation & `root`/`watch_history` `init_ms` spikes (`54–68s`). |
| 6 | 2026-12-19 19:45 | `kodi.old.log` `12-19 00:04:56` → `17:32:19.186` (5,077 lines) + `kodi.log` `12-19 17:34:15` → `19:35:04.649` (1,836 lines) | Full ADB audit from `<device-ip>` on `plugin.video.kanso v1.3.17.piers.1` + `plugin.autowidget.kanso v1.3.2.piers.1`. **`0` Kanso Python tracebacks, `0` `MemoryWatermarkGuard` fires, `0` errors/warnings across all 6 companion add-ons, `10/10` (100%) `Zero-Wait` hits.** Identified **C-60 (High)**: cross-host `kanso.megaplay.dead` negative-cache poisoning caused all `8` `is not playable` errors (`mal_id=61987` Ep `2,5,6,7,8,9,10,11`). `dumpsys activity exit-info` showed two 32-bit `SIGSEGV` (`status=11`) exits (`00:04:29`, `17:32:21`). Concurrent AutoWidget dequeues drove `C-58` `init_ms` spikes (`48.7–55.1s` vs `1.2–3.8s` idle). |
| 7 | 2026-12-20 00:30 | `kodi.old.log` `12-19 19:47:13.538` → `23:57:24.250` (2,453 new lines) + `kodi.log` `12-19 23:57:26.499` → `12-20 00:26:41.241` (802 lines) | Full ADB audit from `<device-ip>` across two live CDN auto-updates (`20:18` to `v1.3.18.piers.2` + `autowidget v1.3.3.piers.2` + `scraper v1.2.5.piers.1`; `23:55` to `v1.4.0.piers.1` + `scraper v1.3.0.piers.1` + `context v1.1.0.piers.1`). **`0` Kanso Python tracebacks, `0` `is not playable` errors, `0` `MemoryWatermarkGuard` fires, `9/9` (100%) `Zero-Wait` hits, and `0` errors/warnings in `kodi.log` (`v1.4.0`).** **Resolved (`PRODUCTION_CONFIRMED`):** `C-60`, `C-51`, `C-53`, `C-54`, `C-56`, `C-57`. **AutoWidget per-plugin-host serialization (`C-58`) `PRODUCTION_CONFIRMED`** (`0` same-host concurrent dequeues; `kodi.log` `init_ms` median `2,485 ms`, max `6,971 ms`). `dumpsys activity exit-info` recorded 1 post-hot-upgrade 32-bit `SIGSEGV` (`23:57:24.545`, `pss=0.99GB`, `rss=1.1GB`, `C-55`/`C-59` remains open). |
| 8 | 2026-12-20 15:13 | `kodi.old.log` `12-20 00:31:40.366` → `09:48:07.155` (5,694 new lines) + `kodi.log` `12-20 10:01:58.645` → `15:08:11.157` (2,955 lines) | Read-only ADB audit from `<device-ip>`. Live stack is **`plugin.video.kanso v1.4.5.piers.1`** + **`service.kanso.gatecrasher v2.1.6`** (`v1.4.6.piers.1` & `v2.1.7` pending auto-update). **`0` Kanso Python tracebacks**, **`0` `BrokenPipeError`**, **`0` `MemoryWatermarkGuard` fires**, **`0` `Invalid setting`**, **`6/6` (100%) `Zero-Wait` hits**, `5` scrapes (`0` zero-cached), `route init_ms` median **`1,670 ms`** (p90 `3,854 ms`). Reproduced `v2.1.6` save race (`failed to load addon settings` + `127.0.0.1` bounce at `10:24:51`, fixed in `v2.1.7`). **`kodi.old.log` ended in a steady-state 32-bit `SIGABRT` (`status=6`, `09:48:07.324`, `pss=1.4GB`, `rss=1.0GB`)** — `C-55`/`C-59` remains High/Open. |

## Carried-Forward Watch Items

- **Route & Widget Latency (`KANSO_METRIC event=route`):** Measured cold `root` `init_ms=11,446 ms` (Android ARM CPythonInvoker import) and cached `animes` episode lists at `2,996–3,824 ms`. Tracked under `plugin.video.kanso#2` for menu/widget optimization.
- **Dead Mirror Negative Caching:** Observed `anikoto` dead stream `fetch.nexabloom.top` (`media.anix.re` connection refused); resolver failed over cleanly (`advancing to next candidate (14 left)`).
- **SQLite Pool Concurrency:** `0` `sqlite3.ProgrammingError` events observed (`PRODUCTION_CONFIRMED` clean on this session).
- **Legacy Add-ons on Device:** `service.otaku.rpdev v1.3.6` logged 1 harmless exit warning (`plugin.video.otaku.rpdev not ready or disabled; exiting cleanly`) because legacy `otaku.rpdev` add-ons are still installed alongside `Kanso`.

## Open Concerns (Review #4, 2026-12-11)

| ID | Severity | Concern | Evidence (2026-12-11) | Suggested fix |
|---|---|---|---|---|
| C-50 | High | **`anikoto` host `fetch1.nexabloom.top` is dead/unreliable but retried on almost every play.** `Resolver: Playback startup failed for provider=anikoto host=fetch1.nexabloom.top` x19 (mal 28907, 31637, 53263). Breaker only trips after 3-4 errors, `300s` then `900s` (`16:34:22`, `17:56:10`), then re-tries. | first `04:23:31`, last `21:21:08` | Persist host-health across scrapes (24h negative cache like `domains.is_mirror_healthy`); skip host before startup; prefetch-probe first segment. Same family as old C-46. |
| C-51 | High | **HiAnime fallback is a proxy of the same dead host.** `hianime` `host=megacloud.animanga.fun` startup failed x5; `could not verify https://upcloud.animanga.fun/proxy?url=...fetch1.nexabloom.top...master.m3u` x4+. The "alternate" candidate gives no redundancy. Also `no xbmc playing source found; aborting candidate for failover` x5. | `16:12`, `16:13`, `16:36`, `18:26`, `21:19` | Unwrap `proxy?url=` and apply C-50 host health to the inner host; deprioritize candidates whose inner host tripped; fail fast (`no xbmc playing source` took ~55-65s each). |
| C-52 | Medium | **Torrent/debrid CDN hosts failing at startup.** `Tio (NyaaSi)`/`tsukihime` on `*-cdn2-ovh-bea.energycdn.com` x6 (`1-`,`4-`,`8-` nodes). `peer(56)` x5. | `05:08:13`, `16:12:27`, `21:20:41`, `21:21:08` | Treat as C-14 (external Premiumize CDN). Retry once same-host, then rotate to next candidate sooner; consider per-node breaker. |
| C-53 | Medium | **Failover not always successful: `premature_eof` x4 (`2` `success=false`).** `16:35:24` ep4 attempt=2, `18:00:42` ep9 attempt=1 failed. Plus `Failed to start video playback` x4 (`05:07:58`, `17:58:05`, `18:26:07`, `20:33:52`) and 1 successful-hianime `premature_eof` retry. | see left | Log inner cause with `premature_eof` (host, bytes, segment); retry next candidate immediately instead of waiting for player abort; surface toast on final failure. |
| C-54 | Medium | **`nekotube.cc` disguised HLS segments break inputstream.adaptive.** Segments named `.jpg/.png/.ico/.js/.txt/.html` -> `CCurlFile::Open ... Failed with code 0`, `Could not connect to server(7)`, `Codec id 27 require extradata`, `Cannot get video stream to link included stream id: 1003`. `258` log lines mention nekotube (about 4-6 attempts per play). | `04:23:27` .. `16:34:20` | Verify manifest + first segment before handing off (relates to C-50 proxy chain); mark host bad on connect failure. |
| C-55 | Medium | **Memory guard firing on 32-bit ARM.** `MemoryWatermarkGuard ... VmRSS=1205-1267MB (watermark 1408), VmSize=3407-3538MB (guard 3400MB) -> throttle_gc_trim` x3 (`20:51:04`, `21:06:06`, `21:21:07`, `service_loop`). VmSize already over the 3400MB guard after ~19h uptime. Related to C-37. | `20:51` .. `21:21` | Not a crash yet. Watch for `bad_alloc`; consider restart-recommendation toast, lower `filecache.memorysize`, and checking `reuselanguageinvoker` leak growth (VmSize, not RSS, is the trigger). |
| C-56 | Low | **AnimePahe is permanently failing.** `search API returned no or invalid JSON` x42 on `animepahe.pw` + `translate.goog` fallback (~2-4s wasted/scrape); cooldown log (`cooling down after recent failure`) seen x10, so cooldown works but resets. | whole session | Extend negative cooldown (>=6h) or auto-disable after N consecutive failures; skip translate.goog fallback when primary returns HTML challenge. |
| C-57 | Low | **Empty-result providers.** `0 cached` counts: `bitsearch` 22, `tsukihime` 18, `piratebay` 15, `seadex` 9, `nekobt` 5, `nyaa` 1. `bitsearch` is consistently useless; `seadex`/`tsukihime` zeros are expected for shows with no entry (verify `seadex` 0 is "no entry" not an error). `part_filter` dropped `1 part mismatch` on 13 scrapes (benign). | whole session | Consider adaptive per-provider skipping of `bitsearch`; confirm SeaDex/TsukiHime log distinguishes "no entry" from failure. |
| C-58 | Low | **Slow Kanso routes (`KANSO_METRIC event=route`).** `init_ms` median `4.2s`, max `54s` (144+ samples). Widget/browse routes `trending_*_tv_show` `total_ms` 75-150s (`build_ms` 90-109s under scrape/widget load), `root` `init=51.7s` once. Blocking `play` routes report `total_ms` 1.2M-2.1M ms (session length; already excluded from rollups by `eb9759a`). | whole session | `plugin.video.kanso` `reuselanguageinvoker=false` => cold interpreter each route; look at AniList/metadata build under concurrent widget refreshes (stagger vs AutoWidget queue). |

### Kanso add-ons with no findings
- `plugin.autowidget.kanso v1.2.4.piers.1`: `0` errors/warnings, cache read/write loop healthy. Perf work (reuse invoker, batched directory items, settle window, coalescing) is implemented locally as uncommitted **v1.3.0** and not yet tested/released. `VideoInfoScanner` starts (`7`) are from third-party `/fake/path/to/force/refresh/on/home` (not in Kanso code), not AutoWidget (Legacy Library Reload now off).
- `service.kanso`, `service.scraper.kanso`: `0` errors/warnings.
- Healthy: SeaDex + TsukiHime scraping, `Zero-Wait` (`72` log events), chapter/AniSkip auto-skip, Premiumize failover (`9/11` successful).

### Non-Kanso items seen this session (informational)

| Severity | Item | Count | Owner |
|---|---|---|---|
| Medium | `RuntimeError: Kodi is not playing any file` in `tmdbhelper/lib/monitor/player.py:438 get_playingitem` (`onAVChange`) | 11 tracebacks | `plugin.video.themoviedb.helper` |
| Low | `TRAKT: request failed ... status=404` (same 5 IDs x12) | 60 | `plugin.video.umbrella` |
| Low | `JSONRPC: Empty batch call` | 31 | external client |
| Low | `Passing None where a string is expected` | 186 | mostly `themoviedb.helper` |
| Low | `OutputPicture - timeout waiting for buffer` / `CDVDMessageQueue ... MSGQ_NOT_INITIALIZED` | 34 / 20 | Kodi video pipeline |
| Low | `Control 57 in window 10025 ... can't focus` | 6 | skin |
| Cosmetic | `CCurlFile 404` for `script.service.{megacloud,flaresolverr}/icon.png`, `remote_url` setting error | seen 12-07 | legacy `repository.rpdev` add-ons still installed on device |

## Review #5 Update & New Findings (2026-12-12)

### Escalated / Confirmed Open Concerns

| ID | Severity | Status / New Evidence (`12-11 21:32` → `12-12 18:03`) | Actionable Next Step |
|---|---|---|---|
| C-55 / C-37 | **Critical** | **Confirmed native 32-bit ARM `SIGABRT` crash.** In `kodi.old.log` tail (`21:32`–`00:14`), `MemoryWatermarkGuard` fired **11 more times** (`VmRSS=1194.7–1269.3MB`, `VmSize` climbed **`3649.6MB → 3703.6MB`**). `dumpsys activity exit-info` confirms `2026-12-12 00:14:13.120 pid=2860 reason=5 (APP CRASH(NATIVE)) status=6 pss=1.9GB rss=1.2GB` immediately after `Vacuuming databases: 50.344 sec`. New `kodi.log` (`02:54`–`18:02`) has `0` guard fires so far after restart. | Treat `VmSize >= 3400MB` as critical (not just `throttle_gc_trim`): trigger proactive restart-warning toast, audit 32-bit `VmSize` growth sources (`Vacuuming`, HLS `inputstream.adaptive`, `libass`, `filecache.memorysize`, cold-boot plugin churn), and avoid running heavy DB vacuum/auto-maintenance when `VmSize > 3200MB`. Also note historical `exit-info`: `12-11 01:27` `APP CRASH(EXCEPTION)`, `12-09/12-08/12-07` `SIGNALED(11)` (`SIGSEGV`), `12-07` `LOW_MEMORY` & `ANR`. |
| C-50 | High | Still recurring in `kodi.log` (`12-12`): `anikoto` `host=fetch1.nexabloom.top` playback startup failed **2×** (`17:44:14` `mal_id=8917 ep=1`, `7` mentions total), advancing cleanly to next candidate. | Persist 24h negative host-health cache across scrapes/sessions. |
| C-51 | High | `no xbmc playing source found; aborting candidate for failover` occurred **1×** in `kodi.log` (`12-12`). | Unwrap `proxy?url=` and apply C-50 host health to inner host; fail fast. |
| C-52 | Medium | `Tio (NyaaSi)` `host=6-cdn2-ovh-bea.energycdn.com` playback startup failed **1×** (`mal_id=11757 ep=4`); `peer(56)` CURL receive errors **8×** (`03:59`–`14:28`). | External Premiumize CDN reset; rotate to next candidate sooner on startup fail. |
| C-53 | Medium | `Failed to start video playback` **1×** (`03:49:40`). `0` `premature_eof` events in `12-12` session. | Log inner cause & surface toast on final failure. |
| C-54 | Medium | `nekotube.cc` disguised HLS segment mentions dropped from `258` → **`18`** in `kodi.log` (`12-12`), still failing when hit. | Probe manifest + first segment before handing to `inputstream.adaptive`. |
| C-56 | Low | `AnimePahe: search API returned no or invalid JSON` **14×** (`cooling down` **2×**). | Extend negative cooldown (≥6h) or auto-disable after N consecutive failures. |
| C-57 | Low | `0 cached` counts across `9` scrapes in `12-12`: `bitsearch` **`3/8`**, `piratebay` **`1/9`**, `seadex` **`0/9`**, `tsukihime` **`0/9`**, `nyaa` **`0/7`**, `animetosho` **`0/7`**, `nekobt` **`0/9`**. `seadex` & `tsukihime` are **100% hit rate** in this session! Only `bitsearch` and `piratebay` had zeros. | Consider adaptive skipping / deprioritizing `bitsearch`. |
| C-58 | Low | Route latency (`277` samples in `12-12`): `init_ms` median **`3.0s`** (down from `4.2s`), p90 **`5.4s`**, max **`68.0s`** (`root` `total=73.3s` with `init=68.0s`; `watch_history` widget `total=55.5s` with `init=53.9s`). `11` non-blocking routes >20s (worst: `trending_last_season_tv_show` `modal` `136.7s`, `init=50.1s` + `build=86.0s`). | Investigate `reuselanguageinvoker` feasibility for `plugin.video.kanso` and ship uncommitted `plugin.autowidget.kanso v1.3.0` (which already enables it + Home-load settle window) to cut CPU/invoker contention during `Home` reloads. |

### Kanso Add-ons Clean in Review #5 (`12-12`)
- `plugin.autowidget.kanso v1.2.4.piers.1`: **`0` errors, `0` warnings**. (`VideoInfoScanner` started **`19×`** in `12-12` — all `19×` matched `/fake/path/to/force/refresh/on/home`, which does **not** exist in any Kanso production addon, confirming Legacy Library Reload is off and the scans are external.)
- `service.kanso v1.1.0.piers.2`, `service.scraper.kanso v1.2.0.piers.2`, `service.kanso.megacloud v1.1.0.piers.1`: **`0` errors, `0` warnings**.
- `Zero-Wait` hits: **`4`** logged in `12-12`.

### Non-Kanso Items Seen in Review #5 (Informational)
- `plugin.video.themoviedb.helper`: `3` `PythonToCppException` tracebacks + `1` `CPythonInvoker(25)` warning.
- `script.artistslideshow`: `3` `CPythonInvoker` warnings.
- `plugin.video.umbrella`: `120` `TRAKT: request failed ... status=404` warnings.
- External JSON-RPC / skin / Kodi pipeline: `36` `JSONRPC: Empty batch call`, `337` `Passing None where a string is expected`, `10` `Control 57 in window 10025 ... can't focus`, `138` (`kodi.old.log` tail) + `13` (`kodi.log`) `OutputPicture - timeout waiting for buffer`, `4` `MSGQ_NOT_INITIALIZED`, `19` `/fake/path/to/force/refresh/on/home` `VideoInfoScanner` scans.

## Review #6 Update & New Findings (2026-12-19)

### New & Updated Concerns (`12-19 00:04:56` → `19:35:04.649`)

| ID | Severity | Status / New Evidence (`2026-12-19`) | Actionable Next Step |
|---|---|---|---|
| C-60 | **High** | **Cross-host `kanso.megaplay.dead` negative-cache poisoning (Fixed on `main`).** `_series_cache_key()` keyed solely on `mal_id:lang` without hostname (`netloc`), persisting `1800s` in `Window(10000)` `kanso.megaplay.dead`. When `HiAnime` probed `zokoanime.video/stream/mal/61987/*/dub` (`No player id`), it wrote `61987:dub` and immediately suppressed `Anikoto`'s healthy `megaplay.buzz` and `megaplays.se` lookups on the next episode (`~15–21m` later), causing all **8** `Item 'plugin://plugin.video.kanso/play/61987/{2,5,6,7,8,9,10,11}' is not playable` errors (`6` in `kodi.old.log`, `2` in `kodi.log`) and suppressing `Anikoto` on `mal_id=63431` Ep 5 & 7. On Ep 11, a `megaplay.buzz` miss also immediately poisoned `megaplays.se`. | Fixed in lockstep across `plugin.video.kanso/resources/lib/ui/megaplay_extractor.py` and `service.scraper.kanso/lib/kanso/modules/extractors.py` by scoping `_series_cache_key()` to `host:mal_id:lang` (normalized lowercase hostname, ignoring legacy 2-part keys on load). Ready for next patch release (`plugin.video.kanso`, `service.scraper.kanso`). |
| C-55 / C-59 | **High** | **`0` `MemoryWatermarkGuard` fires** across both `2026-12-19` logs, but `dumpsys activity exit-info` recorded two native 32-bit `SIGNALED` `status=11` (`SIGSEGV`) exits on `2026-12-19`: `00:04:29.717` (`pid=16245`, `pss=1.8GB`, `rss=1.1GB`, `importance=400`) and `17:32:21.865` (`pid=24796`, `pss=1.3GB`, `rss=0.90GB`, `importance=100`, immediately after 2 simultaneous `plugin.video.kanso` AutoWidget dequeues `107 ms` apart at `17:32:19.079`/`.186`). | Continue monitoring `SIGSEGV` frequency after deploying AutoWidget per-plugin-host serialization (reduces concurrent cold CPython invoker memory/CPU spikes on 32-bit ARM). |
| C-58 | Medium | **Route `init_ms` contention (`plugin.video.kanso#2`):** `kodi.old.log` (`142` route events, `126` non-blocking): `init_ms` median **`2,842 ms`**, avg `5,599 ms`, p90 `7,237 ms`, max **`55,050 ms`** (`browse_year`), with concurrent widget/browse bursts pushing `init_ms` to `48.7–55.1s` and `total_ms` to `67.1–71.6s`. Uncontended `kodi.log` (`43` events, `33` non-blocking): `init_ms` median `3,771 ms`, max `13,315 ms`, min **`1,193 ms`**. | Implemented addon-agnostic per-plugin-host serialization + `1.5s` inter-item stagger in `plugin.autowidget.kanso/resources/lib/refresh.py` (`RefreshService._processQueue`) so 2 workers never concurrently invoke the same `plugin://<addon_id>` while distinct plugins still refresh in parallel. |
| C-50 | Medium | `fetch1.nexabloom.top` appeared `13×` (`kodi.old.log`) + `4×` (`kodi.log`) with clean failover; `0` Kanso tracebacks. | Still warrants persistent cross-scrape host-health negative caching when prioritized. |
| C-52 / C-14 | Low | `peer(56)` CURL receive errors: `20×` (`kodi.old.log`), `0×` (`kodi.log`). | External CDN reset; watch for recurrence. |
| C-53 | Low | `premature_eof`: `1×` (`kodi.old.log` `13:36:31` `mal_id=61987` ep 3 `success=false`), `0×` (`kodi.log`). | Monitor after `C-60` fix ensures `Anikoto` + `megaplays.se` failover candidates stay available. |
| C-54 / C-56 | Improved | `nekotube.cc`: **`0×`** across both logs. `AnimePahe: search API returned no or invalid JSON`: **`0×`** across both logs. | Keep watching on future audits. |

### Kanso Add-ons Clean in Review #6 (`12-19`)
- `plugin.autowidget.kanso v1.3.2.piers.1`, `service.kanso v1.1.5.piers.1`, `service.scraper.kanso v1.2.4.piers.1`, `service.kanso.megacloud v1.1.0.piers.1`, `context.kanso v1.0.0.piers.2`, `service.subtitles.kanso v1.0.0.piers.2`, `metadata.anime.kanso v2.1.0`: **`0` errors, `0` warnings**.
- `Zero-Wait` hits: **`10/10` (100% hit rate)** (`4` in `kodi.old.log` + `6` in `kodi.log`); `0` `C-06`/`C-11`/`C-34`–`C-38` concerns; `0` Kanso Python tracebacks.

### Non-Kanso Items Seen in Review #6 (Informational)
- `plugin.video.umbrella`: `96` (`kodi.old.log`) + `12` (`kodi.log`) `TRAKT: request failed ... status=404` warnings.
- `plugin.video.themoviedb.helper`: **`0`** Python tracebacks in both logs.
- External JSON-RPC / Kodi pipeline: `35` + `5` `JSONRPC: Empty batch call`, `10` + `4` `OutputPicture - timeout waiting for buffer`, `5` + `1` `VideoInfoScanner` scans.

## Review #7 Update & Resolved Concerns (2026-12-20)

### Resolved Concerns (`PRODUCTION_CONFIRMED` in Review #7)

| ID | Original Severity | Resolution & Live Production Proof (`2026-12-19 19:47` → `2026-12-20 00:26`) |
|---|---|---|
| **C-60** | High | **`PRODUCTION_CONFIRMED` on `plugin.video.kanso v1.3.18.piers.2` & `v1.4.0.piers.1` + `service.scraper.kanso v1.2.5.piers.1` & `v1.3.0.piers.1`.** Direct live verification: after `HiAnime` hit `MegaPlay: No player id` on `zokoanime.video` (`20:39:00` `mal_id=63431` Ep 10 and `21:43:10` `mal_id=64254` Ep 1), `Anikoto` STILL resolved cleanly 17–20 minutes later (well inside the `1800s` negative-cache TTL) and returned `1` source on Ep 11 (`20:59:44`) and Ep 2 (`22:00:34`, `Zero-Wait hit`). **`0` `is not playable` errors** across all 12 scrapes after `20:18:25` (down from `8` in Review #6). |
| **C-51** | High | **`PRODUCTION_CONFIRMED` clean (2 consecutive reviews, 24h+).** **`0×`** `upcloud.animanga.fun/proxy?url=` or `no xbmc playing source found` events across both Review #6 and Review #7; `HiAnime` cleanly extracted `3` streams (`megaplay.buzz`) on `mal_id=54852` Ep 1–5 including `v1.4.0.piers.1`. |
| **C-53** | Medium | **`PRODUCTION_CONFIRMED` clean.** **`0×`** `premature_eof`, **`0×`** `Failed to start video playback`, **`0×`** failed failovers, and **`9/9` (100%)** `Zero-Wait` hits across Review #7 once `C-60` restored full embed candidate availability. |
| **C-54** | Medium | **`PRODUCTION_CONFIRMED` clean (2 consecutive reviews, 24h+).** **`0×`** `nekotube.cc` disguised HLS segment errors across both Review #6 and Review #7 (down from `258×` in Review #4 and `18×` in Review #5). |
| **C-56** | Low | **`PRODUCTION_CONFIRMED` clean (2 consecutive reviews, 24h+).** **`0×`** `AnimePahe: search API returned no or invalid JSON` errors across both Review #6 and Review #7 (down from `42×` in Review #4 and `14×` in Review #5). |
| **C-57** | Low | **`PRODUCTION_CONFIRMED` resolved (upstream recovered; no skipping needed).** Across 12 scrapes in Review #7, `bitsearch` yielded **`11/12` (`91.7%`) hits (`104` cached torrents; `15` in `kodi.log`)**, `tsukihime` `12/12` (`185`), `torrentio` `12/12` (`185`), `nyaa` `12/12` (`124`), `nekobt` `12/12` (`87`), `animetosho` `11/12` (`175`), `piratebay` `9/12` (`10`), and `seadex` `6/12` (`6`, `1/1` on `mal_id=54852`, `0` only on newly-airing shows without SeaDex entries). |

### Active Open Concerns (Post-Review #7)

| ID | Severity | Status & Review #7 Evidence (`12-19 19:47` → `12-20 00:26`) | Actionable Next Step |
|---|---|---|---|
| **C-55 / C-59** | **High** | **`0` `MemoryWatermarkGuard` fires** across all 5,091 lines, but `dumpsys activity exit-info` recorded 1 new native 32-bit `SIGNALED` `status=11` (`SIGSEGV`) at **`2026-12-19 23:57:24.545`** (`pid=30626`, `importance=100`, `pss=0.99GB`, `rss=1.1GB`), ~2 min after Kodi hot-updated `context.kanso`, `service.scraper.kanso`, and `plugin.video.kanso` to `v1.4.0` during active widget refreshes (`L4289: Unable to find plugin `). | Monitor steady-state `SIGSEGV` frequency without mid-session hot add-on upgrades; evaluate `VmSize > 3200 MB` DB-vacuum guard if native exits recur in steady state. |
| **C-58** | Low–Med | **AutoWidget per-plugin-host serialization (`plugin.autowidget.kanso v1.3.3.piers.2`) `PRODUCTION_CONFIRMED`:** **`0` same-host concurrent AutoWidget dequeues** post-`20:18:39`. Fresh `kodi.log` (`v1.4.0`, `n=19` non-blocking routes): `init_ms` median **`2,485 ms`**, avg `3,110 ms`, p90 `5,962 ms`, max **`6,971 ms`** (`0` routes > 10s). Remaining `33–71s` `init_ms` spikes in `kodi.old.log` (`6` interactive routes) all coincided with concurrent third-party `plugin.video.umbrella` Trakt 404 storms + `VideoInfoScanner` (`/fake/path/...`) saturating CPU during cold CPython startup. | Tracked in `plugin.video.kanso#2`: evaluate `reuselanguageinvoker` feasibility & menu back-navigation caching so `plugin.video.kanso` avoids cold interpreter startup during third-party CPU bursts. |
| **C-50** | Low (Watch) | **Upstream recovered in Review #7:** `fetch1.nexabloom.top` played **`2/2` full episodes cleanly to EOF** (`21:44:06`→`22:06:24` = 22m 18s; `22:19:30`→`22:40:13` = 20m 43s) with **`0` playback startup failures** (`2` post-EOF `CCurlFile::Stat` probes occurred 1s after `VideoPlayer: eof`). | Downgraded to Low/Watch; persistent 24h cross-scrape host-health cache remains an optional resilience enhancement if upstream flakes return. |
| **C-52 / C-14** | Low (Watch) | **`0×` `peer(56)` CURL errors** and **`0×` `energycdn.com` startup failures** (`8-cdn2-ovh-bea.energycdn.com` played cleanly at `00:20:09`). | Passive watch (external Premiumize CDN resets). |

### Live `v1.4.0` Stack & Minor Observations (Review #7)
- **Full `v1.4.0` CDN Verification (`kodi.log` `23:57:26` → `00:26:41`):** **`0` Kanso errors, `0` Kanso warnings, `0` Python tracebacks**, `clean_settings: Settings file clean — no orphaned settings found`, `0` missing icons (`context.kanso v1.1.0.piers.1`), consolidated `service.scraper.kanso v1.3.0.piers.1` returned `seadex: 1` + `tsukihime: 14` + all 6 other torrent providers + `Anikoto: 1` + `HiAnime: 3` (`74` cached torrents + `4` embeds), AniSkip intro/outro + cached season-pack pre-scrape bypass worked cleanly.
- **Minor one-off observations in `kodi.old.log`:**
  - `20:18:08.970`: `CPythonInvoker(2, plugin.autowidget.kanso/service.py): script didn't stop in 5 seconds - let's kill it` occurred on legacy `plugin.autowidget.kanso v1.3.2` while Kodi hot-upgraded it to `v1.3.3.piers.2` mid-queue (`0` occurrences on `service.kanso` or `autowidget v1.3.3`).
  - `22:19:56.082`: 1 transient warning `Native Subtitles: search_all_services timeout exceeded (slow=['animetosho'])` (non-blocking; other subtitle services returned cleanly).
- **Non-Kanso Items Seen in Review #7 (Informational):**
  - `plugin.video.umbrella`: `30` (`kodi.old.log` post-cursor) + `6` (`kodi.log`) `TRAKT: request failed ... status=404` warnings.
  - `plugin.video.themoviedb.helper`: **`0`** Python tracebacks in both logs.
  - External JSON-RPC / Kodi pipeline: `8` + `1` `JSONRPC: Empty batch call`, `46` + `21` `Passing None where a string is expected`, `18` + `0` `OutputPicture - timeout waiting for buffer`, `10` + `0` `Control 57 in window 10025`, `5` + `1` `/fake/path/to/force/refresh/on/home` `VideoInfoScanner` scans.

## Review #8 Update & Findings (2026-12-20)

> **Device Update Lag:** At `15:08:11`, the live device was on `plugin.video.kanso v1.4.5.piers.1` and `service.kanso.gatecrasher v2.1.6`. Neither `plugin.video.kanso v1.4.6.piers.1` nor `service.kanso.gatecrasher v2.1.7` had auto-updated on the device yet; both will be passively verified in Review #9.

### Active Concerns & Gatecrasher Findings (`12-20 00:31` → `15:08`)

| ID | Severity | Status & Review #8 Evidence (`kodi.old.log` post-cursor + `kodi.log`) | Actionable Next Step |
|---|---|---|---|
| **C-55 / C-59** | **High** | **Steady-state native 32-bit `SIGABRT` confirmed:** `kodi.old.log` ended at `2026-12-20 09:48:07.155` with `ApplicationExitInfo #0` at **`09:48:07.324`** (`pid=12271`, `reason=5 (APP CRASH(NATIVE))`, `status=6`, `importance=100`, `pss=1.4GB`, `rss=1.0GB`). **`0` `MemoryWatermarkGuard` fires** preceded the crash, and no hot add-on upgrade was occurring (only concurrent Kanso browse + AutoWidget dequeue + third-party `plugin.video.umbrella` Trakt 404 storm). | `C-55`/`C-59` is **not** limited to hot-upgrades. Evaluate proactive low-RAM/steady-state `VmSize` / `pss` mitigations on 32-bit ARM. |
| **C-61** (new, fixed upstream) | Medium | **`service.kanso.gatecrasher v2.1.6` Web UI → Kodi `settings.xml` save race:** At `10:24:51.275`, `CAddon[service.kanso.gatecrasher]: failed to load addon settings from special://profile/addon_data/service.kanso.gatecrasher/settings.xml`, bouncing the listener briefly to `127.0.0.1:8191` (`10:24:51.328`) before recovering to `0.0.0.0:8191` (`10:24:51.592`). **`0` `BrokenPipeError` events.** | Already fixed in `service.kanso.gatecrasher v2.1.7` (`FIXED_VERIFIED_LOCAL_E2E`, awaiting device auto-update for `PRODUCTION_CONFIRMED`). |
| **C-58** | Low–Med | `kodi.old.log` (`n=176` non-blocking): `init_ms` median **`2,045 ms`**, p90 `7,303 ms`, max `46,156 ms` (`14` > 10s). `kodi.log` (`n=219` non-blocking): median **`1,670 ms`**, p90 `3,854 ms`, max `37,155 ms` (`5` > 10s). | Continue tracking under `plugin.video.kanso#2`. |
| **C-50 / C-52** | Low (Watch) | `kodi.old.log`: `fetch1.nexabloom.top` `8×`, `energycdn.com` `10×` (`peer(56)` `9×`), `AnimePahe invalid JSON` `34×` (prior to `v2.1.6` / cookie sync), `4×` `is not playable` (`38940/1..3` with `3×` `script didn't stop`, `play_movie/59654/`). `kodi.log` (`v1.4.5` + `v2.1.6`): **`0×` `peer(56)`**, **`0×` `energycdn.com`**, **`0×` `is not playable`**, **`0×` `script didn't stop`**, `fetch1.nexabloom.top` `3×`, `AnimePahe invalid JSON` `5×`. | Passive watch; confirm `AnimePahe` post-cookie sync. |
| **C-38** (benign) | Low | `kodi.log`: `2` `GetDirectory` cancellations (`12:03:24` `plugin.video.kanso/`, `13:25:48` `plugin.video.kanso/tv_shows`), each ~`0.5s` after `route` returned `ok=true items=11` (fast back-navigation/cancelled UI fetch). | No code defect indicated. |

### `kodi.log` Clean Signals (`v1.4.5.piers.1` + `v2.1.6`)
- **`0` Kanso Python tracebacks** (the 1 `Traceback` in `kodi.log` line 2745 belongs to `plugin.video.youtube`), **`0` `BrokenPipeError`**, **`0` `Invalid setting`**, **`0` `MemoryWatermarkGuard` fires**, **`0` `nekotube.cc`**, **`0` `premature_eof`**, **`0` `CPythonInvoker` warnings**.
- **`6/6` (100%) `Zero-Wait` hits** (`25` hits in `kodi.old.log` post-cursor); `5/5` scrapes returned cached sources (`avg_elapsed_ms=29,066 ms`).
- **Gatecrasher live checks:** `/api/v1/domains/test` succeeded `200 OK (h2)` for `nyaa.si` (`2×`) and `wcostream.tv` (`1×`).
- **Non-Kanso noise in `kodi.log`:** `54` `plugin.video.umbrella` Trakt 404s, `133` `Passing None where a string is expected`, `11` `JSONRPC: Empty batch call`, `4` `OutputPicture - timeout`, `9` `/fake/path/to/force/refresh/on/home` scans, `1` `plugin.video.youtube` traceback.
- **Minor upstream warnings:** `4×` `embed.wcostream.com` `HTTP 503` (`WatchNixtoons2: empty player page`), `1×` `mal` episode update retry queued.

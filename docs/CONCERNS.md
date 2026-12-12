# Kanso-Project Production Concerns & Telemetry Ledger (`docs/CONCERNS.md`)

Tracks production log audits from the ONN 4K Pro (`10.13.0.16`, Kodi 22) once `plugin.video.kanso` v1.0.0+ is deployed via `https://kanso-project.github.io/`.

Source: strictly read-only HTTP GET `http://10.13.0.16:8081/tail?offset=<N>` via [`development.kanso/scripts/audit_onn_logs.py`](../scripts/audit_onn_logs.py).

## Review Cursor

| Field | Value |
|---|---|
| Log session started | 2026-12-11 01:31:32 (Kodi 22.0-RC2, Android ARM 32-bit) |
| **Last line reviewed** | **2026-12-11 21:32:02.856** (primary durable timestamp cursor) |
| **Next review offset** | n/a (this review used full `adb pull` of `kodi.log`, 12,191 lines / 1,694,798 B; use `--since "2026-12-11 21:32:02"`) |
| Add-on versions at last review | `plugin.video.kanso v1.3.0.piers.3` (SeaDex + TsukiHime active) + `plugin.autowidget.kanso v1.2.4.piers.1` (v1.3.0 not yet released) |

## Review History

| # | Reviewed | Log range | Scope & Result |
|---|---|---|---|
| 3 | 2026-12-06 15:36 | `12:44:17` to `15:35:51` (`228,506` → `317,270` B, 715 lines) | Active afternoon viewing (`Zero-Wait` 2/2 100%, `HiAnime` `kanso_megacloud`/megaplay extraction, `play_movie`). **`0` Kanso errors; `2` Kanso warnings** (`CPythonInvoker(78)` SWIG leak + 3.4s thread wait on `play_movie` exit; 1 transient `simkl` ep 1 update `False` → queued retry); `1` external CDN `C-14` (`peer(56)`). Surfaced concrete optimization targets (see Watch Items). |
| 2 | 2026-12-06 12:44 | `01:27:05` to `12:43:58` (`110,061` → `228,506` B, 945 lines) | Multi-episode overnight/morning playback & standby session. **`0` Kanso errors, `0` Kanso warnings, `0` canonical concerns (`C-06`–`C-38`).** `standby_throttle` (`standby_throttled` → `resumed`) worked cleanly; warm `root` route `1,906 ms` (`build_ms=68 ms`), cached `animes` `2,655–4,769 ms`. |
| 1 | 2026-12-06 01:13 | `01:05:26` to `01:13:31` (`0` → `110,061` B, 879 lines) | First live `Kanso` Piers baseline after auto-update to `plugin.video.kanso v1.0.0.piers.3` + `service.kanso.megacloud v1.1.0.piers.1`. **`0` Kanso errors, `0` canonical concerns (`C-06`/`C-11`/`C-14`/`C-34`–`C-38`), `0` SQLite errors, `0` orphaned settings.** Auto-changelog (`textviewer.xml`) and resolver failover (`anikoto` dead `fetch.nexabloom.top` → Premiumize MKV + Python chapters + AniSkip `101-191s` auto-skip) confirmed working. |
| 4 | 2026-12-11 21:40 | `01:31:32` to `21:32:02` (full session, 12,191 lines, via `adb pull`) | Re-review of a ~20h session under `plugin.video.kanso v1.3.0.piers.3`. **`0` Kanso `error` lines, `0` `plugin.autowidget.kanso`/`service.kanso`/`service.scraper.kanso` errors or warnings, `0` Python tracebacks from Kanso.** `~45` Kanso `warning` lines, all resolver/playback-failover related (see C-50..C-53). SeaDex/TsukiHime/Zero-Wait (`72` events) healthy. 11 `failover` metrics: 9 succeeded, 2 failed (`premature_eof`). New concerns C-50..C-58 logged below. All 11 Python tracebacks, 31 `Empty batch call`, 186 `Passing None` are third-party (see Non-Kanso table). |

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

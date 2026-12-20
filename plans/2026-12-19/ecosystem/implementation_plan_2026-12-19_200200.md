# MegaPlay Cache Isolation, AutoWidget Queue Stagger & Review #6 Concerns Plan

## Goal

Resolve the two highest-impact live Kodi 22 regressions identified in the `2026-12-19` read-only log audit (`kodi.old.log` + `kodi.log`) and record the audit cursor and telemetry in `development.kanso/docs/CONCERNS.md`:

1. **Eliminate cross-host MegaPlay negative-cache poisoning** in `plugin.video.kanso` and `service.scraper.kanso` (eliminates all `8` `Item 'plugin://plugin.video.kanso/play/61987/{2,5,6,7,8,9,10,11}' is not playable` errors and prevents `HiAnime` / `zokoanime.video` or `megaplay.buzz` failures from poisoning `megaplays.se` or each other).
2. **Prevent concurrent cold invoker contention on the same target plugin** in `plugin.autowidget.kanso` (tracking `plugin.video.kanso#2` / `C-58`, where concurrent widget/browse dequeues pushed `init_ms` from `1.2–3.8s` idle up to `48.7–55.1s` and coincided with `SIGSEGV` at `17:32:21`), while keeping `plugin.autowidget.kanso` 100% addon-agnostic (`C-27` compliant, zero `plugin.video.kanso` coupling).
3. **Record Review #6 (`2026-12-19`) in `development.kanso/docs/CONCERNS.md`** with cursor `2026-12-19 19:35:04.649`, new concern `C-60`, and updated `C-50`–`C-59` evidence using strictly `<device-ip>` placeholders.

---

## Root-Cause Summary

### 1. MegaPlay Cross-Host Cache Poisoning (`C-60`)
- Both `plugin.video.kanso/resources/lib/ui/megaplay_extractor.py` and `service.scraper.kanso/lib/kanso/modules/extractors.py` built the negative-cache key as `f"{mal_id}:{lang}"` without the URL hostname (`netloc`), persisting it for `1800s` (30 min) in `Window(10000)` property `kanso.megaplay.dead`.
- Verified live sequence in `kodi.log` (`17:35:36` → `17:59:56`):
  1. `Anikoto` succeeds on `megaplay.buzz/stream/mal/61987/9/dub`.
  2. Seconds later, `HiAnime` probes `zokoanime.video/stream/mal/61987/9/dub`, receives HTTP 200 with no player id, and writes `'61987:dub'` to `kanso.megaplay.dead` for 30 minutes.
  3. On Ep 10 pre-scrape (`17:51:27`, ~16 min later) and Ep 10 playback (`17:57:00`), `Anikoto` queries `megaplay.buzz` and `megaplays.se` — both compute `'61987:dub'` and immediately short-circuit with `0` HTTP calls, returning `0` sources (`is not playable`).
  4. Manual Rescrape clears `kanso.megaplay.dead`, `Anikoto` immediately succeeds on Ep 10 (`17:59:44`), and `HiAnime`'s `zokoanime.video` probe immediately re-poisons `'61987:dub'` for Ep 11 (`17:59:56`).
  5. On Ep 11 (`18:20`), a `No player id` response on `megaplay.buzz` also immediately poisoned `megaplays.se` before `Anikoto` could attempt fallback.

### 2. Concurrent Same-Plugin Worker Contention (`C-58` / `plugin.video.kanso#2`)
- In `plugin.autowidget.kanso/resources/lib/refresh.py`, devices with `>= 500 MB` free RAM spawn 2 worker threads (`worker_count = 2`).
- `_processQueue()` previously pulled FIFO from `OrderedSetQueue` without checking whether another worker was already running `Files.GetDirectory()` against the same `plugin://<addon_id>` target, and invoked consecutive items for the same add-on back-to-back.
- On 32-bit Android ARM with `reuselanguageinvoker=false` target plugins, two simultaneous cold CPython invocations compete heavily on CPU, Python import I/O, and SQLite locks (`init_ms` spiked to `48.7–55.1s` in `kodi.old.log` vs `1.2–3.8s` idle).

---

## Executed Design

### Component 1: Host-Scoped MegaPlay Negative Cache (`plugin.video.kanso` & `service.scraper.kanso`)
- Scoped `_series_cache_key(embed_url)` in `plugin.video.kanso/resources/lib/ui/megaplay_extractor.py` and `service.scraper.kanso/lib/kanso/modules/extractors.py` to `f"{host}:{mal_id}:{lang}"` using `urllib.parse.urlparse(raw).hostname` (lowercased, stripping optional leading `www.` and port; returning `None` for hostless URLs).
- Ignored legacy 2-part keys (`k.count(':') < 2`) inside `_load_dead_series()` so stale pre-upgrade entries in `Window(10000)` `kanso.megaplay.dead` never poison lookups.
- Added unit tests in `plugin.video.kanso/tests/unit/test_onn_perf_and_swig_fixes.py` and `service.scraper.kanso/tests/test_scraper_addon.py` proving cross-host isolation (`zokoanime.video` -> `megaplay.buzz`/`megaplays.se`, `megaplay.buzz` -> `megaplays.se`) and legacy key rejection.
- Recorded the `C-60` invariant in both repos' `AGENTS.md`.

### Component 2: Addon-Agnostic Per-Plugin-Host Serialization & Inter-Item Stagger (`plugin.autowidget.kanso`)
- Added pure helper `_path_plugin_host(path)` and `OrderedSetQueue.pop_first_matching(predicate)` in `plugin.autowidget.kanso/resources/lib/refresh.py` with zero `plugin.video.kanso` references (`C-27` compliant).
- Added atomic `_try_claim_next_item()` preserving strict lock order (`_queue_lock` -> `queue.mutex`), tracking `_in_flight_hosts` and `_host_last_done_mono` with a `1.5s` abort-safe inter-item cooldown (`_same_host_stagger_secs`) while keeping distinct plugins and non-plugin paths (`videodb://`, `special://`) running concurrently without head-of-line blocking.
- Added 5 unit tests in `plugin.autowidget.kanso/tests/test_autowidget.py` covering host extraction, queue skipping, concurrent cross-plugin parallelism + same-plugin serialization/stagger, exception lock release + clean abort, and non-plugin parallelism.
- Updated `plugin.autowidget.kanso/AGENTS.md`.

### Component 3: Log Review #6 in `development.kanso/docs/CONCERNS.md`
- Updated Review Cursor (`Log session started: 2026-12-19 17:34:15`, `Last line reviewed: 2026-12-19 19:35:04.649`), added Review #6 history row, logged new `C-60` and updated `C-50`–`C-59` telemetry using strictly `<device-ip>` placeholders.

---

## Verification Plan
- `plugin.video.kanso`: `python3 scripts/verify_all.py --fail-below 95 --workers 4`
- `service.scraper.kanso`: `ruff check ...` + `python3 -W default -m pytest tests -v`
- `plugin.autowidget.kanso`: `ruff check ...` + `python3 -W default -m pytest -W default -v tests/` + `C-27` zero-reference check
- `development.kanso`: `python3 -m pytest development.kanso/tests -v` + `check_doc_triggers.py` + `verify_kanso_ecosystem.py --checks-only` (including post-archive verification)

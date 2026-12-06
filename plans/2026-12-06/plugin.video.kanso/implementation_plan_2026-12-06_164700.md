# Universal Performance, Root-Cause Scraper Speedup & SWIG Cleanup Plan

## Goal Description

Improve playback exit hygiene, scraper speed, and menu startup latency across **all** `plugin.video.kanso` setups — debrid users (including fair-use capped services like Premiumize), embed-only/free users, low-RAM Android TV devices (`10.13.0.16`), and desktop/laptop Kodi installs — by fixing the actual root causes uncovered from live telemetry (`CONCERNS.md` Review `#3`) and deep source inspection:

1. **Eliminate `CPythonInvoker` 3.4s Exit Stall & 4-Object SWIG Leak (`#1`):** Clean up leaked module-level `control._init_addon`, signal/bound player skip worker threads on stop, and release SWIG proxies cleanly at the end of `WatchlistPlayer.keepAlive()`.
2. **Fix Root-Cause 16–31s Scraper Stalls Without Dropping Any Sources (`#2a` — Benefits ALL Users):**
   - **`HiAnime` (`23.3s` → `~5–6s`):** Stop eagerly querying `api.malsync.moe` (~15s timeout!) *before* searching `hianime.at`; use local `title` + `mappings.db` aliases first and only fall back to `malsync` (with `timeout=4.0`, 24h cache, and failure cooldown) if primary search returns 0 matches.
   - **`nekoBT` (`26.9s` → `~5s`):** Cache `(mal_id) -> media_id` for 24h, stop alias loop early on exact/high-confidence match (`score >= 140`), and tighten `timeout=6`.
   - **`AnimeTosho` (`31.2s` → `~6–8s`):** Pass explicit `timeout=8` to search requests instead of inheriting the 15s default (which doubled to 30s on direct → `translate.goog` fallback).
3. **Add Opt-In, Failback-Safe `Smart Scrape Tail Cap` Setting (`#2b` — Toggleable Under `Settings -> Scraping`, Default `OFF`):**
   - New boolean toggle **`general.smart_tail_cap`** (`default: false`) placed right next to `general.timeout` and `general.terminate.ontorrent` under **Settings → Scraping** so users have full control.
   - Even when toggled **ON**, it is **failback-aware**: if both debrid and embed providers are enabled (and `general.terminate.ontorrent` is off), it waits until **at least 1 cached torrent/cloud/local source AND at least 1 embed source** are ready before starting the short straggler tail (`5s` autoplay / `8s` source select) — guaranteeing Premiumize fair-use / debrid-failure embed fallbacks are never starved. For embed-only users, it waits for `>= 1` embed source before capping dead/slow embed stragglers.
4. **Add `MegaPlay` (`Anikoto`) Dead-ID Session Negative Cache (`#3`):** Negative-cache `(mal_id, lang)` on `megaplay.buzz/stream/mal/<id>/<ep>/<lang>` for 30 minutes when no `player_id` is found (cleared on `rescrape=True`), eliminating repeated wasted HTTP round-trips on Ep 2+.
5. **True Lazy Route-Module Loading Across `default.py`, `router.py`, & `Main.py` (`#4`):** Guard `Main.py`'s bottom 6 `routes/*` star-imports during lazy dispatch (preserving 100% compatibility for tests importing `Main` directly) so **every** route — `root`, `animes`, `tv_shows`, `watchlist`, Home widgets, `play`, `play_movie`, `tools`, `change_log` — imports only the single route module it needs.

---

## Why This Revised Plan Is Better for Everyone

| User Profile | Before | After (With `smart_tail_cap = OFF` Default) | After (With `smart_tail_cap = ON` Opt-In) |
| :--- | :--- | :--- | :--- |
| **Debrid + Embeds (e.g. Premiumize fair-use)** | `HiAnime` stalled 15s on `malsync` + `animetosho` 31s → 30s scrape | All torrents **and** embeds finish in ~6–8s with **zero** dropped sources | Same full failback guarantee (waits for `>=1` cached torrent **and** `>=1` embed) + caps any remaining straggler |
| **Embed-Only / No Debrid (Laptop / Free Setup)** | `HiAnime` stalled 15s on `malsync`; `Anikoto` retried dead IDs every ep | `HiAnime` drops from ~23s → ~5–6s; dead `MegaPlay` IDs skipped in `<1ms` | Caps slow/dead embed stragglers 5s after first working embed stream |
| **Low-RAM Android TV (`10.13.0.16`)** | 3.4s `CPythonInvoker` SWIG leak on `play_movie` exit; 5–16s cold `init_ms` | Zero SWIG leaks on exit; much lower `init_ms` & RAM on every menu/widget/play route | Same + faster interactive/autoplay scrapes |
| **Fast Desktop / Laptop** | Eagerly imported all 7 route modules on every click | Instant single-module route dispatch; zero wasted `malsync` timeouts | Optional extra speed if desired |

---

## Proposed Changes

### Component 1: `CPythonInvoker` Clean Exit & Zero SWIG Leak (`#1`)

#### [MODIFY] [`resources/lib/ui/control.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/control.py)
- Explicitly `del _init_addon` immediately after `_detected_id = _init_addon.getAddonInfo('id')` (line 86) so no stray module-level `xbmcaddon.Addon` SWIG handle persists across `cleanup()`.

#### [MODIFY] [`resources/lib/ui/player.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/player.py)
- Inside `_async_process_skip_times()`, check `self._playback_stopped or control.abort_requested()` between each provider step (`process_embed`, `process_aniskip`, `process_introdb`, `process_animeskip`, `_publish_scene_markers`) and exit immediately without touching `control.*` / `xbmc.*` proxies after stop.
- Wrap `WatchlistPlayer.keepAlive()`'s main playback loop in `try...finally:` so on normal exit, early stop (`play_movie` stopped after 15s), or abort:
  1. Sets `self._playback_stopped = True`
  2. Waits briefly for `_skip_done_event.wait(timeout=1.5)` so `_process` finishes before `CPythonInvoker` teardown
  3. Releases `self._monitor` and `self.vtag` (`None`) and runs `control.release_kodi_proxies()` to ensure zero lingering `Window`/`Addon`/`Settings` SWIG references.

---

### Component 2: Root-Cause Scraper Speedups (`#2a` — Zero Lost Sources)

#### [MODIFY] [`resources/lib/endpoints/malsync.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/endpoints/malsync.py)
- Add a tight `timeout=4.0` to `client.get(f'{baseUrl}/mal/anime/{mal_id}', timeout=4.0)`, in-memory 24h positive cache, and a 10-minute failure cooldown if `api.malsync.moe` fails/times out so a down `malsync` endpoint never stalls consecutive scrapes.

#### [MODIFY] [`resources/lib/pages/hianime.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/hianime.py)
- Remove eager `malsync.get_title(mal_id, site='Zoro')` from `_search_keywords()`.
- In `_resolve_anime_id()`, search using local `title` + `mappings.db` aliases first (instant local lookup). Only if primary search yields **0** candidates (and mirror responded cleanly) fall back to `malsync.get_title(mal_id, site='Zoro')` and try that keyword.

#### [MODIFY] [`resources/lib/pages/nekobt.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/nekobt.py)
- Add 24h in-memory `_MEDIA_ID_CACHE` keyed by `str(mal_id)`.
- In `_resolve_media_id()`, use `timeout=6` and return immediately once a verified title match scores `>= 140` instead of querying every remaining alias sequentially.

#### [MODIFY] [`resources/lib/pages/animetosho.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/animetosho.py)
- Pass explicit `timeout=8` in `_fetch_search_content()` (`client.get(url, params=params, timeout=8)`) so direct → `translate.goog` fallback caps at `16s` worst-case instead of `30s+`.

---

### Component 3: Opt-In, Failback-Safe `Smart Scrape Tail Cap` Toggle (`#2b`)

#### [MODIFY] [`resources/settings.xml`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml) & [`resources/language/resource.language.en_gb/strings.po`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/language/resource.language.en_gb/strings.po)
- Add under `<category id="Scraping">` → `<group id="1">` (right after `general.terminate.ontorrent`):
  ```xml
  <setting id="general.smart_tail_cap" type="boolean" label="30974" help="30975">
      <level>1</level>
      <default>false</default>
      <control type="toggle" />
  </setting>
  ```
- Add strings `#30974` (`"Smart Scrape Tail Cap (Fast Finish)"`) and `#30975` (`"Finish scraping 5-8s after fast providers return usable sources (waits for both a cached torrent and an embed fallback when both are enabled) instead of waiting the full timeout for slow stragglers."`) in `strings.po`.

#### [MODIFY] [`resources/lib/pages/__init__.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/__init__.py)
- In `Sources.getSources()`, evaluate `smart_tail_cap = control.getBool('general.smart_tail_cap', default=False)`.
- Only when `smart_tail_cap` is **`True`**:
  - Determine `embeds_enabled = any(control.getBool(f'provider.{pid}') for pid, *_ in _EMBED_MODULES)`.
  - Compute `failback_satisfied`:
    - If `debrid_on and embeds_enabled`: `(cached_yield > 0 and len(self.embedSources) > 0)` (or all embed workers have already finished).
    - If `debrid_on and not embeds_enabled`: `cached_yield > 0`.
    - If `not debrid_on` (embed-only setup): `len(self.embedSources) > 0`.
  - Record `tail_ready_at = runtime` the first time `failback_satisfied` becomes true, and cap `effective_deadline = min(effective_deadline, tail_ready_at + (8.0 if (rescrape or source_select) else 5.0))`.
- When `smart_tail_cap` is **`False` (default)**: existing full `general.timeout` + `LatencyGrace` behavior is 100% unchanged.

---

### Component 4: `MegaPlay` Dead-ID Session Negative Cache (`#3`)

#### [MODIFY] [`resources/lib/ui/megaplay_extractor.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/megaplay_extractor.py) & [`resources/lib/ui/domains.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/domains.py)
- Extract `(mal_id, lang)` from `https://megaplay.buzz/stream/mal/<mal_id>/<ep>/<lang>` URLs.
- Maintain a 30-minute (`1800s`) negative cache (`_DEAD_SERIES_CACHE` + `Window(10000)` `kanso.megaplay.dead` JSON property, capped well under 64 KB) when `extract_megaplay_sources` gets a valid HTTP response containing no `player_id`.
- Clear it inside `domains.clear_mirror_failures()` on `rescrape=True`.

---

### Component 5: True Lazy Route-Module Loading (`#4`)

#### [MODIFY] [`resources/lib/ui/router.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/router.py), [`resources/lib/Main.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py), & [`default.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/default.py)
- In `router.py`: add `set_lazy_dispatch(enabled)`, `is_lazy_dispatch()`, and `ensure_route_loaded(url)` mapping URL prefixes to their single owning module (`routes.playback`, `routes.tools`, `routes.search`, `routes.cloud`, `routes.history`, `routes.subtitles`, or `Main` for menus/browsers/watchlists/fallback).
- In `Main.py`: wrap the bottom 6 `from resources.lib.routes.* import *` statements inside `if not _router.is_lazy_dispatch():` and add a lightweight module-level `__getattr__(name)` fallback so:
  - Direct imports in tests (`from resources.lib import Main`) continue importing all 6 route modules eagerly — **zero** test breakage.
  - Runtime invocations from `default.py` load **only** the single route module needed (`play_movie` skips `Main`, `tools`, `search`, `cloud`, `subtitles`; `root`/`animes`/`watchlist`/widgets load `Main` without importing `playback`, `player`, `pyaes`, `tools` x4, `search`, `cloud`, `history`, `subtitles`).
- In `default.py`: call `router.set_lazy_dispatch(True)` and `router.ensure_route_loaded(plugin_url)` instead of unconditional `from resources.lib import Main` (resetting lazy mode in `finally:` for test hygiene).

---

## Verification Plan

### Automated Tests
1. **New & Updated Unit Tests:**
   - [`tests/unit/test_onn_perf_and_swig_fixes.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_onn_perf_and_swig_fixes.py):
     - `control._init_addon` is not retained at module level; `WatchlistPlayer.keepAlive()` sets `_playback_stopped=True`, joins skip thread cleanly, and leaves zero SWIG handles.
     - `hianime.py` resolves via local title/aliases **without** calling `malsync.get_title`, and falls back to `malsync` only when primary search yields 0 matches; `malsync.py` caches results and respects failure cooldown.
     - `nekobt.py` caches `media_id` and short-circuits on `score >= 140`; `animetosho.py` passes explicit `timeout=8`.
     - `general.smart_tail_cap=False` (default) waits full deadline; `general.smart_tail_cap=True` waits for **both** cached torrent + embed fallback when both are enabled, works for embed-only setups when debrid is off, and never truncates when 0 sources exist.
     - `megaplay_extractor` negative-caches `(mal_id, lang)` on missing `player_id` and clears on `domains.clear_mirror_failures()`.
     - `router.ensure_route_loaded()` imports only the target route module (verifying `play_movie` skips `Main`/`tools`/`search`, and `root` skips `routes.playback`/`routes.tools`).
   - Update [`tests/unit/test_all_settings_outcomes.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_all_settings_outcomes.py) & `tests/conftest.py` / `tests/kodi_profile.py` for the new `general.smart_tail_cap` setting so AST & behavioral outcome audits remain 100% green.
2. **Full Verification Gates:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso
   python3 scripts/verify_all.py --fail-below 95
   python3 scripts/e2e_v630_suite.py
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
   ```
3. **Dual-Channel Release (`v1.0.0.omega.4` & `v1.0.0.piers.4`):**
   - Sync `main` → `omega` and `piers` with matching `news.txt` / `changelog.txt` headers, watch GitHub Actions + `repository.kanso` + `kanso-project.github.io`, and archive plan + walkthrough in `development.kanso/plans/2026-12-06/plugin.video.kanso/` (per our new Kanso archival rule!).

### Manual Verification
- On `10.13.0.16` (or desktop/laptop Kodi), update to `plugin.video.kanso v1.0.0.piers.4` (or `.omega.4`):
  1. Confirm **Settings → Scraping** shows **Smart Scrape Tail Cap (Fast Finish)** defaulting to **OFF**, and toggles cleanly with full tooltip text.
  2. Confirm `HiAnime` / `nekoBT` / `AnimeTosho` complete significantly faster even with `Smart Scrape Tail Cap` **OFF** (and zero embed sources lost).
  3. Confirm zero `CPythonInvoker` SWIG leaks on quick `play_movie` exit and lower `init_ms` across `root`, `animes`, `play`, and widgets.

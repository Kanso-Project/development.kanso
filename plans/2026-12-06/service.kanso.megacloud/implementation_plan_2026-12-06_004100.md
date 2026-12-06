# Unified `service.kanso.megacloud` Split, Dual-Mode Architecture & Kodi 22 (Piers) Rewrite Plan

## Goal Description

Unify the two diverged MegaCloud/Rabbitstream decryption implementations currently split across [`service.kanso.megacloud`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud) and [`plugin.video.kanso/resources/lib/ui/megacloud_extractor.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/megacloud_extractor.py) into a single, hardened, dual-mode **`service.kanso.megacloud` (`v1.1.0`)** add-on that:

1. **Exports a clean, zero-dependency Python library (`kanso_megacloud`) via `xbmc.python.module`** so `plugin.video.kanso` (and any third-party Kodi add-on) can import and run decryption directly in-process with zero HTTP overhead and an injectable HTTP transport hook.
2. **Stays 100% backwards compatible as a standalone HTTP webservice** — both as a Kodi `xbmc.service` on port `4000` (for `Goldenfreddy0703/Otaku` and custom `ms_url` setups) **and** runnable standalone outside Kodi (`python3 -m kanso_megacloud`) on Linux/Docker/NAS without `xbmc` installed.
3. **Hardens the entire service for Kodi 22 (Piers) and Python 3.12–3.14** and promotes `service.kanso.megacloud` to dual **`omega/` + `piers/`** channels in `repository.kanso`, resolving every Kodi 22 settings schema, shutdown thread-hang, TLS, and cipher-parity defect found during this audit.

---

## Side-by-Side Audit: Current Implementations & Kodi 22 (Piers) Gaps

| Dimension | `service.kanso.megacloud` (Current `v1.0.0`) | `plugin.video.kanso/resources/lib/ui/megacloud_extractor.py` | Unified Rewrite Target (`kanso_megacloud` `v1.1.0`) |
| :--- | :--- | :--- | :--- |
| **Cipher `keygen2` V8/Node JS Parity** | **Bug:** Only uses exact Python int `hash_val % 0x7FFFFFFFFFFFFFFF` (breaks whenever JS `Number(BigInt)` IEEE 754 float64 precision diverges from 64-bit int). | **Correct:** Tries `use_float_hash=True` (`int(float(hash_val % 0x7FFFFFFFFFFFFFFF))`) first, then `use_float_hash=False` fallback. | Dual `use_float=(True, False)` in `kanso_megacloud.decryptor.MegacloudDecryptor`, keeping `tools/transform.py` regex markers intact. |
| **Key Caching & Rotation** | **Slow / fragile:** Fetches remote `keys.json` over HTTP on *every* encrypted request; no memory cache, no disk cache, no bundled fallback, no retry on decrypt failure. | **3-tier cache:** 12h memory cache → disk cache → bundled `keys.json` → remote mirror auto-refresh on decrypt failure. **Bug:** `KEY_URLS[0]` still points to stale `RPDevs-Builds/service.kanso.megacloud/master/keys/keys.json`! | Unified `KeyManager` in `kanso_megacloud.keys`: 12h memory cache → writable disk cache → bundled `service.kanso.megacloud/keys/keys.json` → remote mirrors (`Kanso-Project/service.kanso.megacloud/main/keys/keys.json` + optional user `keys_url`) with automatic retry-on-decrypt-failure. |
| **HTTP Transport, TLS & FlareSolverr** | Raw `urllib.request.urlopen()` (no `SSLContext(PROTOCOL_TLS_CLIENT)`, no `float(timeout)`, no defensive JSON parsing). Has `fetch_via_flaresolverr()` but no explicit `returnOnlyCookies: False`. | Uses `plugin.video.kanso`'s `client.get` (inherits `kanso_service` TLS, `ConnectivityGate`, `AdaptiveCircuitBreaker`, and FlareSolverr) + `control.loads_json`. | Pure stdlib hardened transport (`ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)`, `float(timeout)`, defensive JSON parsing, FlareSolverr `returnOnlyCookies: False`) **plus** injectable `http_get_fn` callback so `plugin.video.kanso` plugs in `client.get` directly while standalone/3rd-party callers work with zero external deps. |
| **HTTP Webservice Routes (`Otaku` Compat)** | Supports `GET /get?url=...` and `GET /<xrax>` (matches `Goldenfreddy0703/Otaku` & `mega-embed-2`). **Gaps:** Ignores optional `&referer=`, misses `/api/mega?url=...` documented in `README.md`, misses `/health`, and `ThreadedHTTPServer` lacks `daemon_threads = True`! | Calls `{ms_url}/get?url={quote(embed_url)}` when `ms_enable=true`. | Preserve `GET /get?url=...[&referer=...]`, `GET /<xrax>`, add `GET /api/mega?url=...` alias (matching `README.md`), and add `GET /health` JSON status endpoint. |
| **Namespace Isolation (`xbmc.python.module`)** | Exposes top-level `megacloud.py` and `httpserver.py` directly on `sys.path` (`library="resources/lib/"`) — high risk of `import httpserver` collisions with other Kodi add-ons. | ~354 lines duplicated inside `plugin.video.kanso/resources/lib/ui/megacloud_extractor.py` + duplicate `resources/data/keys.json`. | Namespaced package **`resources/lib/kanso_megacloud/`** (matching `service.kanso`'s `kanso_service/` pattern) + thin compatibility shims in `resources/lib/{megacloud,httpserver}.py` + thin ~80-line Kanso adapter in `plugin.video.kanso/resources/lib/ui/megacloud_extractor.py`. |
| **Kodi 22 (Piers) Settings XML** | **Invalid Kodi 22 XML:** Uses `<dependency setting="fs_enable" expression="true"/>` instead of `<dependency type="visible"><condition operator="is" setting="fs_enable">true</condition></dependency>`, omits `<popup>false</popup>` / `<heading>` / `help` tooltips; `strings.po` still attributes `Antigravity`. | Already Kodi 22 hardened via `service.kanso/resources/settings.xml`. | Rewrite `service.kanso.megacloud/resources/settings.xml` & `strings.po` to strict Kodi 21/22 `<settings version="1">` schema with full `help` tooltips and typed controls. |
| **Kodi 22 (Piers) Service Lifecycle & C++ Settings** | **Piers bugs:** Module-level `ADDON = xbmcaddon.Addon(...)` singleton can read stale values after `onSettingsChanged`; untyped `getSetting()` without C++ exception guards; `ThreadedHTTPServer` lacks `daemon_threads = True` & `block_on_close = False` (can hang Kodi 22 shutdown if a FlareSolverr request is in flight); `stop()`/`serve_forever()` startup race. | Already hardened (`control.py` typed fallbacks, `waitForAbort`, daemon cleanup). | Fresh `xbmcaddon.Addon('service.kanso.megacloud')` per read via defensive typed helpers (`getSettingInt`/`Bool`/`String` + `try/except`); `daemon_threads = True`, `block_on_close = False`, `threading.Event` startup barrier, bounded `join(timeout=3.0)`, `<reuselanguageinvoker>false</reuselanguageinvoker>`. |
| **CI, Auto-Sync & Channels** | `release.yml` hardcodes `channel: omega`; `auto-build.yml` targets non-existent `[self-hosted, linux64]` runner, `actions/*@v4/v5`, deprecated `::set-output`, and patches old `megacloud.py`; only 1 basic manifest test. | Dual `omega` + `piers` channels; 1,558 tests + AST leaf isolation gate. | Dual `omega` + `piers` branches (`v1.1.0.omega.1` & `v1.1.0.piers.1`), `channel: auto` in `release.yml`, `ubuntu-latest` in `auto-build.yml`, comprehensive hermetic test suite in `service.kanso.megacloud/tests/`, and `piers/service.kanso.megacloud` submodule in `repository.kanso`. |

---

## Target Dual-Mode Architecture

```mermaid
flowchart TD
    subgraph SVC["service.kanso.megacloud (v1.1.0 · Omega & Piers)"]
        PKG["resources/lib/kanso_megacloud/ (xbmc.python.module)<br/>├── decryptor.py  (MegacloudDecryptor: float+int keygen2)<br/>├── keys.py       (KeyManager: 12h mem + disk + bundled + mirror)<br/>├── transport.py  (TLS_CLIENT stdlib HTTP + FlareSolverr)<br/>├── extractor.py  (extract_megacloud_sources + injectable http_get_fn)<br/>├── httpserver.py (ThreadedHTTPServer: /get, /&lt;xrax&gt;, /api/mega, /health)<br/>└── __main__.py   (Standalone bare-Python CLI outside Kodi)"]
        SHIM["resources/lib/{megacloud,httpserver}.py<br/>(Backwards-compat re-exports)"]
        DAEMON["service.py (xbmc.service · Kodi 21/22 safe)<br/>MegacloudServiceMonitor + daemon HTTPServerRunner"]
        KEYS["keys/keys.json (Canonical bundled fallback)"]
        DAEMON --> PKG
        SHIM --> PKG
        PKG --> KEYS
    end

    KANSO["plugin.video.kanso<br/>ui/megacloud_extractor.py (thin adapter)"]
    OTAKU["Goldenfreddy0703/Otaku<br/>(or external ms_url / LAN client)"]
    THIRD["Other Kodi Add-ons<br/>(import kanso_megacloud)"]
    CLI["Standalone Server / Docker / NAS<br/>(python3 -m kanso_megacloud)"]

    KANSO -- "In-process Python import<br/>(+ injects client.get & dataPath)" --> PKG
    KANSO -. "Optional ms_enable=true<br/>HTTP override" .-> DAEMON
    OTAKU -- "HTTP GET :4000/get?url=...<br/>or GET :4000/&lt;xrax&gt;" --> DAEMON
    THIRD -- "In-process Python import" --> PKG
    CLI -- "Zero-xbmc CLI launch" --> PKG
```

---

## Finalized Design Decisions

All three architectural choices have been confirmed:
1. **HTTP Webservice Default (`autostart = false`):** In-process Python import only by default (zero open port and zero background HTTP server thread for Kanso users). `Goldenfreddy0703/Otaku` and LAN users toggle **Enable Local HTTP Webservice (`autostart`)** on in `service.kanso.megacloud` settings — `MegacloudServiceMonitor.onSettingsChanged()` hot-starts/stops the server immediately with zero Kodi restart required. `port` and `bind_host` (`127.0.0.1` Localhost / `0.0.0.0` LAN) appear conditionally under `autostart = true`.
2. **Required Dependency (`plugin.video.kanso/addon.xml`):** Declare `<import addon="service.kanso.megacloud" version="1.1.0"/>` (`.omega.1` / `.piers.1` on release branches) and eliminate duplicated crypto code from `plugin.video.kanso`. Release `service.kanso.megacloud` + `repository.kanso` **first** before releasing `plugin.video.kanso`.
3. **Upstream Auto-Sync (`auto-build.yml`):** Migrate from `[self-hosted, linux64]` to `ubuntu-latest`; auto-commit `keys/keys.json` refreshes directly to `main`, and open an automated Pull Request whenever `tools/transform.py` detects cipher constant changes.

---

## Proposed Changes

### Component 1: `service.kanso.megacloud` — Unified Dual-Mode Package & Kodi 22 (Piers) Hardening

#### [NEW] [`resources/lib/kanso_megacloud/`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/resources/lib/kanso_megacloud)
Create a zero-plugin, zero-3rd-party, pure-stdlib package (AST-enforced just like `kanso_service`):
- **`__init__.py`**: Public API exports (`__version__`, `MegacloudDecryptor`, `KeyManager`, `DEFAULT_KEYS`, `DEFAULT_KEY_URLS`, `get_decryption_keys`, `extract_megacloud_sources`, `fetch_via_flaresolverr`, `ThreadedHTTPServer`, `HTTPRequestHandler`, `create_server`).
- **`decryptor.py`**: Unified `MegacloudDecryptor` porting `plugin.video.kanso`'s dual `use_float=(True, False)` IEEE 754 float64 + integer `keygen2`, `columnar_cipher2`, `seed_shuffle2`, and 3-layer `decrypt` with strict validation and `tools/transform.py`-compatible named constants (`keygen_hash_mult_val = 31`, `keygen_xor_val = 247`, `keygen_shift_val = 5`, LCG `1103515245` / `12345`).
- **`keys.py`**: Thread-safe 3-tier `KeyManager`:
  1. In-memory cache (`12h` TTL, guarded by `threading.Lock`)
  2. Writable disk cache (`megacloud_keys.json` in caller-supplied `cache_dir` or Kodi `xbmcvfs.translatePath(addon.getAddonInfo('profile'))` when running in Kodi, written atomically via temp-file + `os.replace`)
  3. Bundled read-only fallback (`<addon_root>/keys/keys.json`, resolved relative to `__file__` so it works identically in Kodi AND bare Python)
  4. Remote mirror refresh (`[custom keys_url, "https://raw.githubusercontent.com/Kanso-Project/service.kanso.megacloud/main/keys/keys.json"]`) triggered on `force_refresh=True` or decryption failure, falling back to `DEFAULT_KEYS`.
- **`transport.py`**: Hardened stdlib HTTP & FlareSolverr client:
  - Uses `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` (Python 3.12–3.14 clean, zero deprecated `PROTOCOL_TLS*`).
  - Casts all timeouts via `float(timeout)`.
  - Defensive `safe_json_loads()` helper (gracefully handles HTML challenge bodies).
  - `fetch_via_flaresolverr(url, referer, fs_url, fs_timeout)` passing `"returnOnlyCookies": False` (JA3/JA4 compliant) with `float(timeout)` and `<pre>`/`<body>` JSON unwrapping.
- **`extractor.py`**: Unified `extract_megacloud_sources(...)`:
  ```python
  def extract_megacloud_sources(
      embed_url: str,
      referer: str = "https://hianime.to/",
      *,
      keys_url: str | None = None,
      fs_enable: bool = False,
      fs_url: str = "http://localhost:8191/v1",
      fs_timeout: float = 30.0,
      timeout: float = 10.0,
      cache_dir: str | None = None,
      http_get_fn=None,
      log_fn=None,
      raise_on_error: bool = False,
  ) -> dict | None:
  ```
  - Supports bare `xrax` IDs and full URLs (domain-agnostic `f"{scheme}://{netloc}{path}/getSources?id={xrax}&_k={nonce}"`).
  - Extracts 48-char or 3×16-char nonce from embed HTML.
  - When `http_get_fn` is provided (e.g. from `plugin.video.kanso`'s `client.get`), routes embed, `getSources`, and key-refresh GETs through it; otherwise uses `transport.py` (+ FlareSolverr fallback when `fs_enable=True`).
  - Automatically retries decryption with `force_refresh=True` key fetch if the cached key fails to produce valid JSON.
  - Supports `raise_on_error=True` for the HTTP server (returns structured 500 JSON error) and `raise_on_error=False` (default, returns `None`) for direct Python callers.
- **`httpserver.py`**: Backwards-compatible HTTP server (`ThreadedHTTPServer` with `allow_reuse_address = True`, `daemon_threads = True`, `block_on_close = False`) implementing:
  - `GET /get?url=<embedUrl>[&referer=<referer>]` — **`Goldenfreddy0703/Otaku` & `mega-embed-2` primary contract**
  - `GET /api/mega?url=<embedUrl>[&referer=<referer>]` — alias matching existing `README.md`
  - `GET /<xrax>` — **`Goldenfreddy0703/Otaku` & `mega-embed-2` shorthand contract** (`https://megacloud.blog/embed-2/v3/e-1/<xrax>?k=1`)
  - `GET /health` — JSON health check (`{"status": "ok", "addon_id": "service.kanso.megacloud", "version": ..., "keys_loaded": true}`)
  - `GET /favicon.ico` — `404`
- **`__main__.py`**: Standalone bare-Python CLI runner (`python3 -m kanso_megacloud --host 127.0.0.1 --port 4000 [--fs-enable --fs-url ...] [--keys-url ...] [--cache-dir ...]`) with clean `SIGINT`/`SIGTERM` shutdown and zero `xbmc` imports.

#### [MODIFY] [`resources/lib/megacloud.py`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/resources/lib/megacloud.py) & [`resources/lib/httpserver.py`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/resources/lib/httpserver.py)
Convert both into thin backwards-compatibility re-export shims pointing to `kanso_megacloud` so any external script importing `megacloud` or `resources.lib.megacloud` continues to work identically.

#### [MODIFY] [`service.py`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/service.py)
Harden for Kodi 21 (Omega) & Kodi 22 (Piers):
- Remove module-level `ADDON = xbmcaddon.Addon(...)` singleton; instantiate fresh `xbmcaddon.Addon('service.kanso.megacloud')` in `get_settings()` using defensive typed getters (`getSettingInt`, `getSettingBool`, `getSettingString`) with `try/except (RuntimeError, TypeError, ValueError)` fallbacks.
- Pass `cache_dir = xbmcvfs.translatePath(addon.getAddonInfo('profile'))` (creating directory if absent) to the HTTP server so standalone mode benefits from disk key caching.
- Set `HTTPServerRunner.daemon = True`, guard `serve_forever()` startup with a `threading.Event` (`_ready`) to eliminate `stop()` races, catch port-bind `OSError` cleanly without crashing the monitor, and bound shutdown `join(timeout=3.0)`.
- Check `monitor.waitForAbort(2)` before starting and `while not monitor.waitForAbort(5):` (or `monitor.waitForAbort()`), calling `monitor.stop_server()` cleanly on exit.

#### [MODIFY] [`resources/settings.xml`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/resources/settings.xml) & [`strings.po`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/resources/language/resource.language.en_gb/strings.po)
- Fix invalid Kodi 22 `<dependency setting="fs_enable" expression="true"/>` syntax to strict `<dependency type="visible"><condition operator="is" setting="fs_enable">true</condition></dependency>`.
- Default `autostart` to `false` (in-process only by default; toggling `autostart` on in settings hot-starts the HTTP server immediately via `onSettingsChanged()`).
- Make `port` and new `bind_host` (`127.0.0.1` Localhost / `0.0.0.0` LAN) conditionally visible under `autostart = true`, add `<popup>false</popup>` on sliders, `<heading>` on string edits, and complete `help="..."` tooltip strings (`#30000`–`#30025`).
- Update `strings.po` header provider/translator from `Antigravity` to `Kanso Project`.

#### [MODIFY] [`addon.xml`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/addon.xml), [`README.md`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/README.md), [`AGENTS.md`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/AGENTS.md), [`tools/`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/tools), & [`.github/workflows/`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/.github/workflows)
- `addon.xml`: Bump `main` version to `1.1.0`, add `<reuselanguageinvoker>false</reuselanguageinvoker>`, align license to `GPL-3.0-or-later`, update summary/description to document dual Python-module + HTTP webservice capability.
- `.github/workflows/release.yml`: Change `channel: omega` → omit (uses `channel: auto` so `v1.1.0.omega.1` dispatches to `omega` and `v1.1.0.piers.1` dispatches to `piers`).
- `.github/workflows/ci.yml`: Trigger on `main`, `omega`, `piers` pushes and PRs.
- `.github/workflows/auto-build.yml` + `tools/transform.py` + `tools/fetch_keys.py`: Migrate to `ubuntu-latest`, Python `3.12`, `actions/*@v6`; update `transform.py` to target `resources/lib/kanso_megacloud/decryptor.py`; clean `Kanso Project-Builds` typo in `fetch_keys.py`; remove broken `::set-output` / legacy `build_addon.py` release collision.
- `README.md` & `AGENTS.md`: Document all 3 usage modes (in-process `import kanso_megacloud`, Kodi HTTP service for `Goldenfreddy0703/Otaku`, standalone CLI `python3 -m kanso_megacloud`) and fix `../development.kanso/AGENTS.md` pointer.

#### [NEW] [`tests/test_megacloud_service.py`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/tests/test_megacloud_service.py) & [MODIFY] [`tests/test_addon_integrity.py`](file:///mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud/tests/test_addon_integrity.py)
Comprehensive hermetic test suite inside `service.kanso.megacloud`:
- `MegacloudDecryptor` round-trip encryption/decryption (both `use_float_hash=True` and `False`), `keygen2`, `columnar_cipher2`, `seed_shuffle2`.
- `KeyManager` 3-tier resolution (memory cache hit, disk cache read/write, bundled `keys/keys.json` fallback, remote `force_refresh`, auto-refresh on decrypt failure).
- `extract_megacloud_sources` with injectable `http_get_fn`, bare `xrax` vs full URL, 48-char and 3×16-char nonces, FlareSolverr `<pre>`/`<body>` HTML unwrapping, and error modes (`raise_on_error=True` vs `False`).
- Live loopback `ThreadedHTTPServer` tests on ephemeral port (`port=0`) verifying `GET /health`, `GET /get?url=...`, `GET /api/mega?url=...`, `GET /<xrax>`, `GET /favicon.ico`, invalid URL `404`, and instant clean `shutdown()` without hanging.
- `service.py` Kodi 21/22 mocked `MegacloudServiceMonitor` tests (`get_settings` typed getters + C++ exception fallbacks, `onSettingsChanged` restart, `waitForAbort` clean stop).
- `addon.xml` + `resources/settings.xml` Kodi 22 strict schema test (asserts zero legacy `expression=` attributes and all label/help IDs exist in `strings.po`) + `tools/transform.py` patch test.

---

### Component 2: `plugin.video.kanso` — Thin Adapter Delegation & CI/Harness Wiring

#### [MODIFY] [`addon.xml`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/addon.xml)
Add `<import addon="service.kanso.megacloud" version="1.1.0"/>` (and `.omega.1` / `.piers.1` on the respective release branches) inside `<requires>`.

#### [MODIFY] [`resources/lib/ui/megacloud_extractor.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/megacloud_extractor.py)
Refactor from 354 lines of duplicated decryption code into a clean ~85-line Kanso plugin adapter (identical pattern to [`ui/client.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/client.py) delegating to `kanso_service.http_client`):
- Re-exports `MegacloudDecryptor`, `DEFAULT_KEYS`, and `KEY_URLS` (now pointing to `Kanso-Project/service.kanso.megacloud/main/keys/keys.json`!) from `kanso_megacloud`.
- Wraps `_get_decryption_keys(force_refresh=False)` using `kanso_megacloud.get_decryption_keys(...)` with `cache_dir=control.dataPath`, `http_get_fn=_kanso_http_get`, and `log_fn=control.log`.
- Wraps `extract_megacloud_sources(embed_url, referer="https://hianime.to/")`:
  1. Preserves external solver override (`control.getBool('ms_enable')` + `ms_url` → `client.get("{ms_url}/get?url=...")`), falling back to in-process `kanso_megacloud` if external HTTP fails.
  2. Delegates to `kanso_megacloud.extract_megacloud_sources(...)` with `http_get_fn=_kanso_http_get` (which calls `client.get` — keeping every existing `patch("resources.lib.ui.megacloud_extractor.client.get")` unit test 100% compatible!), `cache_dir=control.dataPath`, and `log_fn=control.log`.

#### [DELETE] [`resources/data/keys.json`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/data/keys.json)
Remove stale duplicate key file (which still referenced `RPDevs-Builds/service.kanso.megacloud`); `service.kanso.megacloud/keys/keys.json` becomes the single canonical bundled key file.

#### [MODIFY] [`Instructions.txt`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/Instructions.txt), [`tests/conftest.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/conftest.py), [`tests/lint/test_ast_integrity.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/lint/test_ast_integrity.py), & [`.github/workflows/{ci,release}.yml`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/.github/workflows)
- `tests/conftest.py`: Add `MEGACLOUD_LIB_ROOT = os.path.join(os.path.dirname(REPO_ROOT), 'service.kanso.megacloud', 'resources', 'lib')` to `sys.path` (matching `SERVICE_LIB_ROOT`).
- `tests/lint/test_ast_integrity.py`: Add `test_kanso_megacloud_leaf_modules_zero_plugin_imports` verifying every module in `service.kanso.megacloud/resources/lib/kanso_megacloud/` has **zero** imports from `plugin.video.kanso`/`resources.*` and **zero** 3rd-party `script.module.*` imports.
- `.github/workflows/ci.yml` & `release.yml`: Clone `Kanso-Project/service.kanso.megacloud` alongside `service.kanso`, `context.kanso`, and `service.subtitles.kanso` on the matching channel branch (`main`/`omega`/`piers`).
- `Instructions.txt` & `tests/unit/test_megacloud.py`: Update docs to reflect `service.kanso.megacloud` dual-mode architecture and verify bundled keys come from `service.kanso.megacloud/keys/keys.json`.

---

### Component 3: `repository.kanso`, `development.kanso` & `.github` — Dual Omega + Piers Promotion

#### [MODIFY] [`repository.kanso/.gitmodules`](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/.gitmodules), [`repository.kanso/tests/test_addon_integrity.py`](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/tests/test_addon_integrity.py), & [`repository.kanso/docs/README.md`](file:///mnt/sharedroot/projects/Kanso-Project/repository.kanso/docs/README.md)
- Update `omega/service.kanso.megacloud` branch from `main` → `omega`.
- Add `piers/service.kanso.megacloud` submodule tracking branch `piers`.
- Update `test_addon_integrity.py` expected `.gitmodules` set and `len(channels['piers'])` (`4` → `5`).

#### [MODIFY] [`development.kanso/`](file:///mnt/sharedroot/projects/Kanso-Project/development.kanso) & [`Kanso-Project/.github/profile/README.md`](file:///mnt/sharedroot/projects/Kanso-Project/.github/profile/README.md)
- Update the Omega/Piers compatibility matrix across `development.kanso/AGENTS.md`, `development.kanso/docs/`, and `.github/profile/README.md` showing `service.kanso.megacloud` in **both** `omega/` and `piers/`.
- Update GitHub Project #2 issue `development.kanso#1` noting `service.kanso.megacloud` is promoted to Kodi 22 (Piers).

---

## Phased Rollout Order (Zero Dependency Breakage)

1. **Phase 1 — Rewrite & Verify `service.kanso.megacloud` (`v1.1.0`):** Implement `kanso_megacloud/`, harden `service.py` & `settings.xml` for Kodi 22, pass all new hermetic tests + Ruff + `compileall`, push `main`, create `omega` (`v1.1.0.omega.1`) and `piers` (`v1.1.0.piers.1`) branches + tags, and watch GitHub Actions CI & Releases turn green.
2. **Phase 2 — Promote in `repository.kanso` & Publish Live Pages:** Wire `omega/service.kanso.megacloud` (`omega`) + `piers/service.kanso.megacloud` (`piers`), push `repository.kanso`, run `Update Modules & Publish Pages`, and verify `service.kanso.megacloud@1.1.0.omega.1` & `1.1.0.piers.1` are live on `https://kanso-project.github.io/`.
3. **Phase 3 — Switch `plugin.video.kanso` to Thin Adapter & Release (`v1.0.0.omega.3` / `v1.0.0.piers.3`):** Update `addon.xml`, `megacloud_extractor.py`, `conftest.py`, AST lint, and CI workflows; run full `verify_kanso_ecosystem.py` + `e2e_v630_suite.py`; push `main`, cut `v1.0.0.omega.3` & `v1.0.0.piers.3`, and verify live `addons.xml.gz` + `.sha256` on both channels.

---

## Verification Plan

### Automated Tests
1. **`service.kanso.megacloud` Standalone Suite & CLI Check:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/service.kanso.megacloud
   ruff check --select E9,F63,F7,F82,F811,F405,F541 .
   python3 -m compileall -q .
   python3 -W default -m pytest tests -v
   PYTHONPATH=resources/lib python3 -m kanso_megacloud --help
   ```
2. **`plugin.video.kanso` Full Verification & E2E Gate (including new AST leaf-isolation test):**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso
   python3 scripts/verify_all.py --fail-below 95
   python3 scripts/e2e_v630_suite.py
   ```
3. **Full Ecosystem Verification & Rebrand Audit:**
   ```bash
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_rebrand.py
   ```
4. **Live GitHub Actions & Multi-Channel Pages Check:**
   - Watch CI + Release workflows across `service.kanso.megacloud`, `repository.kanso`, `plugin.video.kanso`, and `kanso-project.github.io` complete with `success`.
   - Verify live `https://kanso-project.github.io/{omega,piers}/zips/addons.xml.gz` + `.sha256` serve `service.kanso.megacloud` (`1.1.0.omega.1` / `1.1.0.piers.1`) and `plugin.video.kanso` (`1.0.0.omega.3` / `1.0.0.piers.3`) with matching `<import addon="service.kanso.megacloud" .../>`.

### Manual Verification
- On your Kodi 22 (Piers) device (`10.13.0.16`), run **Check for updates** on **Kanso Project Repository** and confirm:
  1. Updating `plugin.video.kanso` automatically installs `service.kanso.megacloud` (`1.1.0.piers.1`).
  2. Opening `service.kanso.megacloud` Settings displays all fields/tooltips cleanly with working FlareSolverr toggle visibility and zero Kodi log warnings.
  3. Playing a MegaCloud/HiAnime stream resolves via in-process `kanso_megacloud` with zero listening port open.
  4. Toggling **Enable Local HTTP Webservice** on in `service.kanso.megacloud` settings immediately starts port `4000` (verified via `http://127.0.0.1:4000/health` and `/get?url=...` from `Goldenfreddy0703/Otaku` or `curl`), and exiting Kodi shuts down cleanly without delay.

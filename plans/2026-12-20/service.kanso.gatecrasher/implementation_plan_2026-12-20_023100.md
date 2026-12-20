# Implementation Plan: `service.kanso.gatecrasher` Complete Clean-Slate Rewrite (`v2.0.0`)

## Goal Description

Completely remove the legacy implementation in `service.kanso.gatecrasher` (`v1.0.0`) and rewrite the entire add-on from the ground up (`v2.0.0`) for **Kodi 21 (Omega) & Kodi 22 (Piers)** and standalone Python execution across **Android ARM (`armeabi-v7a`, `arm64-v8a`), Windows, Linux, and macOS**.

The existing repository wraps a legacy upstream proxy bundled with vendored `resources/lib/` dependencies (Selenium, Waitress, Bottle, Requests, Trio, and a compiled Linux `x86_64` `.so` binary) that cannot load under Android ARM's `noexec`/`dlopen` restrictions and introduces unnecessary complexity. This rewrite deletes 100% of that legacy implementation—preserving **only** the `service.kanso.gatecrasher` add-on identity, branding, `icon.png`, license, and standard Kanso CI/release workflows—and builds a **100% pure-Python** replacement package (`resources/lib/kanso_gatecrasher/`) from scratch that:
- Mirrors `service.kanso.megacloud`'s three-mode architecture: in-process Python library (`xbmc.python.module`), Kodi `xbmc.service` HTTP webservice (`autostart = true` on `127.0.0.1:8191` by default for out-of-the-box compatibility with existing callers; `0.0.0.0` LAN binding strictly opt-in with live hot-reload), and standalone CLI (`python3 -m kanso_gatecrasher`).
- Preserves wire compatibility with the existing `POST /v1` and `GET /health` JSON contract used by `plugin.video.kanso` and `service.kanso.megacloud` without reusing a single line of legacy implementation code.
- Implements a 4-tier HTTP transport & session pipeline: guarded `curl_cffi` primary transport → pure-Python `httpx`/`h2` fallback → zero-dependency stdlib `urllib`/`http.client` fallback, backed by a WAL-mode SQLite `SessionVault`, pure-Python desktop CDP browser helper (`cdp_browser.py`), hardened Web UI (`/ui`) with Bash/CMD cURL importer, companion MV3 browser extension push API, and 100% local pure-Python QR PNG generation.

---

## Clean-Slate Boundary & User Review Notes

> [!IMPORTANT]
> **Complete Removal of Legacy Implementation (Wave 1)**
> Before writing any new code, Wave 1 removes the entire legacy implementation inside `service.kanso.gatecrasher/`:
> - **Delete completely:** all contents of `resources/lib/` (legacy `gatecrasher/`, `selenium/`, `bottle*`, `waitress*`, `requests*`, `urllib3*`, `trio*`, `*.so`, `*.dist-info/`, etc.), legacy `service.py`, `resources/settings.xml`, `resources/language/`, `tools/sync_upstream.py`, `tools/build_addon.py`, `.github/workflows/auto-build.yml`, and any legacy tests or docs tied to the old stack.
> - **Preserve untouched:** `.git/`, `icon.png`, `LICENSE.txt`, standard Kanso `.github/workflows/ci.yml` and `.github/workflows/release.yml`, and the add-on identity (`id="service.kanso.gatecrasher"`, `name="Kanso Gatecrasher Service"`, `provider-name="Kanso Project"`).

> [!NOTE]
> **Major Version Bump (`2.0.0`) & Default Localhost Service (`autostart = true`)**
> Because this is a complete ground-up rewrite replacing the legacy stack, version bumps from `1.0.0` to `2.0.0` (matching top `changelog.txt` header). `autostart` defaults to `true` bound strictly to `127.0.0.1:8191` so existing HTTP callers work immediately, while LAN binding (`0.0.0.0`) remains strictly opt-in.

> [!NOTE]
> **Scope & Packaging Boundary**
> All edits stay strictly inside `service.kanso.gatecrasher/`. Standard `.github/workflows/ci.yml` and `release.yml` remain intact when retiring `auto-build.yml`, and the completion report will note if `Kanso-Project/.github`'s reusable release workflow needs `extras/*` added to its release ZIP exclusions.

---

## Wave 0 Audit Reference

### 1. Verified `curl_cffi` API, Profiles & Android Fallback
From read-only review of the local `curl_cffi` source tree:
- **Guarded Import & Android `dlopen`/`noexec` Behavior:**
  `curl_cffi/__init__.py` unconditionally loads `_cffi_backend` and `._wrapper` (`ffi`, `lib`). On Android ARM Kodi, writable add-on directories are mounted `noexec` and `dlopen()` of `.so` files outside the signed APK raises `ImportError`, `OSError`, or `RuntimeError`. `transports/curl_cffi_transport.py` loads `curl_cffi.requests` lazily inside `try: ... except (ImportError, OSError, RuntimeError):`, caching availability once per process and falling back cleanly to `httpx`/`h2` or stdlib `urllib`.
- **Session, Request & Response Contract:**
  `curl_cffi.requests.Session(headers=..., cookies=..., proxies=..., proxy=..., timeout=..., verify=..., allow_redirects=..., max_redirects=..., impersonate=..., default_headers=..., http_version=...)` and `s.request(...)`. `Response` exposes `.url`, `.content`, `.text`, `.status_code`, `.reason`, `.ok`, `.headers`, `.cookies`, `.http_version`, `.redirect_count`, `.redirect_url`. `Response.cookies` wraps a `http.cookiejar.CookieJar`; inspect `cookie.rest` keys **case-insensitively** for `HttpOnly`/`http_only` and `SameSite`/`samesite`.
- **Dynamic `impersonate` Target Resolution:**
  Inspect `BrowserType` dynamically at runtime so `select_impersonate_profile(user_agent, sec_ch_ua, browser_profile)` matches the closest versioned target supported by the installed `curl_cffi` build, catching `ImpersonateError` to fall back to the family alias (`"chrome"`, `"firefox"`, `"safari"`, `"edge"`). Pass `default_headers=False` when replaying captured browser headers from the vault and `default_headers=True` otherwise.
- **Exception Mapping:**
  Map `Timeout` (`ConnectTimeout`, `ReadTimeout`), `ProxyError`, `SSLError`/`CertificateVerifyError`, `DNSError`, `ConnectionError`, `TooManyRedirects`, `ImpersonateError`, `HTTPError`, and base `RequestsError`/`RequestException` to structured transport errors with zero secret leakage.

### 2. Existing Kanso `/v1` Wire Contract
`plugin.video.kanso` and `service.kanso.megacloud` invoke:
- `POST /v1` with `cmd` in `{"request.get", "request.post", "sessions.create", "sessions.list", "sessions.destroy"}`, supporting `url`, `postData` (sent with `Content-Type: application/x-www-form-urlencoded`), `returnOnlyCookies`, `maxTimeout` (milliseconds → clamped `float(seconds)`), `headers`, `cookies`, `session`, `session_ttl_minutes`, `proxy` (both `{"url", "username", "password"}` dict and string forms, with credentials redacted in logs), plus optional non-breaking `kansoMode`.
- Expect `{status: "ok"|"error", message: ..., solution: {url, status, headers, response, cookies: [{name, value, domain, path, expires, httpOnly, secure, sameSite}], userAgent}, startTimestamp, endTimestamp, version}`.
- `GET /health` on base URL returning HTTP 200 JSON with live runtime capabilities.

---

## Execution Waves

### Wave 1 — Clean-Slate Purge of Legacy Implementation
1. Remove the entire legacy implementation inside `service.kanso.gatecrasher/`:
   - Remove `resources/lib/` completely (legacy `gatecrasher/`, `selenium/`, `bottle*`, `waitress*`, `requests*`, `urllib3*`, `trio*`, compiled `.so` binaries, dist-info directories).
   - Remove legacy `service.py`, `resources/settings.xml`, `resources/language/`, `tools/sync_upstream.py`, `tools/build_addon.py`, `.github/workflows/auto-build.yml`, and any legacy tests referencing the removed stack.
2. Verify zero `.so`/`.pyd`/`.dll` binaries and zero legacy Selenium/Bottle/Waitress files remain before writing Wave 2.

---

### Wave 2 — Core Package, `/v1` JSON Protocol & Session Vault (`resources/lib/kanso_gatecrasher/`)

#### [NEW] `resources/lib/kanso_gatecrasher/__init__.py`
Public library surface: `fetch_request`, `Client`, `SessionVault`, `create_server`, `__version__ = "2.0.0"`. Zero imports from `plugin.video.kanso` (strict Tier-1 leaf add-on).

#### [NEW] `resources/lib/kanso_gatecrasher/models.py`
Dataclasses & helpers:
- `CookieItem`, `SessionBundle`, `GatecrasherRequest`, `GatecrasherResponse`, `TransportCapabilities`.
- `redact_secret()` (redacts `cf_clearance`, `Cookie:` headers, proxy credentials, PINs, and pairing tokens to length/prefix metadata).
- `validate_http_url()` (strictly allows only `http://` and `https://` with non-empty hostname; rejects `file://`, `ftp://`, `javascript:`, etc.).
- `normalize_domain()` (normalizes by host, stripping leading `www.`, paired with a small built-in multi-part TLD suffix list such as `.co.uk`, `.com.au`, `.com.ro` for parent-domain cookie matching—never naive `parts[-2:]`).
- `normalize_proxy()` (accepts dict or string proxy values and produces both request config and redacted log display).

#### [NEW] `resources/lib/kanso_gatecrasher/interstitial.py`
Response-based expiration & interstitial detection:
- Checks HTTP `403`, `503`, `429` combined with `cf-mitigated` header or standard verification interstitial HTML markers.
- Classifies `INTERSTITIAL_VERIFICATION`, `HARD_BLOCK`, `RATE_LIMITED`, or `OK`.

#### [NEW] `resources/lib/kanso_gatecrasher/vault.py`
Thread-safe (`threading.RLock()`) WAL-mode SQLite `SessionVault` (`session_vault.db` in Kodi `addon_data/service.kanso.gatecrasher/` or `--data-dir`, permissions `0600` on POSIX), initialized with `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000; PRAGMA synchronous=NORMAL;` and deterministic `close()` on shutdown:
```sql
CREATE TABLE IF NOT EXISTS domain_sessions (
    domain TEXT PRIMARY KEY,
    cf_clearance TEXT NOT NULL DEFAULT '',
    cookies_json TEXT NOT NULL DEFAULT '[]',
    user_agent TEXT NOT NULL DEFAULT '',
    sec_ch_ua TEXT NOT NULL DEFAULT '',
    accept_language TEXT NOT NULL DEFAULT '',
    browser_profile TEXT NOT NULL DEFAULT 'chrome',
    source TEXT NOT NULL DEFAULT 'curl_cffi',
    egress_ip TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    last_verified_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    last_status INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS named_sessions (
    session_id TEXT PRIMARY KEY,
    cookies_json TEXT NOT NULL DEFAULT '[]',
    created_at INTEGER NOT NULL,
    last_used_at INTEGER NOT NULL,
    ttl_seconds INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pending_tickets (
    ticket_id TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    target_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
```
Includes `get_domain_session()`, `upsert_domain_session()`, `invalidate_domain_session()`, `list_domain_sessions()` (redacted for UI/logs), `clear_all()` (SQL `DELETE` across tables—never unlinking an open WAL file), `prune_expired()`, `create_ticket()`/`resolve_ticket()`, and `runtime_state.json` atomic `0600` persistence helpers (`write_runtime_state()`, `read_runtime_state()`, `clear_runtime_state()`).

#### [NEW] `resources/lib/kanso_gatecrasher/sessions.py`
In-memory + SQLite-backed named `sessions.create`, `sessions.list`, `sessions.destroy` manager with TTL eviction, cookie load/save helpers for `router.py`, and C-37 concurrency/session caps.

#### [NEW] `resources/lib/kanso_gatecrasher/curl_parser.py`
Pure-Python Bash & Windows CMD "Copy as cURL" parser:
- Handles POSIX shell quoting (`'...'`, `"..."`, `$'...'`, `\n` continuations) and Windows CMD (`^` line continuations & `^"` / `""` escapes).
- Extracts target URL, method, merges both `-b`/`--cookie` and case-insensitive `-H 'cookie: ...'` (splitting `name=value` on the first `=` only via `split("=", 1)`), `User-Agent`, `Sec-CH-UA*`, `Accept-Language`, and maps `User-Agent` to `browser_profile`.

#### [NEW] `resources/lib/kanso_gatecrasher/protocol.py`
Strict `/v1` JSON command dispatcher (`request.get`, `request.post`, `sessions.create`, `sessions.list`, `sessions.destroy`) and `/health` capability builder enforcing:
- Strict `http://`/`https://` URL scheme validation via `validate_http_url()`.
- `maxTimeout` normalization (ms → clamped `float(seconds)`).
- Dict and string `proxy` support with redacted logging.
- `Content-Type: application/x-www-form-urlencoded` for `request.post`.
- Bounded response body sizes (C-37) and `returnOnlyCookies` behavior.

---

### Wave 3 — Pluggable Transports & 4-Tier Router

#### [NEW] `resources/lib/kanso_gatecrasher/transports/base.py`
`BaseTransport` interface, `TransportResult`, `TransportError` hierarchy.

#### [NEW] `resources/lib/kanso_gatecrasher/transports/curl_cffi_transport.py`
- Guarded dynamic import of `curl_cffi.requests` catching `(ImportError, OSError, RuntimeError)`.
- Dynamically inspects `BrowserType` at runtime in `select_impersonate_profile()`, catching `ImpersonateError` to fall back to the family alias (`"chrome"`, `"firefox"`, `"safari"`, `"edge"`).
- Uses streaming chunk reads capped at the C-37 max body limit and deterministic `with Session(...) as s:` / `Session.close()` cleanup.
- Converts `CookieItem` dicts to/from `curl_cffi.requests.Cookies` (`CookieJar`), checking `cookie.rest` keys case-insensitively for `HttpOnly`/`http_only` and `SameSite`/`samesite`.

#### [NEW] `resources/lib/kanso_gatecrasher/transports/httpx_transport.py`
Guarded dynamic import of `httpx` (`http2=True` when `h2` is available) over Python's `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)`, enforcing streaming chunk reads capped at the C-37 max body limit and deterministic `with httpx.Client(...) as client:` cleanup.

#### [NEW] `resources/lib/kanso_gatecrasher/transports/stdlib_transport.py`
Zero-dependency `urllib.request` / `http.client` transport with `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)`, ordered browser headers, gzip/deflate decoding, `http.cookiejar.CookieJar`, and bounded response body reads.

#### [NEW] `resources/lib/kanso_gatecrasher/transports/upstream_transport.py`
Forwards `/v1` requests to an optional external upstream `/v1` endpoint (e.g., LAN `service.kanso.gatecrasher` CLI host) and caches returned `cf_clearance`, sibling cookies, and `userAgent` into `SessionVault`. Guards against self-relay loops via loopback + same-port detection and `X-Gatecrasher-Hop: 1` header check.

#### [NEW] `resources/lib/kanso_gatecrasher/router.py`
4-tier request resolution pipeline (`RequestRouter` + `Client` + `fetch_request()`), loading and saving cookies to/from `named_sessions` across sequential `session` requests in addition to `domain_sessions`:
1. **Tier 0 (Vault Replay):** Look up `SessionVault` for target domain; merge named-session & explicit request cookies; replay via best available transport (`curl_cffi` → `httpx` → `stdlib`). On interstitial/expiration detection, immediately evict vault entry (bounded retry limit = 1) and proceed.
2. **Tier 1 (Direct HTTP Fetch):** Execute direct fetch via best available transport; persist obtained `cf_clearance`/session cookies to `domain_sessions` and `named_sessions` on `< 400` non-interstitial responses.
3. **Tier 2 (Local Desktop Browser CDP or Upstream Relay):** If local desktop browser is detected & enabled, invoke `cdp_browser.py`; else if upstream `/v1` is configured, invoke `upstream_transport.py` and cache result.
4. **Tier 3 (User-Assisted Browser Session Sync):** Create short-lived `pending_ticket` in `SessionVault`, optionally trigger Kodi local QR prompt if enabled, and return structured `verification_required` error with Web UI ticket URL.

---

### Wave 4 — Desktop CDP Helper, Local PNG QR, Hardened Web UI & HTTP Server

#### [NEW] `resources/lib/kanso_gatecrasher/cdp_browser.py`
100% pure-Python Chrome DevTools Protocol helper (zero Selenium/WebDriver):
- OS-specific Chromium browser discovery (Windows Registry/Program Files, macOS `/Applications/*.app`, Linux `PATH`/Flatpak, plus optional custom binary path; returns `None` on Android ARM).
- Strictly validates `http://`/`https://` target URLs. Launches with clean non-automation flags and isolated `tempfile.TemporaryDirectory` user-data-dir (`CREATE_NO_WINDOW` on Windows background launches), discovering the `--remote-debugging-port=0` port from `<user-data-dir>/DevToolsActivePort` (polling with abort checks rather than blocking on `stderr`).
- Resolves a **page-level** CDP WebSocket target via `http://127.0.0.1:<port>/json/list` (or `Target.createTarget`) rather than sending `Page.navigate` to the browser-level WS from `DevToolsActivePort`.
- Pure-Python RFC 6455 WebSocket client (`socket`, `hashlib`, `base64`, `struct`) omitting the `Origin` header in the handshake (avoiding `--remote-allow-origins=*`), handling 16-bit (`126`) and 64-bit (`127`) payload lengths, fragmented continuation frames (`FIN=0`), client masking, server `PING`→`PONG`, and a bounded response cap (4–8 MB for C-37 safety).
- Background Load mode & Interactive ("Open in Browser") mode (detecting missing `DISPLAY`/`WAYLAND_DISPLAY` on Linux before headed Interactive launch and falling back cleanly to background/Tier 3) capturing `Network.getAllCookies` (filtered to the target host/parent domain), `Runtime.evaluate("document.documentElement.outerHTML")`, `navigator.userAgent`, and `Sec-CH-UA`, with guaranteed `terminate()`→wait→`kill()` in `finally` and `shutil.rmtree(..., ignore_errors=True)`.

#### [NEW] `resources/lib/kanso_gatecrasher/qr_local.py`
100% pure-Python QR code generator (Version 1–10 Byte-mode QR encoder + PNG writer via stdlib `zlib` + `struct`, 4-module quiet zone, 8–10 px/module) writing to hashed filenames (`gatecrasher_qr_<hash8>.png` in `special://temp/` or `--data-dir`, pruning stale files so Kodi's texture cache never serves a stale QR code) with zero external network calls. Includes non-transmitting UDP socket probe (`connect(("192.0.2.1", 80))` → `getsockname()[0]`, falling back to `127.0.0.1`) to resolve LAN IP when `bind_host == "0.0.0.0"`.

#### [NEW] `resources/lib/kanso_gatecrasher/webui.py`
Lightweight management panel at `GET /ui` serving JS/CSS from separate same-origin routes (`GET /ui/app.js`, `GET /ui/style.css`) so `Content-Security-Policy: default-src 'self'` stays strict with zero inline scripts/styles, plus JSON APIs:
- `GET /ui`, `GET /ui/app.js`, `GET /ui/style.css`, `GET /api/v1/status`, `GET /api/v1/domains`, `GET /api/v1/pair` (status-only; never exposes or mints active PINs/tokens)
- `POST /api/v1/tokens/import-curl` (Bash/CMD cURL paste)
- `POST /api/v1/tokens/import` (manual form & MV3 browser extension push)
- `POST /api/v1/domains/test` (strictly validates `http://`/`https://` URLs; live connection check returning `200 OK`, `403 — Network/IP Mismatch`, `403 — TLS Profile Mismatch`, or `Verification Required`)
- `DELETE /api/v1/domains/<domain>`
- Security:
  - `127.0.0.1` default bind; validates `Host` and rejects unexpected cross-origin `Origin` headers on mutating `/api/v1/*` routes and `POST /v1` even on `127.0.0.1` (non-browser callers omit `Origin`).
  - Allows `chrome-extension://` and `moz-extension://` `Origin` headers (with `OPTIONS` CORS preflight) on authenticated `/api/v1/*` routes so the companion MV3 extension works seamlessly.
  - When `bind_host == "0.0.0.0"` and `lan_pin` is blank, enforces an auto-generated per-session pairing token (embedded in the QR URL) on all mutating `/api/v1/*` endpoints.
  - Uses `hmac.compare_digest()` for PIN/token checks with a lightweight per-IP failure rate limit (10/min).
  - Strips `?token=` from the URL bar via `history.replaceState` after storing in `sessionStorage` (or exchanging for an `HttpOnly; SameSite=Strict` cookie), and emits `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Content-Security-Policy: default-src 'self'`.
  - Zero raw cookie exposure on unauthenticated endpoints.

#### [NEW] `resources/lib/kanso_gatecrasher/server.py` & `resources/lib/kanso_gatecrasher/__main__.py`
- `ThreadingHTTPServer` (`allow_reuse_address = True`, `daemon_threads = True`) with bounded concurrency (`threading.BoundedSemaphore`), `<= 1 MB` inbound request body cap (`400`/`413`), per-request socket timeouts so `server.shutdown()` never stalls Kodi exit, `Host` + browser `Origin` CSRF checks on `POST /v1` and mutating `/api/v1/*`, `OPTIONS` CORS preflight for `chrome-extension://`/`moz-extension://` on `/api/v1/*`, graceful `shutdown()` + `server_close()`, and `X-Gatecrasher-Hop: 1` loop detection.
- Standalone CLI (`PYTHONPATH=resources/lib python3 -m kanso_gatecrasher --host 0.0.0.0 --port 8191 --data-dir ./data [--pin ...]`) persisting `runtime_state.json` (`0600`, cleared on shutdown).

#### [NEW] `extras/browser-extension/`
Reference Manifest V3 browser extension (`manifest.json`, `popup.html`, `popup.js`) with `browser_specific_settings.gecko`, minimal permissions (`activeTab`, `cookies`, `storage`), and a `browser || chrome` shim (supporting Firefox for Android as well as desktop Chrome/Edge/Firefox) to push `HttpOnly` `cf_clearance` + sibling cookies + `userAgent` to `POST /api/v1/tokens/import` (excluded from Kodi release ZIPs).

---

### Wave 5 — Kodi Service, Program/QR UI, Manifest & Settings

#### [MODIFY] `addon.xml`
Preserve `id="service.kanso.gatecrasher"`, `name="Kanso Gatecrasher Service"`, `provider-name="Kanso Project"`, `<requires>` (`xbmc.python` version), `license="MIT"`, `<source>`, `<website>`, `<assets>` (`icon.png`), `<news>`, and existing branding; bump version to `2.0.0`; declare extensions in order:
1. `<extension point="xbmc.service" library="service.py"/>`
2. `<extension point="xbmc.python.script" library="default.py"><provides>executable</provides></extension>`
3. `<extension point="xbmc.python.module" library="resources/lib/"/>`

#### [NEW] `service.py` & `default.py`
- `service.py`: Clean-slate Kodi background daemon — `xbmc.Monitor` subclass that diffs `(autostart, bind_host, port, lan_pin, max_concurrent)` on `onSettingsChanged()` before restarting the server AND updates live `RequestRouter` config in-place (`prefer_curl_cffi`, `enable_cdp_browser`, `browser_path`, `upstream_*`, `default_ttl_hours`, `interactive_qr_prompt`, `egress_ip_check`) without restarting Kodi. Catches `OSError` (`EADDRINUSE`) gracefully without crashing the monitor thread; persists active runtime state (`bind_host`, `port`, `pairing_token`, `pid`) strictly to a `0600` `runtime_state.json` in `addon_data/service.kanso.gatecrasher/` (cleared on shutdown) while mirroring only non-secret `bind_host`/`port`/`running` into `xbmcgui.Window(10000)`; runs `waitForAbort()` loop and logs via `xbmc.log()` with secret redaction.
- `default.py`: Kodi Program menu (`xbmcgui.Dialog().select(...)`) reading live runtime state (`runtime_state.json` for `pairing_token`, `Window(10000)`/`runtime_state.json` for bind info) and querying `/health` for Service Status & Capabilities, Show Web UI QR Code (renders hashed PNG via `qr_local.py` inside a subclassed `xbmcgui.WindowDialog` with `ControlImage` + `ControlLabel`, `onAction()` handling Android TV Back/Escape/Select action IDs `{7, 9, 10, 92, 216}`, and `try ... finally: dlg.close(); del dlg` SWIG disposal), Test Domain Connection, and Clear Session Vault (via SQL `DELETE` in `SessionVault.clear_all()`—never unlinking the open WAL database file).

#### [NEW] `resources/settings.xml` & `resources/language/resource.language.en_gb/strings.po`
Strict `<settings version="1">` schema with localized `#30000`–`#30099` strings (`msgctxt "#30000"` PO format):
- General: `autostart` (boolean, default `true`), `bind_host` (`127.0.0.1` default / `0.0.0.0` opt-in), `port` (`8191`), `lan_pin` (string with `<option>hidden</option>`), `max_concurrent` (integer, default `3`).
- Transports & Upstream: `prefer_curl_cffi` (boolean, default `true`), `enable_cdp_browser` (boolean, default `true`), `browser_path` (file/string), `upstream_enable` (boolean), `upstream_url` (string), `upstream_timeout` (integer).
- Session Vault & UX: `default_ttl_hours` (integer), `interactive_qr_prompt` (boolean), `egress_ip_check` (boolean).

#### [MODIFY] `pyproject.toml`
Clean up legacy vendored `extend-exclude` entries since `resources/lib/` is now 100% pure Python owned by this repo.

---

### Wave 6 — Offline Test Suite, Docs & Ecosystem Verification

#### [NEW] `tests/`
Offline `pytest` suite (`conftest.py` with offline socket guard & Kodi 21/22 mocks) covering:
1. `test_protocol_v1.py`: `request.get`, `request.post`, `sessions.create`/`list`/`destroy`, `GET /health`, `returnOnlyCookies`, `maxTimeout` ms→s normalization, dict & string `proxy` redaction, URL scheme rejection, body size caps (`413`).
2. `test_transports.py`: `curl_cffi` mocked transport + dynamic `BrowserType` inspection + `ImpersonateError` fallback + case-insensitive `HttpOnly`/`SameSite` `cookie.rest` parsing + streaming body cap & deterministic `Session.close()` in both `curl_cffi` and `httpx` + simulated Android `ImportError`/`OSError` (`noexec`) fallback to `httpx`/`stdlib` + upstream self-relay loop guard (`X-Gatecrasher-Hop: 1`).
3. `test_vault_and_interstitial.py`: SQLite WAL persistence (`0600` on POSIX) + `busy_timeout`/`synchronous` PRAGMAs + SQL `DELETE` `clear_all()` + clean `close()`, `normalize_domain()` multi-part TLD handling (`.co.uk`, `.com.ro`), `cf_clearance` replay + `named_sessions` persistence across sequential requests, response-based invalidation on `403`/`cf-mitigated`, log secret redaction.
4. `test_curl_parser.py`: Bash & Windows CMD "Copy as cURL" edge cases (`split("=", 1)` cookies with `=`, merged `-b`/`--cookie` + case-insensitive `-H 'cookie: ...'`, `Sec-CH-UA`, escaped quotes, `^` continuations).
5. `test_cdp_browser.py`: `DevToolsActivePort` polling, page-level target resolution via `/json/list`, mocked RFC 6455 WebSocket handshake (no `Origin` header) + 16-bit/64-bit payload lengths + fragmented frames (`FIN=0`) + `PING`→`PONG` + bounded cap, Linux headless `DISPLAY`/`WAYLAND_DISPLAY` guard, host-filtered `Network.getAllCookies`, timeout/abort `terminate()`→`kill()` cleanup.
6. `test_webui_and_qr.py`: `/ui/app.js` & `/ui/style.css` strict `default-src 'self'` CSP, `GET /api/v1/pair` non-disclosure, `hmac.compare_digest()` PIN/pairing token auth + rate limiting, `Host`/`Origin` CSRF checks on `POST /v1` and `/api/v1/*`, `chrome-extension://`/`moz-extension://` CORS + `OPTIONS` preflight, `history.replaceState`, `/api/v1/tokens/import`, `/api/v1/domains/test`, pure-Python QR PNG generation & stale pruning, non-transmitting UDP probe.
7. `test_kodi_service.py` & `test_addon_integrity.py`: `addon.xml` (`2.0.0`), `<settings version="1">` (with `<option>hidden</option>` on `lan_pin`), `strings.po` `#30000`–`#30099`, `service.py` settings diffing + in-place router config hot-reload + `EADDRINUSE` resilience + `0600` `runtime_state.json` token handoff (non-secret-only `Window(10000)` mirror) to `default.py`, `WindowDialog` `onAction()` + SWIG disposal.

#### [MODIFY] `README.md`, `AGENTS.md`, `docs/README.md`, `changelog.txt`, `news.txt`
Rewrite documentation for `v2.0.0` enforcing Kanso ecosystem parity (`news.txt` dividers `<= 32` chars, `AGENTS.md <= 18,500` bytes, `addon.xml` `2.0.0` matching top `changelog.txt` entry, UNIX LF / no BOM / `0644` permissions, and zero RFC 1918 LAN IPs or local paths — using `<lan-host>` / `192.0.2.x` in docs and tests).

---

## Verification Plan

### Automated Tests
```bash
# Verify zero native binaries or legacy files remain
find service.kanso.gatecrasher -type f \( -name '*.so' -o -name '*.pyd' -o -name '*.dll' \)

# Lint & bytecode check
ruff check --select E9,F63,F7,F82,F811,F405,F541 service.kanso.gatecrasher/
python3 -m compileall -q service.kanso.gatecrasher/service.py service.kanso.gatecrasher/default.py service.kanso.gatecrasher/resources/lib/kanso_gatecrasher

# Offline unit tests with Python 3.12 -W default and ResourceWarning as error
python3 -W default -W error::ResourceWarning:kanso_gatecrasher -m pytest service.kanso.gatecrasher/tests

# Standalone CLI smoke check
PYTHONPATH=service.kanso.gatecrasher/resources/lib python3 -m kanso_gatecrasher --help

# Ecosystem verification gate
python3 development.kanso/scripts/verify_kanso_ecosystem.py --repo service.kanso.gatecrasher
```

### Manual Verification
- Verify `GET /ui` and `GET /health` via standalone CLI (`DATA_DIR=$(mktemp -d) && PYTHONPATH=service.kanso.gatecrasher/resources/lib python3 -m kanso_gatecrasher --host 127.0.0.1 --port 8191 --data-dir "$DATA_DIR"`), paste a sample cURL command, and confirm `SessionVault` stores and redacts the `cf_clearance` token.

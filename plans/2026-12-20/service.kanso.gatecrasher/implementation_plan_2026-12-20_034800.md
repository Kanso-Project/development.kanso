# Implementation Plan: `service.kanso.gatecrasher` `v2.1.0` — 100% Self-Contained Pure-Python Kodi / Android ARM Architecture (Zero External Software or Browsers)

## Goal Description

Refactor and upgrade `service.kanso.gatecrasher` (`v2.0.0` → `v2.1.0`) so that **100% of its features run natively inside Kodi 21 (Omega) & Kodi 22 (Piers) on Android ARM (`armeabi-v7a`, `arm64-v8a`), Windows, Linux, and macOS with zero additional installed software, zero external browsers, zero Docker, and zero native `.so`/`.dll`/`.pyd` binaries**.

### What Is Removed Completely
- **Remove `curl_cffi_transport.py` (`curl_cffi`):** Cannot load from Android Kodi's `noexec` add-on directory (requires compiled C/BoringSSL `.so` binaries).
- **Remove `niquests`:** Never included (requires compiled Rust `wassima` / `jh2` / `qh3` `.so` binaries).
- **Remove external `httpx_transport.py`:** Replaced by a self-contained bundled pure-Python HTTP/2 transport (`h2_transport.py`) that works out of the box with zero external installs.
- **Remove `cdp_browser.py` (external Chromium browser launcher):** Requires an external desktop browser binary unavailable on Android ARM.
- **Remove all related settings/flags/docs** (`prefer_curl_cffi`, `enable_cdp_browser`, `browser_path`, `--no-cdp`, `--no-curl-cffi`, `--browser-path`, and `local_browser_detected`/`curl_cffi_available` dead stubs).

### What Replaces Them (100% Pure Python, Native on Android ARM Kodi)
1. **Native Pure-Python HTTP/2 Transport (`h2_transport.py` + bundled MIT pure-Python `h2`, `hpack`, `hyperframe`):**
   - Only 3 tiny, zero-dependency, 100% pure-Python MIT packages (~28 `.py`/LICENSE files, **zero** `.so` files, stripped of `dist-info`/`py.typed` so `kodi-addon-checker` stays clean).
   - Negotiates real **HTTP/2 (`ALPN: h2`)** directly over Kodi's built-in OpenSSL on Android ARM (32-bit & 64-bit), Windows, Linux, and macOS.
   - Emits **Chrome-aligned HTTP/2 `SETTINGS`** (`HEADER_TABLE_SIZE=65536`, `ENABLE_PUSH=0`, `INITIAL_WINDOW_SIZE=6291456`, `MAX_HEADER_LIST_SIZE=262144`), **`WINDOW_UPDATE` (`15663105`)**, and exact browser pseudo-header order (`:method`, `:authority`, `:scheme`, `:path`) — eliminating HTTP/1.1 fingerprint mismatches when replaying Chrome `cf_clearance` cookies on Android TV.
   - Automatically falls back to `StdlibTransport` (HTTP/1.1) when a server negotiates `http/1.1` via ALPN or uses plain `http://`.
2. **Full Browser-Ordered Navigation Header Templates & Complete Client Hints (`header_profiles.py`):**
   - Full `curl-impersonate`-derived header ordering for `chrome`, `chrome_android`, `edge`, `firefox`, `safari`, and `safari_ios` (`sec-ch-ua`, `sec-ch-ua-mobile`, `sec-ch-ua-platform`, `upgrade-insecure-requests`, `user-agent`, `accept`, `sec-fetch-*`, `accept-encoding`, `accept-language`, `priority`).
   - Captures, persists (`domain_sessions` idempotent `ALTER TABLE` migration), and replays `sec_ch_ua_platform` and `sec_ch_ua_mobile` alongside `sec_ch_ua`, `user_agent`, and `accept_language`.
3. **Chrome-Aligned TLS Cipher Suite Tuning on Kodi OpenSSL (`header_profiles.py`):**
   - Configures `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` with `TLSv1.2+` minimum and guarded `ctx.set_ciphers(...)` prioritizing `ECDHE-ECDSA/RSA-AES128/256-GCM` + `CHACHA20` and stripping legacy `SHA1`/`DHE`/`ARIA` ciphers.
4. **100% Pure-Python Stdlib DNS-over-HTTPS Resolver (`doh.py`):**
   - Built strictly on Python stdlib (`urllib.request` JSON DoH query + bounded in-memory TTL cache), resolving `A`/`AAAA` records and connecting directly to the resolved IP while preserving TLS **SNI (`server_hostname`)** and certificate verification — bypassing ISP DNS blocks natively on Android ARM Kodi.
5. **Expanded Interstitial Detection, Smart `maxTimeout`, Binary/PDF Safety & Stdlib Zstd:**
   - Expanded Cloudflare/Turnstile/DDoS-Guard HTML markers (`interstitial.py`).
   - Smart `maxTimeout` normalization (`< 1000` → seconds; `>= 1000` → ms).
   - `contentType` in `/v1` `solution` + base64 encoding for binary/PDF payloads.
   - Stdlib `gzip`, `deflate`, and guarded Python 3.14+ stdlib `compression.zstd` decoding.
6. **Pure-Python Web UI Enhancements & Thin Kodi Entrypoints:**
   - Authenticated Netscape `cookies.txt` import (`#HttpOnly_` support) & Vault JSON backup/restore in `webui.py`, plus per-domain `browser_profile` selector.
   - Thin `<= 15`-line `service.py` and `default.py` entrypoints delegating to `kanso_gatecrasher/kodi_service.py` and `kanso_gatecrasher/kodi_ui.py` (clearing `kodi-addon-checker` entry-point warnings).

---

## Proposed Changes

### Component 1: Cleanup Removed Transports & External Browser Code
- Delete `resources/lib/kanso_gatecrasher/transports/curl_cffi_transport.py`, `resources/lib/kanso_gatecrasher/transports/httpx_transport.py`, `resources/lib/kanso_gatecrasher/cdp_browser.py`, and `tests/test_cdp_browser.py`.

### Component 2: Native Pure-Python HTTP/2, Browser Headers, TLS Tuning & DoH
- Add `resources/lib/kanso_gatecrasher/_vendor/{h2,hpack,hyperframe}/` (pure-Python MIT `.py` + `LICENSE` files only).
- Add `resources/lib/kanso_gatecrasher/header_profiles.py`, `resources/lib/kanso_gatecrasher/doh.py`, and `resources/lib/kanso_gatecrasher/transports/h2_transport.py`.
- Upgrade `resources/lib/kanso_gatecrasher/transports/base.py`, `stdlib_transport.py`, `upstream_transport.py`, and `transports/__init__.py`.

### Component 3: Core Models, Interstitials, Vault, Protocol, Router & Web UI
- Update `models.py` (`VERSION = "2.1.0"`, smart s/ms `clamp_timeout_seconds()`, `sec_ch_ua_platform`/`sec_ch_ua_mobile`, `wait_in_seconds`, `content_type`), `curl_parser.py` (extra Client Hints + `parse_netscape_cookies()`), `vault.py` (idempotent `ALTER TABLE` migration + `export_vault_dict()`/`import_vault_dict()`), `interstitial.py`, `protocol.py`, `router.py`, `webui.py`, `server.py`, and `__main__.py`.

### Component 4: Thin Kodi Entrypoints, Settings, Manifest & Docs (`v2.1.0`)
- Add `kanso_gatecrasher/kodi_service.py` & `kanso_gatecrasher/kodi_ui.py` behind thin `<= 15`-line `service.py` and `default.py`.
- Update `resources/settings.xml`, `strings.po`, `pyproject.toml`, `addon.xml`, `changelog.txt`, `news.txt`, `README.md`, `AGENTS.md`, `docs/README.md`, `extras/browser-extension/`, and ecosystem docs/GitHub metadata.

---

## Verification Plan

```bash
find service.kanso.gatecrasher -not -path '*/.git/*' -type f \( -name '*.so' -o -name '*.pyd' -o -name '*.dll' \)
ruff check --select E9,F63,F7,F82,F811,F405,F541 service.kanso.gatecrasher/
python3 -m compileall -q service.kanso.gatecrasher/service.py service.kanso.gatecrasher/default.py service.kanso.gatecrasher/resources/lib/kanso_gatecrasher
python3 -W default -W error::ResourceWarning:kanso_gatecrasher -m pytest -v service.kanso.gatecrasher/tests
kodi-addon-checker --branch=omega service.kanso.gatecrasher
python3 development.kanso/scripts/verify_kanso_ecosystem.py --repo service.kanso.gatecrasher
```

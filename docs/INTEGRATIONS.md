# Cross-Repository Integrations & IPC Contracts (`docs/INTEGRATIONS.md`)

## 1. Window(10000) Properties & Settings Epoch Synchronization

Because Kodi spawns isolated `CPythonInvoker` interpreters per plugin execution under `<reuselanguageinvoker>false</reuselanguageinvoker>`, `plugin.video.kanso`, `service.kanso`, `service.subtitles.kanso`, and `context.kanso` coordinate state through `xbmcgui.Window(10000)` properties and SQLite WAL DBs:

- **3-Way Settings Epoch Sync:**
  - `service.kanso` daemon watches `plugin.video.kanso`, `service.kanso`, and `service.subtitles.kanso` `settings.xml` `(st_mtime_ns, st_size)` and bumps `kanso.service_settings_epoch` / `kanso.subtitle_settings_epoch` on `Window(10000)` when settings change.
  - `kanso_service.settings_proxy.SettingsRouter` checks epochs before reading cached settings so all add-ons observe updates immediately without restarting Kodi.
- **Cross-Addon IPC Keys (`kanso.*`):**
  - All shared properties use the `kanso.*` namespace (e.g., `kanso.service_settings_epoch`, `kanso.subtitle_settings_epoch`, `kanso.embed_sub_signs_only`, `kanso.has_full_dialog`, `kanso.next_ep_resolved.*`).
  - Payloads exceeding `65,536` UTF-8 bytes are stored in `cache.db` rather than `Window(10000)`.

---

## 2. Database Sync (`service.kanso` ↔ `database.anime.kanso`)

- `kanso_service.sync` downloads `manifest.json`, `anime_mappings.db.xz`, and `anime_metadata.db.xz` from:
  - `https://github.com/Kanso-Project/database.anime.kanso/releases/download/latest/`
- Validates `.etag`, SHA-256 checksums, and `PRAGMA quick_check(1)` before atomically swapping `.db` files (preserving `.bak` fallback).
- Static dictionaries (`mappings.db`, `anime_metadata.db`, `info.db`) are always opened via `file:{abs_path}?mode=ro` (`uri=True`) with pooled connection refcounting (`acquire_connection()` / `release_connection()`).

---

## 3. Local Solver Daemons & Auxiliary Add-ons

- **`service.kanso.megacloud`:** Exposes local HTTP resolver on `127.0.0.1:4000` for Megacloud/Vidcloud embeds.
- **`service.kanso.gatecrasher`:** Provides both in-process `kanso_gatecrasher` module and local `:8191` `/v1` HTTP proxy (backed by bundled pure-Python HTTP/2, stdlib DoH, WAL Session Vault, and local QR Web UI with zero external software); HTTP callers pass `'returnOnlyCookies': False`.
- **`gatecrasher-webext`:** Manifest V3 Firefox (Desktop & Android, self-hosted AMO-signed XPI via `updates.json`) and Chrome companion extension pushing active-tab browser cookies, User-Agent, and Client Hints directly to `service.kanso.gatecrasher`'s `/api/v1/tokens/import` endpoint.
- **`context.kanso`:** Resolves `ListItem.Property(...)` / `DBID` / plugin URLs on Home widgets and `MyVideoNav`, dispatching `ActivateWindow(Videos,...,return)` on Home widgets, `Container.Update(...)` inside `MyVideoNav`, and `RunPlugin(...)` for modals.
- **`metadata.anime.kanso`:** Consumes AniList + `database.anime.kanso` mappings to populate Kodi's native video library.
- **`resource.images.studios.kanso.{coloured,white}`:** Consumed by Kodi skins via `type="studios"` when `InfoTagVideo.setStudios()` supplies the normalized primary studio name.

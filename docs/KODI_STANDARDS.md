# Official Kodi Naming, Packaging & SWIG Standards (`docs/KODI_STANDARDS.md`)

Derived from Kodi Wiki ([Add-on structure](https://kodi.wiki/view/Add-on_structure), [Add-on rules](https://kodi.wiki/view/Add-on_rules), [About Add-ons](https://kodi.wiki/view/About_Add-ons)), `kodi-addon-checker`, and upstream Kodi `xbmc/addons/addoninfo/AddonInfo.cpp`.

---

## 1. Add-on ID & Directory Naming Rules

1. **Exact Match:** Repository/ZIP top-level folder name MUST equal `addon.xml`'s `<addon id="...">`.
2. **Allowed Characters:** Strictly lowercase ASCII `[a-z0-9.-]`, structured as `<type>[.<media>].<name>`.
3. **Standard Prefixes Used in Kanso-Project:**
   - `plugin.video.*` → `xbmc.python.pluginsource` (`<provides>video</provides>`)
   - `service.*` → `xbmc.service` (replaces legacy `script.service.*` for pure background services)
   - `service.subtitles.*` → `xbmc.subtitle.module`
   - `context.*` → `kodi.context.item`
   - `metadata.*` → `xbmc.metadata.scraper.{tvshows,movies}`
   - `resource.images.studios.*` → `kodi.resource.images` (`type="studios"`)
   - `repository.*` → `xbmc.addon.repository`

---

## 2. `addon.xml` & Package Rules (`kodi-addon-checker`)

- Valid UTF-8 XML (`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`).
- `<requires><import addon="xbmc.python" version="3.0.1"/></requires>` for Python 3 Kodi 20/21/22 add-ons (or `kodi.resource` `1.0.0` for image resource packs).
- `<extension point="xbmc.addon.metadata">` includes `<summary lang="en_GB">` (or `en`), `<description lang="en_GB">`, `<platform>all</platform>`, `<license>`, `<source>`, and `<assets>` (`icon.png`, optional `fanart.jpg`, `clearlogo.png`, `poster.png`, `screenshot`).
- Localization uses GNU gettext `resources/language/resource.language.en_gb/strings.po` (`#30000`–`#30999`); legacy `strings.xml` is forbidden.
- UNIX LF line endings, no UTF-8 BOM, `0644` permissions on text/changelog/license files, lowercase file paths inside `resources/`, zero `.pyc`/`.pyo`/`.dll`/`.so` binaries, and zero `AGENTS.md`, `WORKSPACE_AGENTS.md`, `AGENTS.local.md`, `.agents/`, `.gemini/`, `tests/`, `docs/`, `scratch/`, or `.git/` entries in release ZIPs.

---

## 3. Dual Kodi 20/21 (Nexus/Omega) & Kodi 22 (Piers) Runtime Contracts

- **`InfoTagVideo`:** Always use `vinfo = li.getVideoInfoTag()` typed setters; never call `ListItem.setInfo()`. Guard Kodi 22+ exclusive setters (`setOriginalLanguage`, `setTagLine`, `setSeasonPlot`, `setAvailableFanart`, `setHdrType`) with `hasattr` and mirror to `li.setProperty(...)` for Kodi 20/21 skins.
- **SWIG Non-Null Contracts:** Coerce every argument passed to `xbmc.Actor`, `xbmcgui.ListItem`, `vinfo`, and `Settings.set*` with `coerce_str()` / `coerce_int()` / `coerce_float()`.
- **Language Codes:** Use `is_language_match()` so BCP 47 (`ja`, `en`) and ISO 639-2 (`jpn`, `eng`) match identically.
- **64 KB Window Property Ceiling & Modal Safety:** Reject `> 65,536` UTF-8 bytes in `Window(10000)` / `BaseWindow`; wrap `doModal()` in `try...finally: dlg.close(); del dlg`; handle `[9, 10, 92, 216]` Android TV Back keys cleanly; never mix `onAction(7/100)` with `onClick()`.

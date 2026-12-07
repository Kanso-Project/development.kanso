# Implementation Plan: Adopting AutoWidget into `Kanso-Project` (Kodi 21 Omega & Kodi 22 Piers)

## Goal

Adopt [drinfernoo/plugin.program.autowidget](https://github.com/drinfernoo/plugin.program.autowidget) (`v3.7.0`, LGPL-3.0) as a standalone, modernized Kanso ecosystem add-on under `/mnt/sharedroot/projects/Kanso-Project/`, fully updated for **Kodi 21 (Omega)**, **Kodi 22 (Piers)**, and **Python 3.12–3.14**, passing `kodi-addon-checker` with 0 errors and shipping via Kanso's GitHub-native multi-channel release pipeline (`repository.kanso` → `https://kanso-project.github.io/`).

---

## Naming Analysis & Resolved User Decisions

- **Add-on ID & Repo Name:** `plugin.autowidget.kanso` (explicit user choice; valid in Kodi 21/22 & `kodi-addon-checker`).
- **Display Name & Artwork:** `Kanso AutoWidget` with **Kanso-themed artwork** (`icon.png`, `fanart.jpg`, `banner.png`, `clearlogo.png`).
- **Legacy AutoWidget Data Import:** Enabled — includes **Tools → Import from Legacy AutoWidget** (`mode=import_legacy`) plus automatic `plugin://plugin.program.autowidget` → `plugin://plugin.autowidget.kanso` rewriting on backup restore and legacy import.

---

## Exhaustive Audit of Upstream `plugin.program.autowidget v3.7.0`

Every one of the 19 Python files, `addon.xml`, and `resources/settings.xml` was audited + validated with `kodi-addon-checker --branch=omega`:

### 1. `kodi-addon-checker` & Manifest Blockers (`4` Errors, `3` Warnings)
- **Invalid `<provides>` value:** `<provides>executable video music</provides>` fails XSD (`music` is invalid; must be **`audio`**).
- **Missing `xbmc.python` dependency:** Must declare `<import addon="xbmc.python" version="3.0.1"/>`.
- **Legacy `script.module.six` dependency:** Completely obsolete in Python 3; remove `six` from `addon.xml` and all 19 Python files.
- **Invalid `<assets><poster>`:** Kodi's `assetsList` XSD rejects `<poster>` (only `icon`, `fanart`, `screenshot`, `clearlogo`, `banner` are valid).
- **`<news>` exceeds 1500-char XSD maxLength:** Move full history to `changelog.txt` / `news.txt` and keep `<news>` concise (`< 1500` chars).
- **Legacy `resources/settings.xml` (v0):** Fails `kodi-addon-checker` (`Invalid xml found`). Migrate to Kodi 19+/21/22 `<settings version="1">` XML schema with `<section>`, `<category>`, `<group>`, `<level>`, `<default>`, `<constraints>`, `<control>`, `<dependencies>`, and `<help>` tooltips in `strings.po`.
- **`<reuselanguageinvoker>true</reuselanguageinvoker>` + Module-Level State Bugs:** Set `<reuselanguageinvoker>false</reuselanguageinvoker>` AND make all setting/art/string lookups lazy runtime getters.

### 2. Fatal Kodi 22 (Piers) Breaking API Removals
- **`directory.py` (`ListItem.setInfo`, `setCast`, `setUniqueIDs`, `addStreamInfo`):** Migrate completely to **`item.getVideoInfoTag()`** (`xbmc.Actor`, `setUniqueIDs`, `setResumePoint`, `addVideoStream(xbmc.VideoStreamDetail(...))`, `addAudioStream(xbmc.AudioStreamDetail(...))`, `addSubtitleStream(xbmc.SubtitleStreamDetail(...))`, typed setters + `hasattr` guards) and **`item.getMusicInfoTag()`**, plus `hasattr`-guarded `item.setDateTime(...)` and strict non-`None` SWIG coercion.

### 3. Kodi 22 Shutdown Hangs, Crashes & Upstream Bugs Fixed
- **`refresh.py`**: Resilient `System.FreeMemory` parsing (`KB`/`MB`/`GB`), `daemon=True` workers & playback thread using `monitor.waitForAbort(0.5)`, cooperative `super().__init__()`, defensive guards on deleted widgets/paths/zero duration, namespaced `kanso.context.autowidget` & `kanso.autowidget-{id}-refresh` window properties.
- **`cache.py`**: `daemon=True` notification thread with bounded retries + `waitForAbort(0.5)`, `xbmcvfs.exists()` on VFS paths, safe `widget_id=None` handling in `cache_and_update()`, `threading.RLock()` JSON locking, non-mutating history copy.
- **`edit.py`**: Raw regex `r"..."`, fix `utils.info_types` crash, fix swapped `re.sub` args, fix double `del dialog` and `-1` cancel wrapping, lazy `advanced`/`warning_shown` reads.
- **`menu.py`**: Dynamic `plugin://` URLs, fixed `.xsp` smart playlist precedence bug, deleted-path guards, Tools menu item `#30167` (`import_legacy`).
- **`manage.py`**: Guard `read_file()` `None`, fix double `del dialog`, fix `-1` cancel wrap in `choose_paths()`, lazy string lookups.
- **`backup.py`**: Pure-Python `zipfile` backup/restore via `xbmcvfs.File` with Zip-Slip path traversal guard, exact filtered-choice extension mapping, legacy URL rewriting, and `import_from_legacy()`.
- **`utils.py` & `settings.py`**: Pure Python 3 defensive C++ setting accessors, zero `six`/`LOGNOTICE`/`print()`, cached `get_info_keys()`, safe PIL tinting with fallback.

---

## Verification Plan
- Hermetic Kodi 21 (`Omega`) & strict Kodi 22 (`Piers`) pytest suite (`tests/test_autowidget.py`) + Ruff + `compileall` + `kodi-addon-checker --branch=omega` (0 errors) + `verify_kanso_ecosystem.py`.
- Multi-channel GitHub release (`v1.0.0.omega.1`, `v1.0.0.piers.1`) → `repository.kanso` → `https://kanso-project.github.io/` live SHA-256 verification.

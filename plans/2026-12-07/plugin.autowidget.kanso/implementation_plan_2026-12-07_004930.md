# Implementation Plan: `plugin.autowidget.kanso` (`v1.2.0`) — Upstream Issue Fixes & Feature Pack

## Goal

Implement **4 upstream bug fixes** (`#157`, `#155`, `#144`, `#152`) and **9 high-value community features** (`#80`, `#135`, `#45`, `#47`, `#119`, `#20`, `#156`/`#158`/`#28`, `#34`, `#133`) from `drinfernoo/plugin.program.autowidget` into **`plugin.autowidget.kanso` `v1.2.0`** (`v1.2.0.omega.1` & `v1.2.0.piers.1`), keeping 100% Kodi 21/22 compatibility, zero `kodi-addon-checker` warnings/errors, and zero regressions to our `v1.1.1` SWR/even-quota merge engine.

---

## User Review Required

> [!IMPORTANT]
> Quick confirmation on 3 defaults before implementation (all configurable in Settings / Editor):
> 1. **Proactive Background Expiry Sweep (`#135` — `cache.background_sweep_enabled` / `cache.background_sweep_minutes`):** Default **`enabled = true`**, sweeping every **`5` minutes** while idle (not playing video) and queueing up to **`4`** expired active widget caches per sweep so Home widgets stay warm before you even navigate back to Home.
> 2. **Virtual Paging for Unpaged Lists (`#133` — `widgets.virtual_page_size`):** Default **`0` (Off globally)** so existing widgets don't unexpectedly truncate, with a `0–100` slider (step `5`, e.g. `25` or `50`) in Settings AND a per-widget `page_size` override inside **Edit Widget**.
> 3. **Auto-Sync Exploded Groups (`#34`):** Prompt *"Auto-sync this group on refresh?"* when creating a new Exploded group (default **`No`** unless confirmed), plus a toggleable **`synced`** field inside **Edit Group** so any exploded group can enable/disable syncing anytime while preserving custom labels/art on existing paths.

---

## Architecture Overview

```mermaid
flowchart TD
    SVC["RefreshService (_update_widgets)\nIdle Expiry Sweep (#135, every 5m)\n+ Synced Exploded Groups (#34)"] --> Q["OrderedSetQueue (2 workers)"]
    Q --> CACHE["SWR Compact Cache + Per-Group TTL"]
    MENU["menu.py\n- Home Guard on static/cycling (#157)\n- Hide Shortcuts filter (#119)\n- Subgroups folder nav (#156/#158/#28)\n- PVR & Quoted PlayMedia (#155/#152)"] --> SORT["Sorting & Paging Pipeline\n- sort_by + Seeded Random (#80/#47)\n- Per-widget paged/show_next (#45)\n- Local Virtual Paging (#133)"]
    SORT --> RENDER["Kodi 21/22 InfoTagVideo / InfoTagMusic"]
    EDIT["edit.py / add.py\n- Common Path Presets (#20)\n- Hide/Unhide toggle (#119)\n- Accurate clone count (#144)\n- Cycle-safe Subgroup linker (#156)"] --> STORE["Atomic .group / .widget JSON"]
```

---

## Proposed Changes

### Batch 1 — 4 Upstream Bug Fixes (`#157`, `#155`, `#144`, `#152`)

#### [MODIFY] [`resources/lib/menu.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/menu.py) & [`resources/lib/common/utils.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/common/utils.py)
- **`#157` Home Guard in `path_menu()` (`static` & `cycling`):**
  - Mirror our `v1.1.1` `merged_path()` fix: if `not widget_def` and `utils.get_active_window() == "home"`, silently auto-initialize `static` (`keep=0`) or `cycling` (`action="next"`, `keep=list(range(len(paths)))`) instead of popping modal `dialog.select()` on Home (still prompts normally in Skin Settings / dialogs).
- **`#155` Native Kodi PVR Section Shortcuts (`call_path()` & `utils.windows`):**
  - Add `_resolve_pvr_action(raw_file, filetype)` in `menu.py`:
    - Playable channel URLs (`.pvr` or `filetype == "file"` under `pvr://channels/`) → `PlayMedia("{escaped}")`.
    - Directory sections → native PVR windows instead of `Videos`:
      - `pvr://guide/tv` → `ActivateWindow(TVGuide)` | `pvr://guide/radio` → `ActivateWindow(RadioGuide)`
      - `pvr://channels/tv` → `ActivateWindow(TVChannels,"{escaped}",return)` | `pvr://channels/radio` → `ActivateWindow(RadioChannels,"{escaped}",return)`
      - `pvr://recordings/tv` → `ActivateWindow(TVRecordings,"{escaped}",return)` | `pvr://recordings/radio` → `ActivateWindow(RadioRecordings,"{escaped}",return)`
      - `pvr://timers/tv` → `ActivateWindow(TVTimers,"{escaped}",return)` | `pvr://timers/radio` → `ActivateWindow(RadioTimers,"{escaped}",return)`
      - `pvr://search/tv` → `ActivateWindow(TVSearch)` | `pvr://search/radio` → `ActivateWindow(RadioSearch)`
- **`#152` Consistent `PlayMedia` Quoting (`call_path()`):**
  - Escape inner quotes and wrap all `PlayMedia(...)` calls cleanly (`PlayMedia("{escaped}")`) so plugin URLs with commas, spaces, or query params never truncate inside Kodi's built-in command parser.

#### [MODIFY] [`resources/lib/add.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/add.py)
- **`#144` Accurate Copy/Clone Count in `_copy_path()`:**
  - Track `copied = 0`, increment only when `_add_path()` is actually called (excluding skipped playable `movie`/`episode`/`musicvideo`/`song` items), and format notification `#30104` with `copied` instead of `len(files)`.

---

### Batch 2 — Sorting, Paging & Proactive Expiry Sweep (`#80`, `#45`, `#47`, `#135`, `#133`)

#### [MODIFY] [`resources/lib/menu.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/menu.py)
- **`#80` List Sorting + `#47` Deterministic Seeded Random Sort:**
  - Add `sort_items(items, sort_by="default", seed=None)` supporting:
    - `default` (preserve upstream/interleaved order)
    - `title_asc`, `title_desc` (BBCode-stripped, case-insensitive)
    - `year_desc`, `year_asc` (numeric `year`)
    - `rating_desc` (float `rating`)
    - `date_desc` (ISO `dateadded` → `premiered` → `firstaired`)
    - `random` — uses `random.Random(seed)` seeded from `(widget_id, widget_def.get("sort_seed", 0))` (seed rotates only on widget refresh/cycle, NEVER on page navigation, so Next Page is 100% consistent!).
  - Apply in both `show_path()` (respecting `widget_def["sort_by"]` → `widget_path["sort_by"]` → `"default"`) and `merged_path()` (after dedup-first even-quota selection so all lists stay evenly represented before sorting!).
- **`#45` Per-Widget Paging Overrides:**
  - In `show_path()` and `merged_path()`, resolve `show_next` from `widget_def.get("show_next", -1)` (`>= 0` overrides global `widgets.show_next`) and `paged_widgets` from `widget_def.get("paged", "default")` (`"true"`/`"false"` overrides global `widgets.paged`).
- **`#133` Virtual Paging for Unpaged Lists:**
  - Resolve `page_size` from `widget_def.get("page_size", -1)` (`>= 0` overrides global `widgets.virtual_page_size`, `0 = off`).
  - In `show_path()`, when `page_size > 0`, `not merged`, no native `Next Page` item was detected, and `len(real_items) > page_size`:
    - Read `vpage = max(0, int(widget_def.get("virtual_page", 0) or 0))` and clamp to valid page bounds.
    - Render `real_items[start : start + page_size]` locally from cache.
    - Prepend `Previous Page` (`mode=path&action=update&id=<wid>&target=virtual_prev`) when `vpage > 0`, and append `Next Page` (`mode=path&action=update&id=<wid>&target=virtual_next`, `specialsort="bottom"`) when more items remain.

#### [MODIFY] [`resources/lib/common/cache.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/common/cache.py) & [`resources/lib/refresh.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/refresh.py)
- **`#135` Background Expiry-Based Cache Sweep:**
  - Add `cache.get_expired_active_paths(max_items=4)` scanning active `.history` files belonging to existing `.widget` files, computing `expiry = last_ts + predict_update_frequency(history, min_ttl=effective_ttl)`, and returning expired `(path_hash, path, widget_id)` entries sorted by most-overdue first.
  - Inside `RefreshService._update_widgets()`'s `tick(step=5, ...)` loop, run a lightweight idle sweep every `cache.background_sweep_minutes` (default `5m`, when `cache.background_sweep_enabled` is `true`, not playing video, and `self.queue.empty()`), enqueuing expired active paths non-destructively (SWR).
- **`#47` & `#133` State Updates in `refresh.py`:**
  - Rotate `widget_def["sort_seed"] = int(time.time())` and reset `widget_def["virtual_page"] = 0` whenever a widget rotates (`refresh()`) or resets (`update_path(wid, "reset")`).
  - Handle `target == "virtual_next"` and `target == "virtual_prev"` in `update_path()` with instant targeted `kanso.autowidget-{wid}-refresh` bump (zero network requests).

---

### Batch 3 — Hide Shortcuts, Common Path Presets, Subgroups & Synced Exploded Groups (`#119`, `#20`, `#156`/`#158`/`#28`, `#34`)

#### [MODIFY] [`resources/lib/menu.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/menu.py), [`resources/lib/edit.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/edit.py), [`resources/lib/manage.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/manage.py), [`resources/lib/add.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/add.py), [`resources/lib/common/router.py`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/lib/common/router.py)
- **`#119` Hide / Unhide Shortcuts & Paths:**
  - Add `"hidden": False` support on `path_def` (editable in `edit.py` + quick context menu item **"Hide" / "Unhide"** in `_create_path_context_items()` routed via `mode=manage&action=toggle_hide&group=<gid>&path_id=<pid>`).
  - In `group_menu()`: hide `path_def.get("hidden")` when `_window == "home"`; show with `[COLOR firebrick](Hidden)[/COLOR]` inside Group Editor (`_window != "home"`).
  - In `path_menu()` and `merged_path()`: exclude hidden paths from active widget rotation/merging.
- **`#20` Common Path Presets in `edit.py`:**
  - Add `"preset"` / common path picker inside `_get_value()` when editing `file` on a shortcut/path (lets user choose **Custom Manual Input** or pick from curated Kodi Windows, PVR Sections, and Kodi Built-ins, auto-populating `file`, `filetype`, and `window`).
- **`#156` / `#158` / `#28` Shortcut Subgroups (Cycle-Safe Nested Folders):**
  - Add `manage.would_create_cycle(parent_group_id, child_group_id)` (BFS traversal of all `target == "subgroup"` links preventing `A -> A` and `A -> B -> A`).
  - Add `add.add_subgroup(parent_group_id)` (routed via `mode=manage&action=add_subgroup&group=<gid>`): lets user **Create New Subgroup** or **Link Existing Shortcut Group**, validates non-cyclic, and appends a `{"target": "subgroup", "subgroup_id": child_id, ...}` entry to `parent_group_def["paths"]`.
  - In `group_menu()`:
    - Render `target == "subgroup"` entries as `isFolder=True` navigating directly to `params={"mode": "group", "group": child_id}`.
    - Inside shortcut groups (`_window != "home"`), display a bottom **`Add Subgroup`** action item (`specialsort="bottom"`).
- **`#34` Auto-Sync Exploded Groups:**
  - In `add._copy_path()` when `_type == "explode"`, record `group_def["source_path"] = path_def["file"]["file"]` and prompt *"Enable auto-sync for this exploded group?"* (setting `group_def["synced"] = True/False`, also toggleable anytime in **Edit Group**).
  - Add `refresh.sync_exploded_group(group_id)`:
    - Re-fetches `source_path` via `Files.GetDirectory`, skips playable/page items, preserves existing paths & user edits matched by `file["file"]`, appends new folders, and removes disappeared auto-synced folders (keeping manual paths safe!).
    - Invoked automatically by `refresh.refresh_group(group_id)` and during `RefreshService._refresh()` for groups with `synced == True`.

---

### Batch 4 — Settings v1 Schema & Localization (`#30186`–`#30265`)

#### [MODIFY] [`resources/settings.xml`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/resources/settings.xml), `resources/language/resource.language.{en_gb,en_us}/strings.po`, [`addon.xml`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/addon.xml), [`changelog.txt`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/changelog.txt), [`news.txt`](file:///mnt/sharedroot/projects/Kanso-Project/plugin.autowidget.kanso/news.txt)
- Add 3 clean `<settings version="1">` settings with full help tooltips:
  - `widgets.virtual_page_size` (`integer` slider `0`–`100`, step `5`, default `0`)
  - `cache.background_sweep_enabled` (`boolean`, default `true`)
  - `cache.background_sweep_minutes` (`integer` slider `5`–`60`, step `5`, default `5`, visible when `cache.background_sweep_enabled == true`)
- Add all new localized UI & help strings (`#30186`+ and `#30237`+) with 0 duplicate IDs.

---

## Verification Plan

### Automated Tests (`tests/test_autowidget.py`)
Add dedicated, non-vacuous tests for **every single issue**:
1. **`#157`:** `path_menu()` on Home (`_window == "home"`) silently auto-initializes missing `static` & `cycling` widgets without popping modal dialogs.
2. **`#155` & `#152`:** `call_path()` maps `pvr://guide/tv`, `pvr://channels/tv/`, `pvr://recordings/tv/`, `pvr://channels/tv/ch1.pvr`, and quotes `PlayMedia("...")` safely for URLs containing commas/spaces.
3. **`#144`:** `_copy_path()` skipping playable items reports the exact copied count (not total `len(files)`).
4. **`#80` & `#47`:** `sort_items()` sorts correctly by Title A-Z/Z-A, Year, Rating, Date, and seeded Random produces identical order across consecutive calls with the same `sort_seed` (and changes when `sort_seed` rotates).
5. **`#135`:** `cache.get_expired_active_paths()` returns only expired active widget paths ordered oldest-first, and `RefreshService._sweep_expired_caches()` enqueues them without blocking playback.
6. **`#45` & `#133`:** Per-widget `show_next`/`paged` overrides override global settings; virtual paging slices 75 unpaged cached items into 25-item pages with `Next Page` / `Previous Page` and `virtual_next`/`virtual_prev` updates without network calls.
7. **`#119`:** Toggling `hidden` hides items on Home & excludes them from merged/cycling widgets while still showing `[COLOR firebrick](Hidden)[/COLOR]` in Group Editor.
8. **`#20`:** Common Path Preset helper produces valid Kodi `ActivateWindow`/`pvr://`/built-in entries cleanly.
9. **`#156`/`#158`/`#28`:** Adding a Shortcut Subgroup renders `isFolder=True` navigation to child group, and `manage.would_create_cycle()` rejects both direct (`A -> A`) and indirect (`A -> B -> A`) cycles.
10. **`#34`:** `sync_exploded_group()` adds newly appearing folders, removes disappeared synced folders, and preserves custom user labels/art on unchanged folders.

### Static, Packaging & Multi-Channel Release Gates
```bash
pytest -W default -v tests/
ruff check --select E9,F63,F7,F82,F811,F405,F541 .
python3 -m compileall -q .
kodi-addon-checker --branch=omega <staged_dir>
```
- Release **`v1.2.0.omega.1`** & **`v1.2.0.piers.1`** via GitHub Actions → `repository.kanso` → `https://kanso-project.github.io/` with live SHA-256 verification.

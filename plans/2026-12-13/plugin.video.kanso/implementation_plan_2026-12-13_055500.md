# Implementation Plan: Individual Watchlist Menu Customization & Scraper Result View Filters

## Goal Description

This plan delivers two user-requested UI/settings upgrades in **`plugin.video.kanso`**:

1. **Individual Watchlists in `Settings → Menu Customization`:**
   - Replace the single monolithic `Watchlist` entry in Home Screen menu management with four independent entries (**AniList Watchlist**, **Kitsu Watchlist**, **MyAnimeList Watchlist**, **Simkl Watchlist**), each with its own icon (`anilist.png`, `kitsu.png`, `myanimelist.png`, `simkl.png`), independent ordering (Move Up/Down/Top/Bottom), and independent show/hide toggle.
   - Preserve 100% backward compatibility for existing user profiles that still store legacy `'watchlist'` in `menu.mainmenu.order` / `menu.mainmenu.config`.

2. **Expanded Scraper Result View Filters & `Settings → Sort & Filter → Scraper Results` Subgroup:**
   - Expand `SourceSelect` filtering to 5 distinct views, with **View Both (Cached Torrents & Embeds)** as the new default view (excluding uncached torrents by default):
     1. **View Both (Cached & Embeds)** *(Default)*
     2. **View Both (Including Uncached)**
     3. **View Cached**
     4. **View Uncached**
     5. **View Embeds**
   - Place a horizontal, auto-collapsing filter bar directly **under the scraper results list** in `source_select.xml` and `source_select_alt.xml` (showing active highlight and per-view counts), paired with a top active-view status indicator.
   - Add a **Scraper Results** subgroup (`<group id="6">`) under `Settings → Sort & Filter` with a master toggle (`Enable Scraper Result Filters`) and per-grouping visibility toggles so users can disable all filters or hide specific groupings they don't want.
   - Strictly respect `Settings → Scraping → Scrape Uncached Sources` (`show.uncached`): when disabled, uncached results are never returned (even from cached scrape entries) and both uncached filter groupings (`View Both (Including Uncached)` and `View Uncached`) are automatically hidden in both Settings and Source Select.

---

## User Review Required

> [!IMPORTANT]
> **Behavior of Default View vs. Legacy `both`:**
> Previously, `SourceSelect`'s default `'both'` mode displayed `list(self.sources)` — which mixed uncached torrents into the default list whenever `show.uncached` was enabled. With this change, the default `'both'` view strictly shows **Cached Torrents & Embeds** (plus Cloud/Local/Hoster instant sources) and **excludes uncached torrents**; users switch to **View Both (Including Uncached)** or **View Uncached** when they want uncached torrents.

> [!NOTE]
> **Settings Schema & Exhaustive Test Parity:**
> Adding 6 settings under `Sort and Filter` increases `plugin.video.kanso` total declared settings from `544` → `550` (`SORT_AND_FILTER_SETTING_IDS`: `48` → `54`). All string IDs will be allocated inside Kodi's valid add-on range (`#30490`–`#30493` and `#30612`–`#30624`, verified unused in `strings.po`), and `tests/unit/test_all_settings_outcomes.py` + `tests/unit/test_menu_order.py` will be updated in lockstep.

---

## Open Questions

> [!IMPORTANT]
> Please confirm your preference on these two minor details before implementation (or confirm the defaults below):
> 1. **Filter Bar UI Layout:** Plan uses a **horizontal 5-button filter bar directly underneath the scraper results list** (auto-collapsing hidden buttons with live `(N)` counts and active highlight, reachable via Up from item 0 or Down from the last item). Would you prefer this horizontal bar under the list *(Recommended)*, or a single cycle button?
> 2. **Master Filter Toggle OFF (`Enable Scraper Result Filters = false`) when `Scrape Uncached Sources = true`:** Should the un-filtered list still stay on **View Both (Cached Torrents & Embeds)** *(Recommended — matches "Default View should be View Both (Cached Torrents & Embeds)")*, or include uncached sources when filters are turned off?

---

## Proposed Changes

### Component 1: Localization Strings (`strings.po`) & Settings Schema (`settings.xml`)

#### [MODIFY] [strings.po](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/language/resource.language.en_gb/strings.po)
Allocate unused add-on string IDs strictly inside Kodi's `30000`–`30999` range:
- **Individual Watchlist Labels (`#30490`–`#30493`):**
  - `#30490`: `AniList Watchlist`
  - `#30491`: `Kitsu Watchlist`
  - `#30492`: `MyAnimeList Watchlist`
  - `#30493`: `Simkl Watchlist`
- **Scraper Results Subgroup & Filter Settings (`#30612`–`#30624`):**
  - `#30612`: `Scraper Results`
  - `#30613` / `#30614`: `Enable Scraper Result Filters` + help text
  - `#30615` / `#30616`: `Show "View Both (Cached & Embeds)"` + help text
  - `#30617` / `#30618`: `Show "View Both (Including Uncached)"` + help text
  - `#30619` / `#30620`: `Show "View Cached"` + help text
  - `#30621` / `#30622`: `Show "View Uncached"` + help text
  - `#30623` / `#30624`: `Show "View Embeds"` + help text

#### [MODIFY] [settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml)
1. **`Category: Menu Customization` (`group id="1"`):**
   - Update `menu.mainmenu.order` `<default>` from `watchlist,...` to `watchlist_anilist,watchlist_kitsu,watchlist_mal,watchlist_simkl,...`.
   - Update `menu.mainmenu.config` `<default>` from `watchlist,...` to `watchlist_anilist,watchlist_kitsu,watchlist_mal,watchlist_simkl,...`.
   - Add `<option>` entries for all 4 individual watchlist IDs (`watchlist_anilist`, `watchlist_kitsu`, `watchlist_mal`, `watchlist_simkl`) and keep `<option label="30162">watchlist</option>` in `<constraints><options>` solely for pre-upgrade Kodi profile validation compatibility.
2. **`Category: Sort and Filter` — add new `<group id="6" label="30612">` (`Scraper Results`):**
   - Move `sort_filter.reset_category` to the bottom of `group id="6"` (still inside `Sort and Filter` category).
   - Declare 6 boolean settings (all default `true`, level `1`):
     ```xml
     <group id="6" label="30612" help="">
         <setting id="source_select.filters.enabled" type="boolean" label="30613" help="30614">
             <level>1</level>
             <default>true</default>
             <control type="toggle" />
         </setting>
         <setting id="source_select.filter.both" type="boolean" label="30615" help="30616" parent="source_select.filters.enabled">
             <level>1</level>
             <default>true</default>
             <dependencies>
                 <dependency type="visible" setting="source_select.filters.enabled">true</dependency>
             </dependencies>
             <control type="toggle" />
         </setting>
         <setting id="source_select.filter.both_uncached" type="boolean" label="30617" help="30618" parent="source_select.filters.enabled">
             <level>1</level>
             <default>true</default>
             <dependencies>
                 <dependency type="visible">
                     <and>
                         <condition operator="is" setting="source_select.filters.enabled">true</condition>
                         <condition operator="is" setting="show.uncached">true</condition>
                     </and>
                 </dependency>
             </dependencies>
             <control type="toggle" />
         </setting>
         <setting id="source_select.filter.cached" type="boolean" label="30619" help="30620" parent="source_select.filters.enabled">
             <level>1</level>
             <default>true</default>
             <dependencies>
                 <dependency type="visible" setting="source_select.filters.enabled">true</dependency>
             </dependencies>
             <control type="toggle" />
         </setting>
         <setting id="source_select.filter.uncached" type="boolean" label="30621" help="30622" parent="source_select.filters.enabled">
             <level>1</level>
             <default>true</default>
             <dependencies>
                 <dependency type="visible">
                     <and>
                         <condition operator="is" setting="source_select.filters.enabled">true</condition>
                         <condition operator="is" setting="show.uncached">true</condition>
                     </and>
                 </dependency>
             </dependencies>
             <control type="toggle" />
         </setting>
         <setting id="source_select.filter.embeds" type="boolean" label="30623" help="30624" parent="source_select.filters.enabled">
             <level>1</level>
             <default>true</default>
             <dependencies>
                 <dependency type="visible" setting="source_select.filters.enabled">true</dependency>
             </dependencies>
             <control type="toggle" />
         </setting>
         <setting id="sort_filter.reset_category" type="action" label="30985" help="30986">
             ...
         </setting>
     </group>
     ```

---

### Component 2: Individual Watchlists in Menu Management

```mermaid
flowchart LR
    A["Settings -> Menu Customization\n(MenuOrderDialog)"] -->|"saves order & enabled"| B["menu.mainmenu.order\nmenu.mainmenu.config"]
    B --> C["Main._collect_category_menu_items('main')"]
    C --> D1["watchlist_anilist -> add_watchlist(flavor='anilist')"]
    C --> D2["watchlist_kitsu -> add_watchlist(flavor='kitsu')"]
    C --> D3["watchlist_mal -> add_watchlist(flavor='mal')"]
    C --> D4["watchlist_simkl -> add_watchlist(flavor='simkl')"]
    C -->|"legacy fallback"| DL["watchlist -> add_watchlist()"]
    D1 & D2 & D3 & D4 -->|"only if signed in & enabled\nin Settings -> Watchlist"| E["Home Screen Menu"]
```

#### [MODIFY] [menu_order.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/menu_order.py)
- Define `WATCHLIST_MENU_IDS = ('watchlist_anilist', 'watchlist_kitsu', 'watchlist_mal', 'watchlist_simkl')`.
- Replace `('watchlist', 30162, True, 'my_anime.png')` at the top of `DEFAULT_MENU_ITEMS` with the 4 individual entries (27 total items):
  ```python
  ('watchlist_anilist', 30490, True, 'anilist.png'),
  ('watchlist_kitsu', 30491, True, 'kitsu.png'),
  ('watchlist_mal', 30492, True, 'myanimelist.png'),
  ('watchlist_simkl', 30493, True, 'simkl.png'),
  ```
- Keep legacy `'watchlist'` label resolution in `get_item_label()` (`30162`) for safety.
- Upgrade `load_menu_order(menu_key='menu.mainmenu')` for seamless in-place legacy migration:
  - When `cfg['is_main_home']` is `True`:
    - If `raw_order` contains `'watchlist'` and none of `WATCHLIST_MENU_IDS`, replace `'watchlist'` in-place with `WATCHLIST_MENU_IDS` before filtering against `valid_ids` (preserving exact menu slot!).
    - If `config_list` contains `'watchlist'` and none of `WATCHLIST_MENU_IDS`, expand `'watchlist'` in `enabled_set` to all 4 `WATCHLIST_MENU_IDS` (and remove `'watchlist'`).
    - If `not order_setting` and none of `WATCHLIST_MENU_IDS` (nor `'watchlist'`) are in `enabled_set`, auto-enable `WATCHLIST_MENU_IDS` (preserving legacy pre-order-customization auto-inclusion).
    - If `order_setting` IS set and `'watchlist'` was absent from `config_list` (user deliberately hid Watchlist), keep all 4 disabled.

#### [MODIFY] [WatchlistIntegration.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/WatchlistIntegration.py)
- Extend `add_watchlist(items, flavor_name=None)`:
  ```python
  def add_watchlist(items, flavor_name=None):
      flavors = WatchlistFlavor.get_enabled_watchlists()
      if flavors:
          for flavor in flavors:
              if flavor_name and flavor.flavor_name != flavor_name:
                  continue
              label = f"{flavor.username}'s {flavor.title}" if flavor.username else f"{flavor.title} Watchlist"
              items.append((label, f"watchlist/{flavor.flavor_name}", flavor.image, {}))
      return items
  ```

#### [MODIFY] [Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py)
- In `_collect_category_menu_items('main', ...)`:
  - Register individual flavor generators alongside legacy `'watchlist'`:
    ```python
    if menu_items_key == 'main':
        items_by_id['watchlist'] = lambda: add_watchlist([])
        for _wl_id, _wl_flavor in (
            ('watchlist_anilist', 'anilist'),
            ('watchlist_kitsu', 'kitsu'),
            ('watchlist_mal', 'mal'),
            ('watchlist_simkl', 'simkl'),
        ):
            items_by_id[_wl_id] = lambda fl=_wl_flavor: add_watchlist([], flavor_name=fl)
    ```
  - In legacy unordered fallback (`order_ids` is `None`): if any `watchlist_*` ID is present in `enabled_ids`, render only those enabled `watchlist_*` items in canonical order; otherwise fall back to `items_by_id['watchlist']()` so existing unordered profiles behave identically.

#### [MODIFY] [database_sync.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/database_sync.py)
- Add non-destructive `_migrate_legacy_watchlist_menu()` helper invoked during version upgrade in `_check_first_time()` so existing upgrading profiles automatically expand legacy `'watchlist'` in `menu.mainmenu.order` and `menu.mainmenu.config` in-place once.

---

### Component 3: Strict `show.uncached` Gate & Expanded `SourceSelect` Filters

```mermaid
flowchart TD
    S["Scrapers + Cache"] --> W["_torrent_sources_worker()"]
    W -->|"show.uncached == false"| STRIP["uncached_list = []\n(even on cache hits)"]
    W -->|"show.uncached == true"| KEEP["cached + uncached"]
    STRIP & KEEP --> SS["SourceSelect.onInit()"]
    SS --> CFG{"source_select.filters.enabled?"}
    CFG -->|"false"| HIDE["Hide filter bar (id=200)\nDisplay Default: 'both' (Cached & Embeds)"]
    CFG -->|"true"| MODES["Build visible modes:\n1. both (if filter.both)\n2. both_uncached (if filter.both_uncached & show.uncached)\n3. cached (if filter.cached)\n4. uncached (if filter.uncached & show.uncached)\n5. embeds (if filter.embeds)"]
    MODES --> BAR["Render horizontal filter bar (id=200)\nActive highlight + live (N) counts"]
```

#### [MODIFY] [__init__.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/pages/__init__.py)
- In `_torrent_sources_worker()` (lines 441–454), enforce `show.uncached` even on `database.get()` scraper cache hits:
  ```python
  cached_list = all_sources.get('cached', [])
  uncached_list = all_sources.get('uncached', []) if control.getBool('show.uncached') else []
  ```
  This guarantees disabling `Settings → Scraping → Scrape Uncached Sources` immediately stops uncached sources from returning without waiting for the scraper cache TTL to expire.

#### [MODIFY] [source_select.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/source_select.py)
- Define the 5 canonical filter modes and button IDs:
  ```python
  _FILTER_MODES = (
      ('both', 201, 'source_select.filter.both', 'Both', 'View Both (Cached & Embeds)', False),
      ('both_uncached', 202, 'source_select.filter.both_uncached', 'Both + Uncached', 'View Both (Including Uncached)', True),
      ('cached', 203, 'source_select.filter.cached', 'Cached', 'View Cached', False),
      ('uncached', 204, 'source_select.filter.uncached', 'Uncached', 'View Uncached', True),
      ('embeds', 205, 'source_select.filter.embeds', 'Embeds', 'View Embeds', False),
  )
  ```
- Helper `_build_source_buckets()`:
  - Respects `allow_uncached = bool(control.getBool('show.uncached'))`.
  - Computes `effective = list(self.sources or [])` (stripping `s.get('cached') is False` defensively if `not allow_uncached`).
  - Buckets:
    - `'both'`: `[s for s in effective if s.get('cached') is not False]` *(Cached Torrents + Embeds + Direct/Cloud/Local/Hosters — excludes uncached!)*
    - `'both_uncached'`: `list(effective)` *(Cached + Uncached + Embeds + Direct/Cloud/Local/Hosters)*
    - `'cached'`: `[s for s in effective if s.get('cached') is True or s.get('type') in ('cloud', 'local', 'hoster')]`
    - `'uncached'`: `[s for s in effective if s.get('cached') is False]`
    - `'embeds'`: `[s for s in effective if s.get('type') in ('embed', 'direct')]`
- Helper `_get_enabled_view_modes(allow_uncached)`:
  - If `not control.getBool('source_select.filters.enabled', default=True)`: returns `[]` (filter bar hidden; active view defaults to `'both'`).
  - Otherwise collects each mode where `control.getBool(setting_id, default=True)` is `True` and `(not requires_uncached or allow_uncached)`.
- `onInit()`:
  - Selects initial `self.view_mode`: `'both'` if `'both'` is enabled (or filters are disabled / all unchecked); else first enabled mode in priority order `('both_uncached', 'cached', 'embeds', 'uncached')`.
  - Sets window properties for skin binding:
    - `filter.bar.visible`: `'true'` when `filters_enabled and len(enabled_modes) >= 1` else `''`
    - `filter.active`: `self.view_mode`
    - `filter.active_label`: `f"{full_label} ({len(items)})"` (for top status label)
    - For each mode: `filter.show.<mode>` (`'true'` or `''`) and `filter.label.<mode>` (`f"{short_label} ({len(buckets[mode])})"`).
  - Updates `self.showing_uncached = self.view_mode in ('both_uncached', 'uncached')`.
  - Keeps safe `try/except` update of legacy control `15` label if present in a custom skin.
- `onClick(controlId)`:
  - `controlId in (201, 202, 203, 204, 205)`: switches directly to the corresponding mode (if enabled), refreshes list & properties without breaking focus.
  - `controlId == 15`: backward-compatible cycle-next through `enabled_modes`.

#### [MODIFY] [source_select.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/skins/Default/1080i/source_select.xml) & [source_select_alt.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/skins/Default/1080i/source_select_alt.xml)
Apply identical layout updates to both skin XMLs (preserving `source_select_alt.xml`'s `<autoscroll>true</autoscroll>`):
1. Replace top-left single button `id="15"` (`top=85, left=80`) with a non-focusable active-filter status label (`left=80, top=95, width=410, height=40`) displaying `$INFO[Window().Property(filter.active_label)]` (no overlap with clearlogo `id="1001"` at `left=500..800`).
2. Adjust Sources List `id="1000"` height `920 → 840` (7 full `120px` rows cleanly, `top=150..990`) and scrollbar `id="17"` height `838 → 840`, updating list navigation to `<onup>200</onup>` and `<ondown>200</ondown>` (and scrollbar `<onup>1000</onup>` / `<ondown>200</ondown>`).
3. Add horizontal filter bar `<control type="grouplist" id="200">` directly **underneath** the sources list (`left=80, top=1005, width=1170, height=50`, `<orientation>horizontal</orientation>`, `<itemgap>10</itemgap>`, `<visible>!String.IsEmpty(Window().Property(filter.bar.visible))</visible>`, `<onup>1000</onup>`, `<ondown>1000</ondown>`), containing buttons `id="201"`..`"205"`:
   - Each button binds `<visible>!String.IsEmpty(Window().Property(filter.show.<mode>))</visible>` and `<label>$INFO[Window().Property(filter.label.<mode>)]</label>`, with active-state highlight (`CC00BFFF`) vs inactive (`AA2e2d32`) and bright focus state (`FF00BFFF` / `77d3d3d3`).

---

### Component 4: Unit Tests & Registry Parity

#### [MODIFY] [test_menu_order.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_menu_order.py)
- Update expected Home menu item count (`24` → `27`) and verify all 4 individual watchlist entries (`watchlist_anilist`, `watchlist_kitsu`, `watchlist_mal`, `watchlist_simkl`) with their icons (`anilist.png`, `kitsu.png`, `myanimelist.png`, `simkl.png`).
- Add tests covering:
  - Legacy `'watchlist'` in-place expansion in `load_menu_order()` (both when enabled and when explicitly hidden in a custom order).
  - Individual moving/hiding in `Main._collect_category_menu_items('main', ...)` (e.g., placing `watchlist_mal` below `search` while hiding `watchlist_anilist` even though both are signed in).
  - Unauthenticated watchlists rendering 0 Home items even when enabled in Menu Customization.
  - `SyncDatabase._migrate_legacy_watchlist_menu()` idempotency.

#### [NEW] [test_source_select_filters.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_source_select_filters.py)
- Comprehensive unit tests covering:
  - Default view (`both`) shows Cached Torrents + Embeds (+ Cloud/Local/Hoster) and **excludes** uncached torrents even when `show.uncached=True`.
  - All 5 filter modes (`both`, `both_uncached`, `cached`, `uncached`, `embeds`) via `onClick(201..205)` and legacy `onClick(15)` cycle.
  - `source_select.filters.enabled = False` hides filter bar (`filter.bar.visible == ''`) and displays default view.
  - Hiding specific groupings (`source_select.filter.embeds = False`, `source_select.filter.both = False` fallback to next enabled view, all unchecked safe fallback to `both`).
  - Strict `show.uncached = False` enforcement:
    - Both in `SourceSelect` (hides `both_uncached` and `uncached` buttons AND strips any `cached=False` items defensively).
    - And in `pages.Sources._torrent_sources_worker` (strips cached uncached items from `database.get()` cache hits when `show.uncached=False`).
  - Verified under `KodiProfile('22', strict_skin_controls=True)` against both `source_select.xml` and `source_select_alt.xml`.

#### [MODIFY] [test_all_settings_outcomes.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_all_settings_outcomes.py)
- Add the 6 new `source_select.filter*` setting IDs to `SORT_AND_FILTER_SETTING_IDS` (`48` → `54`), update total setting count assertion (`544` → `550`), and add behavioral outcome checks in `test_category_7_sort_and_filter_settings_outcomes()`.

---

## Verification Plan

### Automated Tests
Run from `/mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso`:
```bash
python3 -m pytest tests/unit/test_menu_order.py tests/unit/test_source_select_filters.py tests/unit/test_settings_schema_and_code_references.py tests/unit/test_all_settings_outcomes.py -v
python3 scripts/verify_all.py --fail-below 95
python3 scripts/e2e_v630_suite.py
```

### Manual Verification (after release on `10.13.0.16`)
1. Open **Settings → Menu Customization → Main Menu**: confirm **AniList Watchlist**, **Kitsu Watchlist**, **MyAnimeList Watchlist**, and **Simkl Watchlist** each appear with their own icons and can be moved/hidden independently on the Home screen.
2. Open **Settings → Sort & Filter → Scraper Results**:
   - Confirm toggling **Enable Scraper Result Filters** hides/shows the 5 sub-toggles and hides/shows the filter bar in Source Select.
   - Confirm disabling **Settings → Scraping → Scrape Uncached Sources** automatically hides the two uncached filter options in both Settings and Source Select and returns zero uncached sources.
3. Open **Source Select** on any episode: confirm **View Both (Cached & Embeds)** is active by default, switching tabs updates the list immediately with accurate counts, and hidden groupings collapse cleanly with no gaps.

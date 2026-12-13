# Implementation Plan: Meta API & Meta Episode API View Expansion, `By Year & Season` Promotion, and Search Menu Repair

## 1. Executive Summary & Live API Research Audit

Live HTTP/GraphQL probes were executed against every Meta API (`api.tenrai.org/v1` including full OpenAPI spec of 113 paths, `graphql.anilist.co` full schema introspection, `api.simkl.com`, `data.simkl.in/calendar/anime.json`, `api.ani.zip`, and `kitsu.io/api/edge`) alongside a codebase audit of `plugin.video.kanso` (`v1.3.6`).

> [!IMPORTANT]
> **Key Finding — Massive Untapped API Surface Already Available Zero-Auth:**
> Both primary Meta APIs (**Tenrai** powering `browser.api=kanso` and `mal`, and **AniList GraphQL** powering `browser.api=anilist`) already expose rich, unauthenticated filtering and sorting far beyond the current `Trending / Popular / Voted / Favourites / Top 100 / 19 Genres` views. Furthermore, `context.kanso` already ships **494 high-resolution anime studio logos** (`resources/images/studios/coloured/`) and `listitem_builder.py` already wires `setDuration()` — neither of which is currently utilized by discovery menus or episode indexers.

### 1.1 Meta API (`browser.api`) Capability Matrix — Current vs. Live-Verified Untapped

| Capability / Facet | Currently in Kanso? | Tenrai (`kanso` / `mal`) — Live Verified | AniList (`anilist`) — Live Verified | Offline `mappings.db` Fallback |
| :--- | :---: | :--- | :--- | :---: |
| **By Year & Season** | Offline-only, buried in Search | `/seasons` (103 yrs: 1917–2027), `/seasons/{year}/{season}`, `/anime?year=&season=` | `Page.media(seasonYear, season, sort, format_in)` | `get_mapping_years`, `browse_mappings_by_year_season` |
| **Top Currently Airing** | Partial (`airing_this_season`) | `/top/anime?filter=airing` (370 shows, ranked by score/pop) | `status: RELEASING, sort: SCORE_DESC` | `status = 'CURRENT'` |
| **Upcoming / Most Anticipated** | Partial (`airing_next_season`) | `/top/anime?filter=upcoming` (588 shows), `/seasons/upcoming` | `status: NOT_YET_RELEASED, sort: POPULARITY_DESC` | `status = 'NOT_YET_RELEASED'` |
| **Fastest Growing (7d)** | **Untapped** | `/anime?order_by=members_gained_7d&sort=desc` | `status: RELEASING, sort: TRENDING_DESC` | — |
| **Rising Scores (30d Movers)** | **Untapped** | `/anime?order_by=score_change_30d&min_members=5000` | `sort: [UPDATED_AT_DESC, SCORE_DESC]` | — |
| **Recently Aired Episodes** | **Untapped** | `/schedules?filter={weekday}` (by broadcast day) | `Page.airingSchedules(notYetAired:false, sort:TIME_DESC)` | Simkl `/anime/airing?date=today` |
| **Completed Binge Classics** | **Untapped** | `/anime?status=complete&min_score=8&order_by=score` (775 shows) | `status: FINISHED, averageScore_greater: 79, sort: SCORE_DESC` | `status='FINISHED' AND score>=8` |
| **Hidden Gems** | **Untapped** | `/anime?min_score=7.8&max_members=150000&order_by=score` | `averageScore_greater: 78, popularity_lesser: 80000` | `score >= 7.8` |
| **Short & Sweet (≤13 Eps)** | **Untapped** | `/anime?status=complete&max_episodes=13&min_score=7.5` | `status: FINISHED, episodes_lesser: 14, averageScore_greater: 75` | `anime_media_episodes <= 13` |
| **By Animation Studio** | **Untapped** | `/producers?order_by=favorites` + `/anime?producers={id}` | `Page.studios(sort: FAVOURITES_DESC)` + `Studio(id) { media }` | **494 local studio logos ready!** |
| **By Demographic (5)** | **Untapped** | `/genres/anime?filter=demographics` (Shounen/Seinen/Shoujo/Josei/Kids) | `tag_in: ["Shounen"|"Seinen"|"Shoujo"|"Josei"|"Kids"]` | — |
| **By Theme / Sub-Genre (52+)** | **Untapped** | `/genres/anime?filter=themes` (Isekai, Time Travel, Military, etc.) | `tag_in` / `tagCategory_in` (363 non-adult tags across 23 categories) | — |
| **By Source Material** | **Untapped** | `/anime?source=Original|Manga|Light novel|Visual novel|Game` | `source_in: [ORIGINAL|MANGA|LIGHT_NOVEL|VISUAL_NOVEL|VIDEO_GAME]` | — |
| **By Country / Origin** | **Untapped** | AniList bridge / `mappings.db` | `countryOfOrigin: JP | CN (Donghua) | KR (Aeni)` | Offline catalog |
| **English Dubbed Catalog** | **Untapped** | `/anime?voice_language=English&order_by=popularity` (4,648 shows) | Intersect with local `dub.json` / Tenrai fallback | Local `dub.json` |
| **Top Rated Episodes** | **Untapped** | `/top/episodes` (includes `entry.mal_id`, ep#, HD thumb, score, plot) | Tenrai fallback (returns playable `play/{mal_id}/{ep}`) | — |
| **Community Recommendations** | Per-show only | `/recommendations/anime` (global recent community recs) | `Page.recommendations(sort: RATING_DESC)` | — |
| **Surprise Me (Random)** | **Untapped** | `/random/anime` | Random page/offset from top-rated pool | `ORDER BY RANDOM()` |

> [!NOTE]
> Live scan confirmed Tenrai `/watch/episodes` returns `404 ROUTE_NOT_FOUND` (a Jikan-only endpoint not mirrored by Tenrai). All proposed views above use **live-verified `HTTP 200`** endpoints only. Also note that Studio IDs match on many studios (`Kyoto Animation=2`, `Madhouse=11`, `MAPPA=569`, `ufotable=43`, `Bones=4`, `Ghibli=21`) but diverge on others (`A-1 Pictures`: Tenrai `56` vs AniList `561`), so studio routes will always resolve IDs dynamically from the active provider's studio list.

### 1.2 Meta Episode API (`meta.api`) Audit — Live-Verified Gaps & Bugs

| Indexer (`resources/lib/indexers/`) | Live Fields Returned | Currently Used | Currently Ignored / Buggy |
| :--- | :--- | :--- | :--- |
| **`jikanmoe.py`** (Tenrai `/anime/{id}/episodes`) | `mal_id`, `title`, `aired`, `score` (**0–5 scale!**), `votes`, `duration` (**seconds**, e.g. `1559`), `filler` (bool), `recap` (bool), `synopsis`, `images.jpg.image_url` (Crunchyroll HD) | `title`, `aired`, `images`, raw `score` | **Bug:** `score` passed raw `4.28` instead of `8.56/10` (`* 2.0`)! **Missing:** `plot` hardcoded `'No plot available'` ignoring `synopsis`; `duration` ignored; native `filler`/`recap` booleans ignored; `votes` ignored. |
| **`anizip.py`** (`api.ani.zip/mappings`) | `seasonNumber`, `episodeNumber`, `absoluteEpisodeNumber`, `runtime` (**minutes**, e.g. `26`), `rating` (0–10, e.g. `8.13`), `overview`, `airDate`, `airDateUtc`, `image` (TVDB HD), `anidbEid`, `specialCount` + `S1..SN` | `title`, `overview`, `rating`, `airDate`, `image`, `anidbEid` | **Missing:** `runtime` (`* 60` sec) ignored; `S1..SN` specials dropped (`res.isdigit()`). |
| **`simkl.py`** (`api.simkl.com/anime/episodes`) | `episode`, `title`, `description`, `date`, `img`, `type` (`episode` vs `special`) | `title`, `description`, `date`, `img` | **Missing:** `type == 'special'` items dropped at `simkl.py:68`. |
| **`kitsu.py`** (`kitsu.io/api/edge`) | `canonicalTitle`, `number`, `relativeNumber`, `airdate`, `length` (**minutes**, e.g. `24`), `synopsis`, `thumbnail.original` | `title`, `synopsis`, `airdate`, `thumbnail` | **Missing:** `length` (`* 60` sec) ignored. |
| **`anidb.py`** (`api.anidb.net`) | `epno` (numeric + `S1`, `C1`, `T1`), `title`, `airdate`, `summary`, `rating`, `votes`, `length` (minutes) | `title`, `airdate`, `summary`, `rating`, `votes` | **Missing:** `<length>` (`* 60` sec) ignored; non-numeric specials (`S1..`) skipped. |
| **`kanso.py`** (Hybrid 5-provider parallel merge) | Merges AniDB + Simkl + Tenrai + AniZip + Kitsu | `title`, `plot`, `image`, `rating`, `aired` | **4 Bugs/Gaps:** (1) Tenrai `score` not scaled `×2`; (2) `images.jpg.image_url` omitted from image fallback; (3) Tenrai `filler`/`recap` & all `duration`/`runtime`/`length` ignored; (4) `base_ep_list` omits `anizip` & `kitsu` fallback (`kanso.py:473`), and AniDB fetch (`kanso.py:121-139`) bypasses `ANIDBAPI`'s 24h ban cooldown & atomic 4s slot claim! |
| **Untapped Tenrai Show Endpoints** | `/anime/{id}/themes` (OP/ED songs + artist + ep ranges), `/anime/{id}/characters`, `/anime/{id}/videos` | None | Ready for Context Menu / Show Hub (e.g. **View OP/ED Themes**). |

---

## 2. Proposed Architecture & Navigation Map

```mermaid
flowchart TD
    MM["Main Menu (Menu Customization)"] --> Search["Search (Fixed: 3 Options Only)"]
    MM --> BYS["By Year & Season (Promoted + Live API)"]
    MM --> Disc["Discover (New Hub)"]
    MM --> Existing["Existing Menus (Watchlists, Airing, Trending, Popular, Voted, Favourites, Top 100, Genres, Tools)"]

    Search --> SB["Search Both"]
    Search --> SM["Search Movies"]
    Search --> ST["Search TV"]

    BYS --> Decades["Recent Years (2027..2022) + Decades (2020s..Pre-1980)"]
    Decades --> YearHub["Year Hub: Sort & Format Pills + All / Winter / Spring / Summer / Fall"]
    YearHub --> LiveAPI["Live Meta API (Tenrai / AniList) with Offline mappings.db Fallback"]

    Disc --> Pulse["Live Pulse (Top Airing, Upcoming, Fastest Growing 7d, Rising Scores 30d, Recently Aired Eps, Weekly Schedule)"]
    Disc --> Curated["Curated Lists (Completed Classics 8+, Hidden Gems, Short & Sweet <=13 Eps, Award Winning, English Dubbed, Top Rated Episodes, Community Recs, Surprise Me)"]
    Disc --> Facets["Browse By... (Studio w/ 494 Logos, Demographic, Theme/Sub-Genre, Source Material, Country/Origin)"]
```

---

## 3. Detailed Component Design

### Component 1 — Fix Broken `Main Menu → Search` Submenu (Mandatory Bug Fix)

#### Root Cause Verified
In [Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py#L280-L285):
```python
def _search_menu():
    kinds = ('anime', 'movie', 'tv_show', 'tv_short', 'special', 'ova', 'ona', 'music')
    lids = range(30060, 30068)
    items = [(control.lang(lid), 'search_history_%s' % k, 'search.png', {}) for lid, k in zip(lids, kinds)]
    items.append((control.lang(30597), 'browse_year_season', 'genres_&_tags.png', {}))
    return items
```
Because `_search_menu()` indexed `#30060`–`#30067` dynamically with `range(30060, 30068)` instead of static IDs, an earlier settings/service rewrite inadvertently reused `#30061`–`#30067` in [strings.po](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/language/resource.language.en_gb/strings.po#L264-L295):
- `#30060` → `"Search Both"` *(intact)*
- `#30061` → `"Target RSS memory watermark on 32-bit Android ARM devices..."` *(orphaned `service.kanso` help text)*
- `#30062` / `#30063` → `debrid.quota_guard` label & tooltip *(actively referenced by [settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml#L2828) — **DO NOT modify**)*
- `#30064` / `#30065` → `debrid.lazy_cache_probe` label & tooltip *(actively referenced by [settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml#L2833) — **DO NOT modify**)*
- `#30066` / `#30067` → `"Auto-Calibrate Subtitle Bumper Offset"` label & tooltip *(orphaned `service.subtitles.kanso` text)*

#### Changes
1. **[Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py#L280-L285):** Replace `_search_menu()` with **strictly 3 explicit entries** (no `range()`, no `browse_year_season`):
   - `(control.lang(30060), 'search_history_anime', 'search.png', {})` → **Search Both**
   - `(control.lang(30494), 'search_history_movie', 'search.png', {})` → **Search Movies**
   - `(control.lang(30495), 'search_history_tv_show', 'search.png', {})` → **Search TV**
2. **[strings.po](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/language/resource.language.en_gb/strings.po):** Add `#30494` (`"Search Movies"`) and `#30495` (`"Search TV"`). Leave `#30062`–`#30065` untouched so `settings.xml` stays valid.
3. **[search.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/routes/search.py):** Keep all `search_history_{tv_short,special,ova,ona,music}` routes registered so category submenus (`Movies → Search`, `OVAs → Search`, etc.) continue working seamlessly.
4. **Tests:** Update [test_v642_hardening.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_v642_hardening.py#L257-L258) and [test_mapping_db_integration.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/test_mapping_db_integration.py#L758-L760) to assert `_search_menu()` returns strictly the 3 search routes with clean labels and `browse_year_season` lives in the Main Menu.

---

### Component 2 — Promote & Expand `By Year & Season` into Main Menu & Menu Customization

#### 2.1 Menu Placement & Customization
- Add **`browse_year_season`** (labeled **`By Year & Season`**, `#30496`, icon `airing_anime_calendar.png` or `genres_&_tags.png`, default enabled `True`) to:
  - [Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py#L256-L277) (`_main_menu()`, placed cleanly after `airing_next_season` or alongside `genres`).
  - [menu_order.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/menu_order.py#L20-L48) (`DEFAULT_MENU_ITEMS`, enabled by default — existing users with saved `menu.mainmenu.order` automatically inherit newly added default-enabled items via `load_menu_order()` append logic!).
  - [settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml) (`menu.mainmenu.order` & `menu.mainmenu.config` defaults and `<option>` list).
  - Optionally also expose `By Year & Season` inside format category menus (`_CATEGORY_ROWS` / `_SUBCAT_MAINMENU_ITEMS`) pre-scoped to that format (e.g., `Movies → By Year & Season` shows only movies by year!).

#### 2.2 Live Meta API Upgrade + Offline `mappings.db` Fallback
Replace the offline-only implementation in [search.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/routes/search.py#L197-L381) (moving year/season routes cleanly into a dedicated `resources/lib/routes/discover.py` while keeping `browse_year_season`, `browse_year/*`, and `browse_year_filter/*` backwards-compatible in [router.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/router.py#L54-L56)):

1. **Level 1 — Year & Decade Hub (`browse_year_season`):**
   - Quick-pick current/recent years at the top (e.g., `2027`, `2026`, `2025`, `2024`, `2023`, `2022`) followed by Decade folders (`2020s`, `2010s`, `2000s`, `1990s`, `1980s`, `Classic / Pre-1980`) so users don't have to scroll through 80+ flat year rows to reach 1998!
   - Backed by Tenrai `/seasons` (cached 24h; 103 years) on `kanso`/`mal`, dynamic year range on `anilist`, and instant offline `mappings.db` fallback (with title counts).
2. **Level 2 — Season Picker (`browse_year/<year>`):**
   - Top control pills (`SpecialSort=top`):
     - **`[Sort: Most Popular ▾]`** — cycles/picks via select dialog between `Most Popular`, `Top Rated`, `Trending`, `Most Favourited` (stored in query param `&sort=popular|score|trending|favourites`).
     - **`[Format: All Formats ▾]`** — filters to `All`, `TV`, `Movies`, `OVAs`, `ONAs`, `Specials`.
   - 5 clean rows: **`All <Year>`**, **`Winter <Year> (Jan–Mar)`**, **`Spring <Year> (Apr–Jun)`**, **`Summer <Year> (Jul–Sep)`**, **`Fall <Year> (Oct–Dec)`**.
3. **Level 3 — Live Paginated Results (`browse_year/<year>/<season>`):**
   - **Live Meta API Primary:**
     - `browser.api in ('kanso', 'mal')`: Uses Tenrai `/seasons/{year}/{season}` (or `/anime?start_date={year}-01-01&end_date={year}-12-31` / `year={year}` for `ALL`, applying `order_by=members|score|favorites` & `type={fmt}` & `sfw/rating_exclude`), rendered through `BROWSER.process_kanso_view()` / `process_mal_view()` for full AniList artwork, cast, ratings, and next-page prefetch!
     - `browser.api == 'anilist'`: Uses `AniListBrowser` GraphQL `Page.media(seasonYear: $year, season: $season, sort: $sort, format_in: $fmt)` (or `startDate_like: "YYYY%"` for `ALL`).
   - **Automatic Offline Fallback:** If the live API request fails or returns empty (e.g., offline mode or upstream outage), seamlessly falls back to `database.browse_mappings_by_year_season()` so browsing never breaks.

---

### Component 3 — New Meta API Discovery Views (`Discover` Hub)

To deliver rich discovery **without cluttering the Main Menu**, we introduce a single movable/hideable top-level **`Discover`** (`discover`, `#30497`) entry in `Main Menu` & `Menu Customization` (enabled by default), organized into **3 clean, scannable sub-categories** (or flattened cleanly into ~12 direct items — see Open Questions):

#### 3.1 Live Pulse & Airing Views
| View | Route | Tenrai (`kanso` / `mal`) Backend | AniList Backend |
| :--- | :--- | :--- | :--- |
| **Top Currently Airing** | `discover_airing_top` | `/top/anime?filter=airing` | `status: RELEASING, sort: SCORE_DESC` |
| **Upcoming / Most Anticipated** | `discover_upcoming` | `/top/anime?filter=upcoming` | `status: NOT_YET_RELEASED, sort: POPULARITY_DESC` |
| **Fastest Growing (7 Days)** | `discover_growing` | `/anime?order_by=members_gained_7d&sort=desc` | `status: RELEASING, sort: TRENDING_DESC` |
| **Rising Scores (30 Days)** | `discover_rising` | `/anime?order_by=score_change_30d&sort=desc&min_members=5000` | `sort: [UPDATED_AT_DESC, SCORE_DESC]` |
| **Recently Aired Episodes** | `discover_recent_episodes` | AniList `airingSchedules` / Simkl `/anime/airing?date=today` | `Page.airingSchedules(notYetAired:false, sort:TIME_DESC)` |
| **Weekly Schedule (Mon–Sun)** | `discover_schedule` | `/schedules?filter={monday..sunday}` | Simkl `calendar/anime.json` grouped by weekday |

#### 3.2 Curated Collections & Mood Lists
| View | Route | Tenrai (`kanso` / `mal`) Backend | AniList Backend |
| :--- | :--- | :--- | :--- |
| **Completed Classics (8.0+)** | `discover_completed_classics` | `/anime?status=complete&min_score=8&order_by=score&sort=desc` | `status: FINISHED, averageScore_greater: 79, sort: SCORE_DESC` |
| **Hidden Gems** | `discover_hidden_gems` | `/anime?min_score=7.8&max_members=150000&min_members=5000&order_by=score&sort=desc` | `averageScore_greater: 78, popularity_lesser: 80000, popularity_greater: 3000, sort: SCORE_DESC` |
| **Short & Sweet (≤13 Eps)** | `discover_short_binge` | `/anime?status=complete&max_episodes=13&min_episodes=4&min_score=7.5&order_by=score&sort=desc` | `status: FINISHED, episodes_lesser: 14, episodes_greater: 3, averageScore_greater: 75, sort: SCORE_DESC` |
| **Award Winning** | `discover_award_winning` | `/anime?genres=46&order_by=score&sort=desc` | Tenrai bridge / curated award tag |
| **English Dubbed Anime** | `discover_english_dub` | `/anime?voice_language=English&order_by=popularity&sort=asc` | Tenrai bridge / local `dub.json` intersection |
| **Top Rated Episodes** | `discover_top_episodes` | `/top/episodes` (playable `play/{mal_id}/{ep}` with show title, HD thumb, 0–10 rating & plot!) | Tenrai `/top/episodes` (universal across browser APIs) |
| **Community Recommendations** | `discover_community_recs` | `/recommendations/anime` | `Page.recommendations(sort: RATING_DESC)` |
| **Surprise Me (Random Anime)** | `discover_random` | `/random/anime` (respecting SFW setting) | Random pick from top-rated AniList catalog |

#### 3.3 Browse by Craft, Audience & Origin
| View | Route | Tenrai (`kanso` / `mal`) Backend | AniList Backend | Visual Polish |
| :--- | :--- | :--- | :--- | :--- |
| **By Studio** | `discover_studios` → `discover_studio/<id>` | `/producers?order_by=favorites&sort=desc` + `/anime?producers={id}&order_by=score&sort=desc` + `[Search Studio]` | `Page.studios(sort: FAVOURITES_DESC)` (filtered `isAnimationStudio=true`) + `Studio(id) { media(isMain:true, sort:SCORE_DESC) }` | Automatically attaches each studio's HD logo via existing `listitem_builder.get_studio_logo_path()` (**494 logos already bundled!**) |
| **By Demographic** | `discover_demographics` → `discover_demographic/<slug>` | 5 Demographics: Shounen (`27`), Seinen (`42`), Shoujo (`25`), Josei (`43`), Kids (`15`) via `/anime?genres={id}` | `tag_in: ["Shounen"|"Seinen"|"Shoujo"|"Josei"|"Kids"]` | Clean 5-row menu with sort toggle |
| **By Theme / Sub-Genre** | `discover_themes` → `discover_theme/<slug>` | Top curated themes (Isekai `62`, Time Travel `78`, Military `38`, Historical `13`, Detective `39`, School `23`, Gore `58`, Cyberpunk/Space `29`, Martial Arts `17`, Mythology `6`, Survival `76`, Video Game `79`, CGDCT `52`, Music/Idol `60`) + **`Browse All 52 Themes`** | Mapped to exact AniList `tag_in` names + **`Browse All Tag Categories`** | Solves #1 genre gap (e.g., Isekai & Time Travel aren't in the 19 genres!) |
| **By Source Material** | `discover_sources` → `discover_source/<slug>` | 6 Sources: Original Anime (`Original`), Manga (`Manga`), Light Novel (`Light novel`), Visual Novel (`Visual novel`), Video Game (`Game`), Web Novel (`Web novel`) | `source_in: [ORIGINAL, MANGA, LIGHT_NOVEL, VISUAL_NOVEL, VIDEO_GAME, WEB_NOVEL]` | 100% parity on both APIs |
| **By Country / Origin** | `discover_origins` → `discover_origin/<code>` | AniList GraphQL bridge (`JP` Japanese Anime, `CN` Chinese Donghua, `KR` Korean Aeni) | Native `countryOfOrigin: JP | CN | KR` | Cleanly exposes Donghua & Aeni catalogs |

---

### Component 4 — Meta Episode API (`meta.api`) & Show Detail Upgrades

#### 4.1 Core Episode Metadata Quality Fixes (Applies Automatically to Existing Views — Zero UI Clutter)
1. **Fix Tenrai 0–5 Episode Score Scaling Bug (`jikanmoe.py` & `kanso.py`):**
   - Tenrai returns episode `score` on a `0.0–5.0` scale (e.g. `4.28`, `4.90`), whereas Kodi `setRating()` expects `0.0–10.0`.
   - Normalize `score = round(raw_score * 2.0, 2)` when `0 < raw_score <= 5.0`, and pass `votes` (`int(res.get('votes') or 0)`) into `info['rating'] = {'score': score, 'votes': votes}`.
2. **Wire Episode Runtime (`info['duration']`) Across All 6 Indexers:**
   - [listitem_builder.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/listitem_builder.py#L240-L244) already invokes `vinfo.setDuration(int(duration))` in **seconds**.
   - Populate `info['duration']` cleanly in each indexer:
     - `jikanmoe.py`: `int(res['duration'])` *(Tenrai returns exact seconds, e.g. `1559`)*
     - `anizip.py`: `int(res['runtime']) * 60` *(AniZip returns minutes, e.g. `26` → `1560`)*
     - `kitsu.py`: `int(res['attributes']['length']) * 60` *(Kitsu returns minutes, e.g. `24` → `1440`)*
     - `anidb.py`: parse `<length>` XML element `* 60` *(minutes → seconds)*
     - `kanso.py`: fallback chain `jikan.duration` → `anizip.runtime * 60` → `kitsu.length * 60` → `anidb.length * 60`.
3. **Unlock Tenrai Episode `synopsis`, HD Thumbnails, and Native `filler`/`recap` Fallback:**
   - [jikanmoe.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/jikanmoe.py#L125): Replace hardcoded `'plot': 'No plot available'` with `res.get('synopsis') or 'No plot available'`.
   - [kanso.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/kanso.py#L336-L341): Insert Tenrai's Crunchyroll HD episode screencap (`jikan_meta.get('images', {}).get('jpg', {}).get('image_url')`) into the image fallback chain (`simkl → anizip → jikan → kitsu → poster`).
   - Both `jikanmoe.py` & `kanso.py`: When `indexers.lookup_filler_tag(filler_data, episode)` is empty, fall back to Tenrai's native `recap` (`'Recap'`) / `filler` (`'Filler'`) booleans so Kanso's `[FILLER]` / `[RECAP]` badges work even for shows missing from offline `filler_ranges` / AnimeFillerList!
4. **Harden `KansoAPI` Hybrid Fallback & AniDB Cooldown (`indexers/kanso.py`):**
   - Extend [kanso.py:473](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/kanso.py#L473) `base_ep_list` fallback chain to: `anidb → simkl → jikan → anizip → kitsu` (with a lightweight normalizer for AniZip/Kitsu keys so episodes still load if AniDB, Simkl, and Tenrai all hiccup).
   - Delegate `kanso.py`'s AniDB XML request ([kanso.py:121-139](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/kanso.py#L121-L139)) to `ANIDBAPI().get_anime(anidb_id, max_wait=8)` so `KansoAPI` respects the 24h `anidb_banned` cooldown and atomic 4-second slot claim instead of risking IP bans.

#### 4.2 Optional New Episode & Show Detail Features
1. **Optional `Specials & OVAs` Folder inside Show Episode Lists** (opt-in setting `interface.episodes.show_specials`, default `true` or `false` — see Open Questions):
   - When Simkl (`type == 'special'`) or AniZip (`S1..SN` with `specialCount > 0`) has specials for a show, append a clean `[Specials & Extras (N)]` folder at the bottom of the show's episode list (`show_specials/<mal_id>`) without disrupting regular `1..N` episode numbering or watchlist progress.
2. **OP / ED Theme Songs Viewer (`anime_themes/<mal_id>`):**
   - Fetches Tenrai `/anime/{mal_id}/themes` (cached 7 days) and displays Opening & Ending songs, artists, and episode spans cleanly in a Kodi `textviewer_dialog` (accessible via show context menu / details).

---

## 4. Planned File Changes & String ID Allocation

### 4.1 Verified Free String ID Budget (`30000`–`30999` Only)
121 free IDs verified in [strings.po](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/language/resource.language.en_gb/strings.po). Proposed clean allocations (strictly within Kodi's `#30000`–`#30999` addon range, zero conflict with `#30062`–`#30065`):
- **`#30494`–`#30497` (4 IDs):** `Search Movies`, `Search TV`, `By Year & Season`, `Discover`
- **`#30779`–`#30787` (9 IDs):** Live Pulse & Schedule view labels (`Top Currently Airing`, `Upcoming & Anticipated`, `Fastest Growing (7 Days)`, `Rising Scores (30 Days)`, `Recently Aired Episodes`, `Weekly Broadcast Schedule`, `Live Pulse`, `Curated Collections`, `Browse By...`)
- **`#30811`–`#30820` (10 IDs):** Curated & Facet labels (`Completed Classics (8.0+)`, `Hidden Gems`, `Short & Sweet (<=13 Eps)`, `Award Winning`, `English Dubbed`, `Top Rated Episodes`, `Community Recommendations`, `Surprise Me (Random)`, `By Studio`, `By Demographic`)
- **`#30948`–`#30958` (11 IDs):** Remaining Facet/Season/Episode labels (`By Theme / Sub-Genre`, `By Source Material`, `By Country / Origin`, `Browse All Themes`, `Search Studio`, `Specials & Extras`, `Opening & Ending Themes`, `Show Specials & Extras Folder`, tooltip, etc.)

### 4.2 Files to Create / Modify (Scoped Strictly to `plugin.video.kanso`)
| File | Planned Changes |
| :--- | :--- |
| [resources/lib/Main.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/Main.py) | Fix `_search_menu()` to 3 items; add `browse_year_season` and `discover` to `_main_menu()` (and optionally `_CATEGORY_ROWS`). |
| [resources/lib/windows/menu_order.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/windows/menu_order.py) | Add `browse_year_season` & `discover` to `DEFAULT_MENU_ITEMS` (and optionally `_SUBCAT_MAINMENU_ITEMS`) so users can reorder/hide them in `Settings → Menu Customization`. |
| [resources/lib/routes/discover.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/routes/discover.py) *(NEW)* | Dedicated lazy-loaded route module for upgraded `By Year & Season` (decades, sort/format pills, live API + offline fallback), `Discover` hub & sub-views, `By Studio` (with HD studio logos), `Top Rated Episodes`, `Recently Aired Episodes`, `Specials & Extras`, and `OP/ED Themes`. |
| [resources/lib/routes/search.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/routes/search.py) | Remove `browse_year_season` handlers (moved to `discover.py`, preserving exact route paths) and keep search history routes intact. |
| [resources/lib/ui/router.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/ui/router.py) | Register `discover*`, `browse_year*`, `show_specials`, `anime_themes` in `_EXACT_ROUTE_MODULE_MAP` / `_PREFIX_ROUTE_MODULE_RULES` for O(1) lazy loading. |
| [resources/lib/MalBrowser.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/MalBrowser.py), [resources/lib/KansoBrowser.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/KansoBrowser.py), [resources/lib/AniListBrowser.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/AniListBrowser.py) | Add parameterized discovery query methods (`get_year_season`, `get_seasons_list`, `get_discover_list`, `get_studios`, `get_by_studio`, `get_recently_aired_episodes`, `get_top_episodes`, `get_community_recommendations`, `get_random_anime`, `get_anime_themes`) with unified caching and pagination. |
| [resources/lib/indexers/jikanmoe.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/jikanmoe.py), [kanso.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/kanso.py), [anizip.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/anizip.py), [kitsu.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/kitsu.py), [anidb.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/anidb.py), [simkl.py](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/lib/indexers/simkl.py) | Scale Tenrai episode scores `×2.0` + votes; populate `duration` (seconds) across all 6 indexers; unlock Tenrai `synopsis`, HD thumbnails, and native `filler`/`recap` fallback; harden `KansoAPI` base-list fallback & AniDB ban cooldown; expose specials helper for Simkl/AniZip. |
| [resources/settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/settings.xml) & [strings.po](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/resources/language/resource.language.en_gb/strings.po) | Sync `menu.mainmenu.order` / `menu.mainmenu.config` options & defaults, add optional `interface.episodes.show_specials` setting (with `>= 25`-char tooltip), and add verified free string IDs (`30000`–`30999`). |
| [tests/unit/](file:///mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso/tests/unit/) | Update `test_v642_hardening.py`, `test_mapping_db_integration.py`, `test_menu_order.py`, `test_settings_schema_and_code_references.py`, `test_all_settings_outcomes.py`, and add a new comprehensive `test_meta_discover_and_episodes.py` covering all new views, Search 3-option invariant, live+offline `By Year & Season`, and all 6 episode indexer enhancements. |

---

## 5. Verification Plan

1. **Full Unit & Integrity Suite:** Run `python3 tests/verify_all.py --fail-below 95` inside `plugin.video.kanso` verifying AST integrity (`test_ast_integrity.py` — zero unsafe `.get()` defaults!), settings schema & string-ID range checks (`30000`–`30999`), all-settings outcome counts, and `>= 95%` function coverage (targeting `99.8%+`).
2. **E2E Suite:** Run `python3 tests/e2e_v630_suite.py` (`140/140` passing).
3. **Targeted New Tests:**
   - Assert `Main.get_menu_items('search')` returns strictly 3 entries (`Search Both`, `Search Movies`, `Search TV`) with non-corrupted labels and no `browse_year_season`.
   - Assert `browse_year_season` and `discover` appear in `DEFAULT_MENU_ITEMS`, `MenuOrderDialog`, and `settings.xml`, and survive legacy menu-order upgrades.
   - Mock & verify `By Year & Season` on Tenrai, AniList, AND offline `mappings.db` fallback, including Decade grouping, Sort switcher, and Format filter.
   - Verify every new `Discover` view across `browser.api = kanso`, `mal`, and `anilist` (including `By Studio` logo resolution via `get_studio_logo_path()`).
   - Verify Episode API fixes: Tenrai `4.28` → `8.56` rating scaling, `duration` seconds conversion across Tenrai/AniZip/Kitsu/AniDB/Kanso, Tenrai `synopsis` + HD thumb + native `filler`/`recap` fallback, `KansoAPI` `anizip`/`kitsu` fallback & `ANIDBAPI` ban guard, and optional Specials folder.

---

## 6. Open Design Decisions (Please Confirm Before Implementation)

1. **Menu Layout for New Discovery Views:**
   - **Option A (Recommended — Clean & Uncluttered):** Add **`By Year & Season`** AND a single **`Discover`** hub to the Main Menu (both toggleable/movable in `Settings → Menu Customization`), with `Discover` housing the 3 sub-groups (*Live Pulse*, *Curated Collections*, *Browse By Studio / Demographic / Theme / Source / Origin*).
   - **Option B (Flat `Discover` Submenu):** Same 2 top-level additions (`By Year & Season` + `Discover`), but clicking `Discover` lists all ~14 discovery views directly in one flat folder (1 fewer click, slightly longer list).
   - **Option C (Individual Top-Level Shortcuts):** Expose top favorites like `By Year & Season`, `By Studio`, `Upcoming`, and `Completed Classics` as separate individual items directly in Main Menu / Menu Customization (default hidden or shown as desired).
2. **Scope / Phasing:**
   - **Full Implementation (Recommended):** Implement all 4 components in one cohesive release (`Search fix` + `By Year & Season live upgrade` + `Discover hub` + `Meta Episode API fixes & Specials/Themes`).
   - **Staged:** Phase 1 = Search fix + `By Year & Season` + Meta Episode API fixes; Phase 2 = `Discover` hub & new views.
3. **`By Year & Season` in Format Category Submenus (`Movies`, `TV Shows`, `OVAs`, etc.):**
   - Should we also add `By Year & Season` inside the format sub-menus (e.g. `Movies → By Year & Season` pre-filtered to Movies), or keep it on the Main Menu only (since it already has an inline `[Format: All ▾]` filter pill)?
4. **Episode `Specials & Extras` Folder (`Season 0`):**
   - Include as an opt-in setting under `Settings → Interface → Episodes` (enabled by default vs. disabled by default), or skip Specials for now and ship only the core metadata fixes (`duration`, 0–10 rating scaling, `synopsis`, HD thumbs, native `filler`/`recap`, `KansoAPI` hardening) + OP/ED Themes?

# Implementation Plan: `metadata.anime.kanso` Official-Structure Rewrite & Renamer Removal

## Goal Description
Rewrite and clean up `Kanso-Project/metadata.anime.kanso` so its layout, Kodi scraper contract, settings schema, and `InfoTagVideo` metadata builder mirror Team Kodi's official Python metadata providers ([metadata.themoviedb.org.python](file:///mnt/nfsroot/usbdataroot/sharedroot/projects/Github/metadata.providers/metadata.themoviedb.org.python) and [metadata.tvshows.themoviedb.org.python](file:///mnt/nfsroot/usbdataroot/sharedroot/projects/Github/metadata.providers/metadata.tvshows.themoviedb.org.python)), while removing the standalone file-renaming / context-menu feature and powering the scraper with Kanso's anime resources (`database.anime.kanso`, AniList, AniZip, Jikan, Kitsu, Simkl, TVDB, TMDb, Fanart.tv, and AnimeFillerList).

---

## Key Gaps Identified vs. Official Kodi Metadata Providers

| Area | Official Kodi Providers (`TMDB Movies` / `TMDB TV`) | Current `metadata.anime.kanso` (`v1.0.1`) | Planned Rewrite (`v2.0.0`) |
|---|---|---|---|
| **Entrypoints & Layout** | `python/scraper.py` + `python/lib/...` or `main.py` + `libs/...`; `resources/icon.png` | Root `scraper.py`, `scraper_movies.py`, `context_main.py`, `kanso_renamer.py`, `debug_kodi.py`, `resources/lib/` | `python/scraper_tvshows.py`, `python/scraper_movies.py`, `python/lib/kanso_scraper/`, `resources/icon.png`; delete renamer & debug scripts |
| **`addon.xml`** | Declares `<import addon="xbmc.metadata" version="2.1.0"/>`, `cachepersistence="00:15"`, `<reuselanguageinvoker>true</reuselanguageinvoker>` | Missing `xbmc.metadata` import, missing `cachepersistence`, missing `reuselanguageinvoker`, has `kodi.context.item` renamer | Add `xbmc.metadata` 2.1.0, `cachepersistence="00:15"`, `reuselanguageinvoker=true`; remove `kodi.context.item` |
| **Kodi Actions** | `find` (title + **year**), `NfoUrl` (TMDB/TVDB/IMDb regexes), `getdetails` (`url` **or** `uniqueIDs` JSON + `pathSettings`), `getepisodelist` (JSON `episodeguide` + legacy URL), `getepisodedetails`, `getartwork` | Ignores `year` in `find`, ignores `uniqueIDs` in `getdetails`, ignores `pathSettings`, NFO only checks MAL/AniList | Full parity with official actions: `year`-aware `find`, multi-provider `NfoUrl`, `uniqueIDs` + `pathSettings` in `getdetails` & `getepisodelist` |
| **Metadata API** | Pure Kodi 21/22 `InfoTagVideo` (`vtag.setTitle`, `setUniqueID`, `setRating`, `setCast`, `addAvailableArtwork`, `addSeason`, `setEpisodeGuide(json)`) | Calls deprecated `liz.setInfo('video', ...)` + `liz.setUniqueIDs()` + `liz.addAvailableArtwork()` *and* duplicates everything in `vtag` | Pure `InfoTagVideo` via single shared `data_utils.py` (no duplicated TV/Movie tag logic, zero deprecated `setInfo` warnings) |
| **Settings & L10n** | `<settings version="1">` XML + `resources/language/resource.language.en_gb/strings.po` | Legacy Kodi `<settings>` (`labelenum`, `lsep`, `bool`, `text`) with hardcoded English strings + Renamer tab | Modern `<settings version="1">` XML + `strings.po` (`#30000+`), zero Renamer settings |

---

## Open Questions

> [!IMPORTANT]
> Please confirm these 2 design choices before implementation:
> 1. **Single dual-scraper addon vs. splitting into two addons:** Currently `metadata.anime.kanso` declares both `xbmc.metadata.scraper.tvshows` and `xbmc.metadata.scraper.movies` in one `addon.xml`. Keeping **both** extensions in `metadata.anime.kanso` (with separate `python/scraper_tvshows.py` & `python/scraper_movies.py` sharing `python/lib/kanso_scraper/`) is recommended so existing users don't need to install a second addon. Confirm you want to keep both in `metadata.anime.kanso`?
> 2. **Version & Channel:** Because removing the renamer + `resources/lib/` -> `python/lib/kanso_scraper/` + `<settings version="1">` is a structural rewrite, should we bump `metadata.anime.kanso` to **`2.0.0`** (and keep it on `omega/` for now, or also promote to `piers/` once verified)?

---

## Proposed Changes

### 1. Addon Manifest, Settings & Localization

#### [MODIFY] [addon.xml](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/addon.xml)
- Bump version to `2.0.0`.
- Add `<import addon="xbmc.metadata" version="2.1.0"/>` alongside `xbmc.python` `3.0.1`.
- Point `xbmc.metadata.scraper.tvshows` to `python/scraper_tvshows.py` with `cachepersistence="00:15"`.
- Point `xbmc.metadata.scraper.movies` to `python/scraper_movies.py`.
- Remove `<extension point="kodi.context.item">` (renamer context menu).
- Add `<reuselanguageinvoker>true</reuselanguageinvoker>` and `<icon>resources/icon.png</icon>` under `<extension point="xbmc.addon.metadata">`.
- Update `<summary>` / `<description>` to reflect pure anime metadata scraping (no filename renamer).

#### [MODIFY] [resources/settings.xml](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/resources/settings.xml)
- Migrate to `<settings version="1">` with `<section id="metadata.anime.kanso">`:
  - `general` (Preferred Title Language, Filler tagging, Trailers, Cast, Year-aware search)
  - `database` (Auto-update `mappings.db`, interval days, manual update action)
  - `providers` (AniZip, Jikan, Kitsu, Simkl, TVDB toggles)
  - `ratings` (Primary rating source: AniList / MAL / TMDb / Simkl + individual `*anyway` toggles, matching official `metadata.tvshows.themoviedb.org.python`)
  - `artwork` (Posters, Banners, Fanart, Fanart.tv enable + client key, Clearlogos, Clearart, Max artwork limit)
  - `accounts` (Simkl, TVDB, TMDb API keys)
  - `advanced` (Verbose debug logging, Fast matching, Backup/Restore settings)
- Remove the `Renamer` category completely.

#### [NEW] [resources/language/resource.language.en_gb/strings.po](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/resources/language/resource.language.en_gb/strings.po)
- Add standard Kodi `.po` string IDs (`#30000`–`#30599`) referenced by `<settings version="1">`.

#### [MOVE] `icon.png` -> `resources/icon.png`

---

### 2. Remove Renamer & Legacy Root Scripts

#### [DELETE] [kanso_renamer.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/kanso_renamer.py)
#### [DELETE] [context_main.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/context_main.py)
#### [DELETE] [debug_kodi.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/debug_kodi.py)
#### [DELETE] [scraper.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/scraper.py)
#### [DELETE] [scraper_movies.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/scraper_movies.py)

---

### 3. Official-Pattern `python/` & `python/lib/kanso_scraper/` Package

```
metadata.anime.kanso/
├── addon.xml
├── changelog.txt / CHANGELOG.md / LICENSE / README.md
├── python/
│   ├── scraper_tvshows.py          # xbmc.metadata.scraper.tvshows entrypoint
│   ├── scraper_movies.py           # xbmc.metadata.scraper.movies entrypoint
│   └── lib/
│       └── kanso_scraper/
│           ├── __init__.py
│           ├── actions.py          # Shared router + find/nfourl/getdetails/getepisodelist/getepisodedetails/getartwork
│           ├── config.py           # PathSpecificSettings + typed settings reader
│           ├── data_utils.py       # Pure InfoTagVideo builder (shows, movies, episodes, artwork, ratings, cast)
│           ├── tvshows.py          # TV show search, details, episode list, episode details, artwork
│           ├── movies.py           # Movie search & details
│           ├── nfo.py              # Multi-provider NFO parser (MAL, AniList, TMDb, TVDB, IMDb, XML uniqueid)
│           ├── metadata_engine.py  # Parallel episode indexer (AniZip, Jikan, Kitsu, Simkl, TVDB, AnimeFillerList)
│           ├── db_connector.py     # Shared mappings.db + anime_metadata.db reader + AniZip fallback
│           ├── updater.py          # SHA-256 verified .xz updater for database.anime.kanso
│           ├── cache.py            # SQLite episode/API cache (replaces database.py + database_sync.py)
│           ├── debugger.py         # Safe exception logger context manager
│           ├── utils.py            # Logging + helpers
│           └── providers/          # anilist.py, anizip.py, anime_filler.py, fanart.py, jikan.py, kitsu.py, simkl.py, tmdb.py, tvdb.py
├── resources/
│   ├── icon.png
│   ├── settings.xml                # <settings version="1">
│   └── language/resource.language.en_gb/strings.po
└── tests/
    └── test_addon_integrity.py
```

Key improvements in `python/lib/kanso_scraper/`:
- **Clean `actions.py` + `config.py`:** Parses `pathSettings` JSON into `PathSpecificSettings` (falling back to `xbmcaddon.Addon()`), handles `uniqueIDs` JSON in `getdetails` and `getepisodelist` (including `episodeguide` JSON), and passes `year` into `find`.
- **Single `data_utils.py` `InfoTagVideo` builder:** Replaces the duplicated `setInfo` + `getVideoInfoTag()` blocks across `actions.py` and `movies.py` with clean `InfoTagVideo` helpers (`add_show_info`, `add_movie_info`, `add_episode_info`, `add_artworks`, `set_ratings`, `set_unique_ids`).
- **Offline `anime_metadata.db` fallback:** When shared `plugin.video.kanso/anime_metadata.db` is present on disk, `db_connector.py` can also supply `synopsis`, `title_native`, `age_rating`, `trailer_yt_id`, and `dub_status` if live AniList is unreachable.
- **Remove legacy `resources/lib/`** after migrating all modules into `python/lib/kanso_scraper/`.

---

### 4. Tests & Documentation

#### [MODIFY] [tests/test_addon_integrity.py](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/tests/test_addon_integrity.py)
- Update entrypoint, `addon.xml` (`xbmc.metadata` 2.1.0, `reuselanguageinvoker`, no `kodi.context.item`, no `kanso_renamer.py`), `<settings version="1">` + `strings.po` validation.
- Add tests for `PathSpecificSettings`, `uniqueIDs` `getdetails`/`getepisodelist` JSON parsing, multi-provider `nfo.py` parsing, `data_utils.py` `InfoTagVideo` calls, and `db_connector.py` + `updater.py`.

#### [MODIFY] [README.md](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/README.md) & [docs/README.md](file:///mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso/docs/README.md)
- Remove renamer documentation; document the new official-pattern architecture and settings.

---

## Verification Plan

### Automated Tests
```bash
cd /mnt/sharedroot/projects/Kanso-Project/metadata.anime.kanso
ruff check --select=E9,F63,F7,F82 .
python3 -m compileall -q .
python3 -W default -m unittest discover -s tests -p "test_*.py" -v
```
Also run `kodi-addon-checker` (if installed) and `development.kanso/scripts/verify_kanso_ecosystem.py` to confirm zero packaging or ecosystem regressions.

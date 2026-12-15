# Implementation Plan: `metadata.anime.kanso` Rework for Mixed Media Folders & Release Naming

## 1. Architectural Answer: Single Provider vs. Separate Folders

- **You do NOT need two separate information provider addons.** `metadata.anime.kanso` already registers both `xbmc.metadata.scraper.tvshows` and `xbmc.metadata.scraper.movies` cleanly in one addon.
- **Why Kodi misclassified items in `/mnt/nfsroot/sharedroot/media/anime/`**:
  1. **Dotted/underscored & scene-tagged folder names** (e.g., `Black.Clover`, `Hunter.x.Hunter_(2011)`, `Mushoku Tensei S01+SP 1080p Dual Audio BDRip 10 bits DDP x265-EMBER`) were passed raw to AniList search, returning 0 matches or wrong matches.
  2. **Lack of TV-vs-Movie gating in `find`**: When Kodi's **Movies** scan walked `/media/anime/`, it passed TV folders/files (like `... S01+SP ...` or `Season 1`) into `find(media_type='movie')`. If AniList returned any movie spinoff/compilation with a similar name, Kodi imported TV episodes as movies. Conversely, when Kodi's **TV** scan saw movie folders at the root (`Steins;Gate - Load Region of Déjà Vu (2013)`), it tried to match them as TV shows.
  3. **Structural subfolder names** (`OVAs`, `Season 1`) were sent to `find` and searched literally.
- **One Kodi Limitation to Note**:
  - Kodi's `CVideoInfoScanner` only passes `title` and `year` to `find` — **not** the full filesystem path.
  - Therefore, `metadata.anime.kanso` can reliably block any folder/file whose `title` contains TV/season/episode markers (`S01`, `Season 1`, `S01E01`, `OVA`, etc.) from being scraped as a Movie, and block `MOVIE`-only titles from being scraped as TV shows.
  - *Only* if a Movie scan walks into a TV subfolder whose individual video filenames contain **no** `SxxExx` / `Season` / `Episode` tokens (e.g. `01 - Pilot.mkv`), Kodi won't give the scraper any TV signal in `title`. (If all your episode files have `SxxExx` or show+episode naming, Kodi's Movie scanner can be filtered cleanly in `find`.)

---

## 2. Proposed Changes

### A. Title Cleaner & Media-Type Classifier (`python/lib/kanso_scraper/title_cleaner.py`)
Create a dedicated, unit-tested module `title_cleaner.py`:
1. **`clean_search_title(raw_title, year=None)`**:
   - Replace `.` and `_` with spaces (preserving decimal numbers/abbreviations sensibly, e.g., `Steins;Gate` / `23β`).
   - Extract `(YYYY)` or standalone 4-digit year (`19xx`/`20xx`) if `year` wasn't passed by Kodi.
   - Strip scene/release tags: resolutions (`1080p`, `720p`, `2160p`, `4K`), codecs (`x265`, `x264`, `HEVC`, `10 bits`, `10bit`, `AAC`, `DDP`, `DD+`, `FLAC`), sources (`BDRip`, `WEBRip`, `WEB-DL`, `BluRay`), audio (`Dual Audio`, `Multi-Audio`), release groups (`-EMBER`, `-SubsPlease`, etc.), and CRC32 hashes (`[3B59B610]`).
   - Strip season/part markers (`S01+SP`, `S01P01`, `S01`, `Season 1`, `Seasons 1-4 + Extras`) from the search query while recording that they were present!
2. **`detect_media_hints(raw_title)`**:
   - Detect structural/ignored folder names (`Season \d+`, `OVAs?`, `Specials?`, `Extras?`, `Movies?`) -> `is_ignored = True`.
   - Detect TV/episode indicators (`S\d{1,2}`, `S\d{1,2}E\d{1,3}`, `Season \d+`, `Episode \d+`, `OVA`, `ONA`, `Special`, `Extras`) -> `has_tv_markers = True`.
   - Detect explicit movie indicators (`The Movie`, `Movie \d+`, `\bMovie\b`) -> `has_movie_markers = True`.

### B. Strict `find` Filtering & Local `mappings.db` Pre-Search (`actions.py` + `db_connector.py`)
1. **In `find_media(handle, title, year, media_type, settings)`**:
   - Run `detect_media_hints(title)`:
     - If `is_ignored` (`OVAs`, `Season 1`, `Extras`, etc.) -> return empty directory immediately.
     - If `media_type == 'movie'` and `has_tv_markers` -> return empty directory immediately (prevents `S01` / `Season 1` / `S01E01` / `OVA` items from ever being imported as Movies).
     - If `media_type == 'tvshow'` and `has_movie_markers` -> return empty directory immediately.
   - Clean title via `clean_search_title(title, year)`.
   - **Query AniList with strict format filtering** (`TV_FORMATS` vs `MOVIE_FORMATS`) **AND** check local `mappings.db` (`anime` table title/alias match) as a fast fallback/cross-check.
   - **Similarity Gate for Movie `find` (and strict matching for TV `find`)**:
     - Score candidate titles (`english`, `romaji`, `native`) against the cleaned query using normalized token/SequenceMatcher similarity.
     - For `movie`, require similarity `>= 0.75` (so a TV show title doesn't accidentally match a loosely named compilation movie!).
     - Only emit results that pass the similarity & format gates.

### C. Verification Suite (`tests/test_title_cleaner_and_filtering.py`)
Test against all real folder names and sample files from `/mnt/nfsroot/sharedroot/media/anime/`:
- `Black.Clover`, `Hunter.x.Hunter_(2011)`, `Code.Geass-Hangyaku.no.Lelouch-Lelouch.of.the.Rebellion`
- `Mushoku Tensei S01+SP 1080p Dual Audio BDRip 10 bits DDP x265-EMBER` (accepted by TV `find` as `Mushoku Tensei`, **rejected** by Movie `find`)
- `Nukitashi the Animation S01 1080p WEBRip AAC x265-EMBER` (accepted by TV `find`, **rejected** by Movie `find`)
- `Steins;Gate - Load Region of Déjà Vu (2013)` (accepted by Movie `find`, **rejected** by TV `find`)
- `OVAs`, `Season 1`, `Black Clover S1` (**rejected** by both)

---

## 3. Verification Plan
1. `ruff check --select=E9,F63,F7,F82 .`
2. `python3 -m compileall -q .`
3. `python3 -W error::ResourceWarning -m unittest discover -s tests -p "test_*.py" -v`
4. Bump & release `v2.1.0` via `kanso_release.py` to `omega` and `piers` once approved and verified.

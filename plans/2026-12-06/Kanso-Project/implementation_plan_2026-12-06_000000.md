# Kanso-Project Development Repo, GitHub Governance & Rebrand Completion Plan

## Goal Description

Audit and elevate the entire **Kanso-Project** ecosystem (`/mnt/sharedroot/projects/Kanso-Project/` + all 13 GitHub repositories) from initial migration into a clean, maintainable open-source organization by:
1. Creating the **private** `Kanso-Project/development.kanso` repository to centralize all cross-repo development tooling (`scripts/`, `docs/`, `images/`, `.agents/skills/`, and full master `AGENTS.md`), leaving only a concise stub `/mnt/sharedroot/projects/Kanso-Project/AGENTS.md` in the workspace directory.
2. Setting up a **GitHub Project (Projects v2)** for tracking all add-ons, Omega/Piers channel milestones, and feature ideas — plus standardizing repo descriptions, topics, labels, and org-wide issue/PR templates in `Kanso-Project/.github`.
3. Closing every remaining rebrand gap discovered during the audit (hidden old Goku/Otaku skin media files, 79 remaining `RPDev`/`iamrp.dev` references, broken `RPDevs-Builds` links, `.agents/skills/otaku-*` folders, and manifest inconsistencies).
4. Turning all 13 repositories' CI & Release pipelines **100% green** and removing stale `+omega.1`/`+piers.1` tags/releases.

---

## Audit Findings Summary

| Area | Current Findings | Planned Action |
| :--- | :--- | :--- |
| **Workspace Governance** | `AGENTS.md`, `README.md`, `docs/`, `scripts/`, and `images/` sit unversioned in `/mnt/sharedroot/projects/Kanso-Project/` root. | Move into private **`Kanso-Project/development.kanso`**; leave a lean stub `/mnt/sharedroot/projects/Kanso-Project/AGENTS.md`. |
| **GitHub Org Metadata** | **12 of 13** repos have empty descriptions, empty homepages, and **0 topics**. No org-wide Issue/PR templates, `CONTRIBUTING.md`, or `SECURITY.md` in `.github`. `.github/profile/README.md` still references `repository.kanso-1.0.0.zip`. | Automate descriptions, homepages, topics, and standardized labels across all repos; add org-wide `.github` templates and update org profile README to `v2.0.0` + Omega/Piers channels. |
| **GitHub Project (v2)** | No org Project exists yet; current `gh` token lacks `project` / `read:project` scopes. | Refresh `gh` scopes (`gh auth refresh -s project,read:project`), create **Kanso-Project Roadmap & Add-on Tracker** with custom fields (`Status`, `Channel`, `Component`, `Priority`), link all repos, and seed initial tracking items. |
| **Hidden Legacy Artwork** | `plugin.video.kanso/resources/skins/Default/media/fanart.png` (`310 KB`, Nov 15) and `media/common/trans-goku*.png` are still the old Otaku/Goku artwork! Root `resources/images/trans-goku*.png` still have `trans-goku` filenames. | Replace `media/fanart.png` with our new `fanart.png`; rename & replace all `trans-goku*.png` → `kanso-logo*.png` across `resources/images/`, `resources/skins/Default/media/common/`, XMLs, `control.py`, and tests. |
| **Remaining `RPDev` / `iamrp` / `Otaku` Refs** | **79 `rpdev`/`iamrp` matches** across 8 repos — including broken links (`database.anime.kanso/README.md` → `RPDevs-Builds/plugin.video.kanso`; `service.kanso.megacloud/keys/keys.json` → `RPDevs-Builds/script.service.megacloud`; `context.kanso/scripts/harvest_anime_studios.py` → `contact@iamrp.dev`). `plugin.video.kanso/.agents/skills/` still named `otaku-*`. | Fix all broken links and `RPDev`/`iamrp` references across all repos; rename `.agents/skills/otaku-*` → `kanso-*` (and centralize shared skills in `development.kanso`); update `CHANGEREPORT.md` & `migration.txt`. |
| **Manifest Consistency** | `context.kanso/addon.xml` uses `provider-name="Kanso-Project"` + `GPL-3.0` while the other 9 use `"Kanso Project"` + `GPL-3.0-or-later`; 8 add-ons omit `<website>https://kanso-project.github.io/</website>`. | Standardize `provider-name="Kanso Project"`, `GPL-3.0-or-later`, and `<website>` across all add-ons. |
| **CI Failures & Stale Tags** | `service.kanso.flaresolverr` CI fails on vendored `py2_raise.py` in `reusable-kodi-test.yml`; `plugin.video.kanso` `v1.0.0.piers.1` tag predates the `changelog.txt` restore; 4 split repos still have stale broken `v1.0.0+omega.1` / `v1.0.0+piers.1` tags/releases. | Add `-x 'py2_raise\.py'` to `reusable-kodi-test.yml`; delete stale `+omega.1`/`+piers.1` tags & releases; cut clean `v1.0.0.omega.2` & `v1.0.0.piers.2` releases after the final artwork/rebrand polish so Kodi devices auto-update cleanly. |

---

## Architecture: Workspace + Private `development.kanso`

```mermaid
flowchart TD
    STUB["/mnt/sharedroot/projects/Kanso-Project/AGENTS.md<br/>(Lean Stub Router)"]
    DEV["development.kanso (PRIVATE GitHub Repo)<br/>├── AGENTS.md (Master Rules)<br/>├── README.md (Workspace Dev Guide)<br/>├── docs/ (ARCHITECTURE, AUTOMATION, TESTING,<br/>│          KODI_STANDARDS, CONCERNS, PLANS,<br/>│          IDEAS_AND_ROADMAP, teamwork/)<br/>├── scripts/ (verify_kanso_ecosystem.py,<br/>│             sync_github_org.py, convert_images.py,<br/>│             audit_rebrand.py)<br/>├── images/ (Master JPEG/PNG source artwork)<br/>└── .agents/skills/kanso-*/"]
    REPOS["13 Public Kanso-Project Repos<br/>(plugin.video.kanso, service.kanso, context.kanso,<br/>service.subtitles.kanso, repository.kanso,<br/>metadata.anime.kanso, database.anime.kanso, ...)"]
    PROJ["GitHub Project v2<br/>(Kanso-Project Roadmap & Add-on Tracker)<br/>Kanban · Channel Matrix · Ideas Backlog"]

    STUB --> DEV
    STUB --> REPOS
    DEV -- "Verifies, syncs metadata,<br/>converts artwork" --> REPOS
    REPOS -- "Issues & PRs linked" --> PROJ
    DEV -- "Private dev tasks & ideas" --> PROJ
```

---

## User Review Required & Open Questions

> [!IMPORTANT]
> **GitHub Projects Scope Prerequisite:** Running `gh project list` showed your `gh` token is missing the `project` / `read:project` scopes. Before I can create and configure the org GitHub Project via CLI, you will need to run (once in your terminal):
> ```bash
> gh auth refresh -s project,read:project
> ```
> Alternatively, if you prefer, I can complete everything else first and give you the exact single-command script (or run it immediately once you refresh `gh` auth).

Please confirm your preferences on these 3 choices:

1. **Internal Python Symbol Renames (`OtakuBrowser.py`, `indexers/otaku.py`, `browser.api = 'otaku'`, `otaku_backup_version`):**
   - **(Recommended)** Keep these internal non-user-facing code/DB identifiers stable for now (zero regression risk across 1,558 tests and existing user settings) and create a tracked **GitHub Project ticket** for a dedicated v1.1.0 internal code-cleanup refactor with schema migration shims.
   - *Alternative:* Rename `OtakuBrowser.py` → `KansoBrowser.py` and `indexers/otaku.py` → `indexers/kanso.py` right now in this pass (touches ~200+ references across code and tests).
2. **Next Release Version for the 4 Core Add-ons (after skin artwork + rebrand polish):**
   - **(Recommended)** Bump to **`1.0.0.omega.2`** and **`1.0.0.piers.2`** (and delete the broken `v1.0.0+omega.1` / `v1.0.0+piers.1` tags/releases) so Kodi devices already running `1.0.0.piers.1` automatically detect and install the update with the restored `changelog.txt`, `news.txt`, and new skin artwork!
   - *Alternative:* Force-update the existing `v1.0.0.omega.1` / `v1.0.0.piers.1` tags (requires manual reinstall on already-updated devices).
3. **Should `images/` move into `development.kanso/images/` too?**
   - **(Recommended)** Yes — keeps master high-res source artwork versioned in private `development.kanso/images/` alongside `scripts/convert_images.py` so `/mnt/sharedroot/projects/Kanso-Project/` stays clean (containing only repo folders + the `AGENTS.md` stub).
   - *Alternative:* Leave `images/` unversioned at `/mnt/sharedroot/projects/Kanso-Project/images/`.

---

## Proposed Changes

### Component 1: Private `Kanso-Project/development.kanso` & Workspace Root Stub

#### [NEW] [`development.kanso/`](file:///mnt/sharedroot/projects/Kanso-Project/development.kanso) (Private GitHub Repository)
Initialize `Kanso-Project/development.kanso` (`gh repo create Kanso-Project/development.kanso --private`) with:
- `AGENTS.md` — Full Kanso-Project Master Engineering Rules (moved from root and updated for `development.kanso` paths + multi-channel `repo/`/`omega/`/`piers/` deployment).
- `README.md` — Developer onboarding, workspace layout, branching (`main` / `omega` / `piers`), and tooling reference.
- `docs/` — Moved verbatim from `/mnt/sharedroot/projects/Kanso-Project/docs/` (`ARCHITECTURE.md`, `AUTOMATION.md`, `CONCERNS.md`, `INTEGRATIONS.md`, `KODI_STANDARDS.md`, `PLANS.md`, `TESTING.md`, `README.md`, `teamwork/`), plus **[NEW] `docs/IDEAS_AND_ROADMAP.md`** cataloging upcoming projects (Piers promotion for `metadata.anime.kanso`, `flaresolverr`, `megacloud`; back-navigation & widget speedups; fresh Kanso screenshots).
- `scripts/`:
  - `verify_kanso_ecosystem.py` (moved from `scripts/`, updating `KANSO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))` so it works cleanly from `development.kanso/scripts/`).
  - **[NEW] `sync_github_org.py`** — Idempotently enforces repo descriptions, homepages, topics, and standardized labels across all `Kanso-Project` repos via `gh`.
  - **[NEW] `convert_images.py`** — Reproducible JPEG→PNG & resize/quantization pipeline from `development.kanso/images/` to all add-on repos (enforcing `< 150 KB` icon, `< 350 KB` poster, `< 600 KB` fanart).
  - **[NEW] `audit_rebrand.py`** — Scans all repos for stray `RPDev`, `iamrp`, `trans-goku`, or user-facing `Otaku` regressions.
- `images/` — Master source artwork moved from `/mnt/sharedroot/projects/Kanso-Project/images/`.
- `.agents/skills/kanso-*/` — Centralized workspace agent skills (`kanso-onn-log-review`, `kanso-release-and-verification`, `kanso-teamwork-and-audit`, `kanso-testing-and-qa`).

#### [MODIFY] [`/mnt/sharedroot/projects/Kanso-Project/AGENTS.md`](file:///mnt/sharedroot/projects/Kanso-Project/AGENTS.md) (Replace with Lean Stub)
Replace the full 10 KB file with a concise `< 2.5 KB` router stub pointing agents and developers to:
- Master rules: `development.kanso/AGENTS.md`
- Workspace documentation index: `development.kanso/docs/README.md`
- Master ecosystem verification & org tooling: `development.kanso/scripts/verify_kanso_ecosystem.py`
- Source brand artwork: `development.kanso/images/`
- Per-repository guides: `<repo>/AGENTS.md` and `<repo>/docs/README.md` across all 13 public repositories.

#### [DELETE] Loose Top-Level Workspace Copies
Remove `/mnt/sharedroot/projects/Kanso-Project/{docs,scripts,images,README.md}` after verifying git commit & push of `Kanso-Project/development.kanso`.

---

### Component 2: GitHub Organization Community Health, Profile & GitHub Project v2

#### [MODIFY] [`Kanso-Project/.github`](file:///mnt/sharedroot/projects/Kanso-Project/.github)
- Update `profile/README.md`: link `repository.kanso-2.0.0.zip`, display the `repo/` · `omega/` · `piers/` channel matrix, link the new GitHub Project board, and highlight SHA-256 verification.
- Add org-wide community health defaults (inherited automatically by all repos):
  - `.github/ISSUE_TEMPLATE/bug_report.yml` (fields: Add-on, Kodi version `21 Omega` / `22 Piers`, device, log snippet)
  - `.github/ISSUE_TEMPLATE/idea_feature.yml` (labels: `type:idea`)
  - `.github/ISSUE_TEMPLATE/scraper_broken.yml` (labels: `type:scraper`, `type:bug`)
  - `.github/PULL_REQUEST_TEMPLATE.md` (verification checklist: `verify_all.py`, Kodi 21/22 parity, channel target)
  - `CONTRIBUTING.md` & `SECURITY.md`
- Fix `.github/workflows/reusable-kodi-test.yml` line 44:
  ```yaml
  python3 -m compileall -q -x 'py2_raise\.py' .
  ```
  (resolves the `service.kanso.flaresolverr` CI failure).

#### GitHub Repo Metadata & GitHub Project v2
- Run `development.kanso/scripts/sync_github_org.py` to set descriptions, `https://kanso-project.github.io/` homepage, topics (`kodi`, `kodi-addon`, `kanso`, `anime`, `python`, `kodi-omega`, `kodi-piers`), and standardized labels across all 13 public repos + `development.kanso`.
- *(Once `gh auth refresh -s project,read:project` is completed)* Create **GitHub Project v2: `Kanso-Project Roadmap`** (`--owner Kanso-Project`), configure `Status`, `Channel`, `Component`, and `Priority` fields, link all repositories, and seed initial roadmap issues:
  1. Promote `metadata.anime.kanso`, `service.kanso.flaresolverr`, and `service.kanso.megacloud` to Kodi 22 (Piers) after live testing.
  2. Capture fresh Kanso UI screenshots (`screenshot-01..08.jpg`) replacing legacy screenshots in `plugin.video.kanso/resources/screenshots/`.
  3. Optimize back-navigation & home-screen widget loading speed (route telemetry analysis from `KANSO_METRIC`).
  4. Optional v1.1.0 internal symbol cleanup (`OtakuBrowser` / `indexers/otaku.py` rename with migration shims).

---

### Component 3: Final Rebrand Polish, Skin Media Cleanup & Clean Releases

#### [MODIFY] `plugin.video.kanso` (and sync to `omega` + `piers`)
- Replace `resources/skins/Default/media/fanart.png` with our new optimized `fanart.png` (`1024×576`, `430 KB`).
- Replace & rename `resources/images/trans-goku*.png` and `resources/skins/Default/media/common/trans-goku*.png` → `kanso-logo*.png` (updating `textviewer.xml`, skin XMLs, `control.py`, and unit tests).
- Rename `.agents/skills/otaku-*` → `kanso-*` (matching `test_docs_and_customizations.py`).
- Scrub remaining `RPDev`/`iamrp` references in `docs/`, `scripts/`, `CHANGEREPORT.md`, `migration.txt`, and `tests/`.

#### [MODIFY] Supporting Repositories
- `context.kanso`: Standardize `addon.xml` `provider-name="Kanso Project"` and `GPL-3.0-or-later`; fix `scripts/harvest_anime_studios.py` (`RPDev` / `contact@iamrp.dev`).
- `database.anime.kanso`: Fix broken `README.md` link (`RPDevs-Builds/plugin.video.kanso` → `Kanso-Project/plugin.video.kanso`).
- `service.kanso.megacloud`: Fix `keys/keys.json` `"source"` URL (`Kanso-Project/service.kanso.megacloud`) + add `<website>` in `addon.xml`.
- `service.subtitles.kanso`: Fix `Kanso-RPDev` comment in `service.py` + add `<website>` in `addon.xml`.
- `metadata.anime.kanso`, `service.kanso.flaresolverr`, `service.kanso`, `resource.images.studios.kanso.{coloured,white}`: Add `<website>https://kanso-project.github.io/</website>` in `addon.xml`, and update `LICENSE.txt` copyright lines on the two studio packs.

#### Clean Tag & Release Cut
- Delete stale broken `v1.0.0+omega.1` and `v1.0.0+piers.1` tags and GitHub Releases from the 4 split repos.
- Cut clean `v1.0.0.omega.2` and `v1.0.0.piers.2` tags on `service.kanso`, `context.kanso`, `service.subtitles.kanso`, and `plugin.video.kanso` (watching GitHub Actions CI, Releases, and `repository.kanso` `Update Modules & Publish Pages` complete with `✓`).

---

## Verification Plan

### Automated Tests
1. **Ecosystem Verification Gate (from new `development.kanso` location):**
   ```bash
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
   ```
2. **Rebrand & Asset Audit:**
   ```bash
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_rebrand.py
   ```
   Confirm `0` broken `RPDevs-Builds`/`iamrp` URLs, `0` `trans-goku` files, `0` user-facing `Otaku` strings, and all root/skin PNGs within size ceilings.
3. **Full Plugin Verification & E2E Suite:**
   ```bash
   cd /mnt/sharedroot/projects/Kanso-Project/plugin.video.kanso
   python3 scripts/verify_all.py --fail-below 95 && python3 scripts/e2e_v630_suite.py
   ```
4. **GitHub CI & Live Pages Check:**
   - Verify all 13 repos show green (`✓`) latest CI runs (including `service.kanso.flaresolverr` and `plugin.video.kanso` Releases).
   - Verify `https://kanso-project.github.io/{repo,omega,piers}/zips/addons.xml.gz` + `.sha256` serve the updated `.omega.2` / `.piers.2` builds cleanly.
   - Verify `Kanso-Project/development.kanso` is `PRIVATE` on GitHub and `/mnt/sharedroot/projects/Kanso-Project/AGENTS.md` stub links resolve cleanly.

### Manual Verification
- Open `https://github.com/orgs/Kanso-Project/projects` to review the new **Kanso-Project Roadmap** board and customize columns/views as desired.
- On Kodi (`10.13.0.16`), run **Check for updates** on `Kanso Project Repository` and confirm `plugin.video.kanso` `1.0.0.piers.2` auto-updates and displays the new Kanso logo & full changelog/news in `textviewer.xml`.

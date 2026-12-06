# Kanso-Project Plans & Walkthroughs Archive Index

Authoritative historical archive of all Implementation Plans and Walkthroughs for **`Kanso-Project`** (`/mnt/sharedroot/projects/Kanso-Project/`) and all its subprojects.

> **Archival Pattern:** `plans/YYYY-MM-DD/<subproject>/implementation_plan_YYYY-MM-DD_HHMMSS.md` and `walkthrough_YYYY-MM-DD_HHMMSS.md`

---

## 2026-12-06

### `service.kanso.megacloud` + `plugin.video.kanso` + `repository.kanso`
- **2026-12-06**: [Unified `service.kanso.megacloud` Dual-Mode Split & Kodi 22 (Piers) Plan](2026-12-06/service.kanso.megacloud/implementation_plan_2026-12-06_004100.md) & [Walkthrough](2026-12-06/service.kanso.megacloud/walkthrough_2026-12-06_004100.md) — Rewrote `service.kanso.megacloud` (`v1.1.0.omega.1` / `v1.1.0.piers.1`) into a pure-stdlib `kanso_megacloud` Python module (`xbmc.python.module`, dual float+int `keygen2`, 3-tier key cache, modern TLS + FlareSolverr) + backwards-compatible standalone HTTP webservice (`GET /get`, `/<xrax>`, `/api/mega`, `/health`, plus bare-Python CLI `python3 -m kanso_megacloud`) for `Goldenfreddy0703/Otaku`; hardened `service.py` and `settings.xml` for Kodi 22 (Piers) with `autostart=false` default, zero-restart hot-toggle, and daemon threads; promoted `service.kanso.megacloud` to dual `omega/` + `piers/` channels in `repository.kanso`; refactored `plugin.video.kanso` (`v1.0.0.omega.3` / `v1.0.0.piers.3`) `ui/megacloud_extractor.py` into a thin adapter with AST leaf-isolation guard (`12/12` ecosystem repos passed, `1,559` plugin tests at `100.0%` coverage, `140` E2E tests, live SHA-256 verified on `https://kanso-project.github.io/`).

### `Kanso-Project` (Org & Ecosystem)
- **2026-12-06**: [Kanso-Project Development Repo, GitHub Governance & Rebrand Completion Plan](2026-12-06/Kanso-Project/implementation_plan_2026-12-06_000000.md) & [Walkthrough](2026-12-06/Kanso-Project/walkthrough_2026-12-06_000000.md) — Created private `Kanso-Project/development.kanso` centralizing master `AGENTS.md`, `README.md`, `docs/`, `scripts/`, `images/`, and `.agents/skills/kanso-*`, replacing top-level `/mnt/sharedroot/projects/Kanso-Project/AGENTS.md` with a lean router stub; added org-wide community health templates and `py2_raise.py` CI fix in `Kanso-Project/.github`; synced descriptions/homepages/topics/labels across all 14 repos and created GitHub Project v2 `#2` (`Kanso-Project Roadmap`) with `Status`/`Channel`/`Priority`/`Component` fields and 4 seeded roadmap issues; replaced hidden legacy `resources/skins/Default/media/fanart.png` and `trans-goku*.png` (`-> kanso-logo*.png`), scrubbed remaining `RPDev`/`iamrp` refs, standardized `provider-name="Kanso Project"` and `<website>`, removed stale `+omega.1`/`+piers.1` tags/releases, and published verified `v1.0.0.omega.2` & `v1.0.0.piers.2` builds across `https://kanso-project.github.io/`.

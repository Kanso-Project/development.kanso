# Kanso-Project Migration & Release Roadmap (`docs/PLANS.md`)

## Phase 0 — Workspace Governance & `.github` Infrastructure (Active)
- Clean up `<workspace-root>/` (`README.md`, `WORKSPACE_AGENTS.md`, `AGENTS.md`, `docs/`, `scripts/verify_kanso_ecosystem.py`).
- Configure `Kanso-Project/.github` profile README and reusable test/release workflows.

## Phase 1 — Distribution Hub (`kanso-project.github.io` + `repository.kanso`)
- Build `tools/generate_repo.py` and copy Kanso branding assets into `kanso-project.github.io`.
- Create `repository.kanso` (`v1.0.0`) pointing strictly to `https://kanso-project.github.io/`.

## Phase 2 — Data Pipeline & Zero-Dependency Tier 1 Add-ons (`v1.0.0`)
- Migrate `database.anime.kanso` source → `database.anime.kanso` (`v1.0.0` + rolling `latest`).
- Migrate `resource.images.animestudio.{coloured,white}` → `resource.images.studios.kanso.{coloured,white}` (`v1.0.0`).
- Migrate `script.service.flaresolverr` → `service.kanso.flaresolverr` (`v1.0.0`).
- Migrate `script.service.megacloud` → `service.kanso.megacloud` (`v1.0.0`).
- Migrate `metadata.anime.kanso` → `metadata.anime.kanso` (`v1.0.0`).

## Phase 3 — Quad-Addon Split (Quad-Addon Split into 4 Standalone Repos at `v1.0.0`)
- `service.kanso` (`v1.0.0`, Python module `kanso_service`)
- `context.kanso` (`v1.0.0`)
- `service.subtitles.kanso` (`v1.0.0`)
- `plugin.video.kanso` (`v1.0.0`, full `docs/` & hermetic test suite)

## Phase 4 — Full Ecosystem Verification & `v1.0.0` Publication
- Run `verify_kanso_ecosystem.py` + `kodi-addon-checker` across all 12 repos.
- Tag and publish `v1.0.0` across all add-ons to GitHub Releases & `https://kanso-project.github.io/`.

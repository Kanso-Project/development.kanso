# Kanso-Project CI/CD & Release Automation (`docs/AUTOMATION.md`)

## 1. GitHub-Native Release Pipeline

Every add-on repository uses tag-driven releases (`v*`) via `.github/workflows/release.yml` (backed by shared reusable workflows in `Kanso-Project/.github`):

1. **Pre-Flight Gate:** Matrix across Python `3.11`, `3.12`, and `3.13` running `ruff`, `compileall`, `pytest`/`unittest`, and `kodi-addon-checker`.
2. **Asset Optimization & ZIP Packaging:** Copies add-on runtime files into a clean stage directory (excluding `tests/`, `docs/`, `teamwork/`, `scratch/`, `__pycache__/`), runs `oxipng -o 4 --strip safe` on PNGs, builds `<addon_id>-<version>.zip`, and generates `SHA256SUMS.txt` & `MD5SUMS.txt`.
3. **GitHub Release:** Publishes ZIPs and checksums directly to `https://github.com/Kanso-Project/<repo>/releases/tag/v<version>`.
4. **Aggregator Dispatch (`repository.kanso` → `kanso-project.github.io`):** `reusable-kodi-release.yml` resolves the target channel (`repo`, `omega`, or `piers` via explicit `channel` input or `+omega`/`+piers` version suffix) and sends a `repository_dispatch` (`types: [update]`) event to `Kanso-Project/repository.kanso`. A concurrency-locked workflow (`kanso-repo-publish`) pins the submodule to the exact release tag, runs `_repo_generator.py` (producing `addons.xml.gz`, `.sha256` sidecars, and clean ZIPs), and deploys a single-commit orphan build to `Kanso-Project/kanso-project.github.io` (`https://kanso-project.github.io/`), keeping git history free of binary ZIP bloat.

---

## 2. Automated Dependency & DB Pipelines

- **Dependabot:** Every repo includes `.github/dependabot.yml` for GitHub Actions updates + auto-merge for minor/patch action bumps.
- **`database.anime.kanso`:** Runs daily at `06:00 UTC` via `.github/workflows/update-mappings.yml` to harvest all 14 sources, correlate/validate `anime_mappings.db` + `anime_metadata.db`, publish to `latest` + dated release tags, and refresh `README.md` metrics automatically.

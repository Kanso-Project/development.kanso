# Manual Fallback & Emergency Recovery

Reference steps for [../SKILL.md](../SKILL.md). Use only when performing a manual single-repo release or recovering a stalled Pages deploy; the normal path is `kanso_release.py`.

1. **Validate channel lockstep metadata** on `omega` and `piers` before tagging `plugin.video.kanso`:
   ```bash
   python3 -m pytest -q tests/e2e_v630/suite_cr.py -k "news_txt or test_abi_t2_tri_addon_version_lockstep or test_cr04_t1_release_addon_dry_run"
   ```
2. **Trigger a manual batched Pages publish** if needed:
   ```bash
   gh workflow run update_modules.yml -R Kanso-Project/repository.kanso -f pins='[{"addon":"plugin.video.kanso","channel":"omega"},{"addon":"plugin.video.kanso","channel":"piers"}]'
   ```
3. **Diagnose and re-trigger** a stalled (`status: "building"` with no Actions run) or failed GitHub Pages deploy:
   ```bash
   gh api repos/Kanso-Project/kanso-project.github.io/pages/builds/latest --jq '{status, commit, created_at, updated_at, error}'
   gh api -X POST repos/Kanso-Project/kanso-project.github.io/pages/builds
   ```
4. **Sync local mirrors** (including `repository.kanso` submodules) and verify ecosystem parity (from `<workspace-root>/`):
   ```bash
   git -C repository.kanso pull --ff-only origin main
   git -C repository.kanso submodule update --init
   git -C kanso-project.github.io fetch origin main && \
     git -C kanso-project.github.io reset --hard origin/main
   python3 development.kanso/scripts/kanso_status.py --cdn
   python3 development.kanso/scripts/verify_kanso_ecosystem.py --checks-only
   ```

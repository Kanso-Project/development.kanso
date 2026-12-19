# Kanso-Project 4-Tier Verification Pipeline (`docs/teamwork/TESTING_PROCESS.md`)

1. **Tier 1 — Per-Repo Unit, Lint & AST Gates:** `ruff check .`, `compileall`, `pytest` (`-W default`), and `kodi-addon-checker` inside each modified repository.
2. **Tier 2 — Ecosystem Integration Gate:** `python3 development.kanso/scripts/verify_kanso_ecosystem.py` executing bottom-up across all Kanso-Project repos from `<workspace-root>/`.
3. **Tier 3 — Local Headless Kodi 21/22 E2E:** Local Flatpak/headless Kodi install and playback verification against `kanso-project.github.io` / local ZIPs.
4. **Tier 4 — Post-Release Read-Only Live Device Telemetry:** Passive `development.kanso/scripts/audit_onn_logs.py --host "$KANSO_LOG_HOST" --concerns docs/CONCERNS.md` after standard Kodi repository auto-update on user hardware.

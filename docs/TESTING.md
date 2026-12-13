# Kanso-Project Testing Standards (`docs/TESTING.md`)

## 1. Hermetic Offline Test Contract

Every unit, integration, and lint test across all `Kanso-Project` repositories runs **100% offline**:
- `tests/conftest.py` installs `_hermetic_socket_connect` to block live external network connections and registers deterministic Kodi 21 (`Omega`) and Kodi 22 (`Piers`) SWIG mocks (`tests/kodi_profile.py`).
- Never make live HTTP calls or touch production ONN hardware (`10.13.0.16`) during automated tests.

---

## 2. Anti-Placeholder & Quality Rules

- **Zero-Assertion / Tautology Ban:** Every `test_*` must assert concrete production behavior (`test_suite_quality.py`). Broad `except Exception: pass` swallowing and `set` → `get` setting echoes without exercising runtime consumers are forbidden.
- **Negative/Edge Coverage:** New features require at least `2` negative/edge tests per happy-path test (abort checks, SWIG `None` coercion, corrupt SQLite recovery, HTTP 429/503 retries, 64 KB property ceiling).
- **Strict Warnings-as-Errors:** Run suites with `-W default` and treat `DeprecationWarning` / `ResourceWarning` inside project modules as failures.
- **Coverage Floor:** `plugin.video.kanso` enforces `scripts/verify_all.py --fail-below 95` (`100%` module coverage + `>= 95%` function coverage).

---

## 3. Ecosystem & Per-Repo Commands

Run from `/mnt/sharedroot/projects/Kanso-Project`:
```bash
python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
```

Per-repo verification:
- `plugin.video.kanso`: `python3 scripts/verify_all.py --fail-below 95 --workers auto` (parallel `pytest-xdist` PEP 669 coverage + shared AST lint cache) + `python3 scripts/e2e_v630_suite.py`
- Companion & leaf repos: `ruff check .`, `python3 -W default -m pytest tests`, `python3 -m compileall -q .`, and `kodi-addon-checker <addon_dir> --branch omega`

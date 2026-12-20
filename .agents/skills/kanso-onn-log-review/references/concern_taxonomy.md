# Canonical & Active Concern Taxonomy (`C-06`–`C-38`, `C-50`–`C-60`)

Reference table for [../SKILL.md](../SKILL.md). Keep concern IDs strictly separated and aligned with `CONCERN_PATTERNS` in `development.kanso/scripts/audit_onn_logs.py` (enforced by `plugin.video.kanso/tests/lint/test_docs_and_customizations.py`). The live ledger is `docs/CONCERNS.md`.

| ID | Signature / Meaning |
| :--- | :--- |
| `C-06` | `CHANGE_LOG` / `SOLVER_INST` missing `exit_code()` / `GetDirectory - Error getting plugin://`. |
| `C-11` | `OpenStream - Unable to create subtitle parser` (Kodi 22 WebVTT/ASS VFS / cue failures). |
| `C-14` | External Premiumize CDN (`energycdn.com`) transient CURL-56 resets (`CCurlFile::CReadState::FillBuffer Failed: Failure when receiving data from the peer(56)`). **Never** conflate with `C-11` (subtitle parser) or `CR-01` (studio logo collisions). |
| `C-34` | Zero-Wait background `resolve_silent()` failing to prune dead lead candidates. |
| `C-35` | `WatchlistFlavorAuth` modal (`wlf_auth_*`) missing `try...finally` disposal, or screensaver idle timeout (`window 12600`). |
| `C-36` | `EXCEPTION: Invalid setting type` / `Invalid setting ... for ...` (Kodi 22 strict `CAddonSettings` schema mismatch or unreferenced setting key literal). |
| `C-37` | 32-bit Android ARM native OOM (`malloc(...) failed` / `std::bad_alloc` / `APP CRASH(NATIVE)`) and `service.py` `didn't stop in 5 seconds` invoker teardown kills. |
| `C-38` | `GetDirectory - Error getting plugin://plugin.video.kanso` / `CGUIMediaWindow::GetDirectory(...kanso.rpdev)` directory-load errors (e.g., post-update `trending_tv_show`/`tv_shows`). |

## Active Production Watch Items (`C-50`–`C-60`)

Track ongoing live observations in `docs/CONCERNS.md`:

| ID(s) | Watch Item |
| :--- | :--- |
| `C-50`, `C-51` | Dead embed hosts / proxies. |
| `C-55`, `C-59` | 32-bit Android ARM `SIGABRT`/`SIGSEGV` `exit-info` crashes (`VmSize` watermark). |
| `C-58` | Route `init_ms` contention (`plugin.video.kanso#2`). |
| `C-60` | Host-scoped `kanso.megaplay.dead` negative-cache isolation. |

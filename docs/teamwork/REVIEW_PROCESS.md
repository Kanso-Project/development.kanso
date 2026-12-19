# Kanso-Project 5-Stage Code Review Checklist (`docs/teamwork/REVIEW_PROCESS.md`)

1. **Architectural & Boundary Compliance:** Zero live test-device writes; acyclic `addon.xml` DAG (`plugin.video.kanso` -> `service.kanso`, `context.kanso`, `service.subtitles.kanso`, `service.scraper.kanso`, `service.kanso.megacloud`); zero plugin imports inside `kanso_service`; `AGENTS.md` `< 22,000` bytes; zero `.select()`/`.select_one()`; Kodi-standard lower-case naming.
2. **Dual Kodi 20/21 & 22 SWIG Safety:** `InfoTagVideo` typed setters, explicit non-null SWIG coercion, `clean_art_dict()`, `atomic_write_text()` VFS writes, `64 KB` Window Property cap, `try...finally` modal disposal, single `onClick()` dispatch, in-place `ControlList` updates.
3. **Concurrency & Transport Hygiene:** RO URI SQLite mode with checkout refcounting, `waitForAbort()` loops (`<= 500ms` slices), `float(timeout)`, `safe_json()`, and masked secrets.
4. **Test Quality:** Hermetic offline `conftest`, zero placeholders (`test_suite_quality.py`), `2:1` negative/edge-to-happy ratio, `verify_all.py --fail-below 95` for `plugin.video.kanso`.
5. **Packaging & CDN Sync:** Clean ZIPs (zero `tests/`, `docs/`, `scratch/`, `__pycache__/`), staged `oxipng`, `kodi-addon-checker` clean, checksums + `kanso-project.github.io` manifest update.

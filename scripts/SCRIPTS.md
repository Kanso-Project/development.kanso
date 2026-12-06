# Kanso-Project Helper & Automation Scripts Registry

Authoritative registry of all reusable helper, verification, metadata-sync, and artwork scripts for **`Kanso-Project`** (`/mnt/sharedroot/projects/Kanso-Project/`).

| Script | Labels | Description | Usage |
| :--- | :--- | :--- | :--- |
| [`verify_kanso_ecosystem.py`](verify_kanso_ecosystem.py) | `qa`, `ci`, `ecosystem` | Bottom-up verification gate across all 12 Kanso-Project repositories (manifest IDs, Ruff, `compileall`, pytest, `plugin.video.kanso` coverage gate). | `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py` |
| [`audit_onn_logs.py`](audit_onn_logs.py) | `telemetry`, `onn`, `read-only` | Strictly read-only HTTP GET `10.13.0.16:8081/tail` Kodi log auditor tracking `KANSO_METRIC` rollups, quad/five-addon versions, and canonical concerns (`C-06`..`C-38`). | `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_onn_logs.py --json -` |
| [`audit_rebrand.py`](audit_rebrand.py) | `audit`, `rebrand`, `assets` | Scans all Kanso-Project repos for stray `RPDev`/`iamrp`/`trans-goku` references, user-facing `Otaku` regressions, and oversized root PNGs. | `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_rebrand.py` |
| [`sync_github_org.py`](sync_github_org.py) | `github`, `governance` | Idempotently syncs descriptions, homepages, topics, and standardized labels across all 14 `Kanso-Project` GitHub repositories via `gh`. | `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/sync_github_org.py` |
| [`convert_images.py`](convert_images.py) | `artwork`, `assets`, `png` | Reproducible JPEG→PNG & quantized resize pipeline from `development.kanso/images/` to all add-on repos (enforcing icon `< 150 KB`, poster `< 350 KB`, fanart `< 600 KB`). | `python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/convert_images.py` |

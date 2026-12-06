# Kanso-Project Production Concerns & Telemetry Ledger (`docs/CONCERNS.md`)

Tracks production log audits from the ONN 4K Pro (`10.13.0.16`, Kodi 22) once `plugin.video.kanso` v1.0.0+ is deployed via `https://kanso-project.github.io/`.

Source: strictly read-only HTTP GET `http://10.13.0.16:8081/tail?offset=<N>` via `audit_onn_logs.py`.

## Review Cursor

| Field | Value |
|---|---|
| **Last line reviewed** | `Pending initial v1.0.0 deployment` |
| **Next review offset** | `0` |
| **Log session started** | `Pending` |

## Carried-Forward Watch Items from `Kanso v1.0.0 Baseline`

- **Route & Widget Latency (`KANSO_METRIC event=route`):** Measure interactive menu transitions, back-button latency, and Home widget refresh times (`init_ms`, `build_ms`, `draw_ms`, `post_ms`, `cache_disc`) on first Kanso log pull to guide Phase 2 menu/widget caching optimizations.
- **Dead Mirror Negative Caching:** Monitor repeated direct-stream failures (e.g. `fetch.nexabloom.top`) and empty-JSON scraper mirrors (`AnimePahe`) for negative TTL / circuit-breaker tuning.
- **SQLite Pool Concurrency:** Verify zero `sqlite3.ProgrammingError: Cannot operate on a closed database` errors under refcounted deferred-close pooling.

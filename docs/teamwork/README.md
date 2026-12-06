# Kanso-Project Multi-Agent `/teamwork` Manual (`docs/teamwork/README.md`)

Coordination protocol and quality gates for multi-repo sprints across `/mnt/sharedroot/projects/Kanso-Project/`.

- **Read-Only ONN Hardware Rule:** `10.13.0.16` is audited strictly via HTTP GET `/tail?offset=<N>`. Never push, sideload, or trigger remote updates.
- **Git Commit Invariant:** Every commit passes `--no-gpg-sign` and every tag passes `--no-sign`.
- **Cross-Repo Locking:** Changes to `kanso.*` IPC keys, `kanso_service` APIs, or `addon.xml` `<import>` versions must land bottom-up (Tier 1 before `plugin.video.kanso`) and pass `python3 scripts/verify_kanso_ecosystem.py`.
- See [REVIEW_PROCESS.md](REVIEW_PROCESS.md) and [TESTING_PROCESS.md](TESTING_PROCESS.md).

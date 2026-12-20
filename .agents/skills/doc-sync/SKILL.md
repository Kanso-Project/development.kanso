---
name: doc-sync
description: "Use at the end of any feature sprint, refactor, bugfix affecting public behavior/settings/routes, or before tagging a release to synchronize AGENTS.md, docs/, README.md, and SKILL.md against git diff."
---

# Kanso-Project Continuous Documentation & `AGENTS.md` Sync (`doc-sync`)

Run this close-out workflow from `<workspace-root>/` before committing or tagging any structural change across a Kanso-Project repository.

## 1. Detect Affected Documentation from Live Diff

```bash
python3 development.kanso/scripts/check_doc_triggers.py --repo <repo> --working-tree
```

- Inspect every `[TRIGGER:<rule>]` entry and its `[UNTOUCHED]` mapped docs.
- If a structural code edit genuinely has zero documentation impact (e.g., internal variable rename), include `[no-doc-impact]` in the commit message or PR body so `--mode strict` bypasses explicitly.

## 2. Synchronize `docs/` and `README.md`

- Update every affected section in `<repo>/docs/` and `<repo>/README.md` so architecture, routes, settings, providers, and automation workflows match the live code.
- **Don't** hand-edit inside generated marker blocks (`<!-- ECOSYSTEM-CATALOG:START/END -->`, `<!-- CHANNEL-MATRIX:START/END -->`, `<!-- PIPELINE-METRICS:START/END -->`).
- **Do** keep intra-repo links relative, format cross-repo references inside standalone `AGENTS.md`/`README.md` as inline code backticks paired with canonical `https://github.com/Kanso-Project/<repo>/blob/main/...` URLs (never `../sibling-repo/` links, which fail single-repo CI), and keep zero local workstation paths or RFC 1918 LAN IPs.
- **Workflow Hygiene:** When editing `.github/workflows/*.yml`, use Node 24-ready action majors (`actions/checkout@v6`, `actions/setup-python@v6`, `actions/setup-node@v6`, `actions/upload-artifact@v6`, `actions/download-artifact@v6`, `actions/cache@v5`, `actions/github-script@v8`), pass dynamic `${{ ... }}` expressions strictly via step `env:` (never interpolated in shell `run:` blocks), single-quote any YAML scalar containing `#` (e.g., `name: 'Project #2 CMS Sync'`), and write multiline outputs to `"$RUNNER_TEMP/..."` files rather than `$GITHUB_OUTPUT`.

## 3. Distill Invariants into `<repo>/AGENTS.md`

- **Do** distill any newly discovered repeatable failure mode, Kodi SWIG rule, or CI pitfall into a single paired **Don't / Do** rule in `<repo>/AGENTS.md`.
- **Don't** put volatile patch version numbers, raw test/file counts, or prose tutorials in `AGENTS.md`.
- **Pointer-Based Scaling (`AGENTS.md <= 18,500 B`, soft `19,500 B`, hard `22,000 B`):** Applies to **every** repo. When an `AGENTS.md` nears `18,500 B`, don't append inline — extract the domain's detailed rules into `<repo>/docs/AGENTS_<DOMAIN>.md` (e.g., `docs/AGENTS_GITHUB_CMS.md`, `docs/AGENTS_KODI_RUNTIME.md`), leave a 1-line Markdown pointer plus the never-violate invariant in `AGENTS.md`, and list the new doc in the pointer block at the top of `AGENTS.md` and in `<repo>/docs/README.md`.
- **Skill `references/` Scaling (`SKILL.md` > `~8,000 B`):** Skills load on demand, so this is tidying, not urgent. Move bulky reference tables, taxonomies, or rarely used recovery procedures into `.agents/skills/<name>/references/*.md`, link them from `SKILL.md` with a "read before ..." instruction, and keep the never-violate rules inline.

## 4. Regenerate Marker-Managed Ecosystem Tables (When Applicable)

If repository catalogs, channels (`.gitmodules`), or `addon.xml` extension points changed:

```bash
python3 development.kanso/scripts/render_ecosystem_docs.py --write
python3 development.kanso/scripts/render_ecosystem_docs.py --check
```

## 5. Run Repo & Ecosystem Verification Gates

```bash
# Single-repo portability, link, size, changelog, license, skill, hygiene & test gate
python3 development.kanso/scripts/verify_kanso_ecosystem.py --repo <repo>

# For plugin.video.kanso, also run the coverage & E2E gates
python3 scripts/verify_all.py --fail-below 95 --workers 4
```

- Ensure any new or edited `changelog.txt`, `CHANGELOG.md`, `LICENSE`, `LICENSE.txt`, or `SKILL.md` uses UNIX LF line endings, no UTF-8 BOM, and `0644` permissions.
- Confirm `.agents/skills/*/SKILL.md` keeps single-line `name` and `description` YAML frontmatter scalars.
- **New-File & Plan Archival Hygiene:** Run `git add -N <new-files>` before `verify_kanso_ecosystem.py --checks-only` so link, leak, and workflow checks cover untracked files. Strip all IDE `file:///` links and local paths/IPs before archiving plans or walkthroughs under `development.kanso/plans/YYYY-MM-DD/<subproject>/`, re-sync archived `walkthrough_*.md` + `docs/` + `plans/INDEX.md` after any post-commit CI/UI verification, and re-run `verify_kanso_ecosystem.py` **after** committing the archive.

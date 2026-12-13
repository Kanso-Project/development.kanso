---
name: kanso-release-and-verification
description: >-
  Multi-channel Kanso-Project verification gate and GitHub Actions release runbook
  for plugin.video.kanso and its companion repos (service.scraper.kanso, service.kanso,
  service.kanso.megacloud, service.subtitles.kanso, context.kanso, repository.kanso,
  and kanso-project.github.io) across main, omega (Kodi 21), and piers (Kodi 22)
  channels with mandatory version rolling, safe XML/news/changelog parity, and live
  CDN SHA-256 verification.
---

# Kanso-Project Multi-Channel Verification & Release Runbook

Never push code or modify live Kodi devices (`10.13.0.16`). Every release flows exclusively through GitHub Actions (`v*` tag → GitHub Releases → `repository_dispatch` to `repository.kanso` → zero-bloat orphan Pages deploy to `https://kanso-project.github.io/`).

## 1. Strict Bottom-Up Release Dependency Order

Because `plugin.video.kanso`'s CI and Release workflows clone companion repos on the matching channel branch (`main` / `omega` / `piers`), always push and tag in strict bottom-up dependency order:

1. **Companion / Shared Module Repos First:** `service.scraper.kanso`, `service.kanso.megacloud`, `service.kanso`, `context.kanso`, `service.subtitles.kanso` (as modified).
2. **`repository.kanso` Submodule Registration (new add-ons only):** Register both `omega/<addon_id>` (`branch = omega`) and `piers/<addon_id>` (`branch = piers`), update `tests/test_addon_integrity.py` expected matrix/counts and `docs/README.md`, run `pytest -v tests`, commit (`--no-gpg-sign`), and push `main` *before* tagging the new add-on.
3. **Flagship `plugin.video.kanso` Last:** Pin exact matching channel versions in `<requires>` on `omega` and `piers` (e.g. `service.kanso @ 1.0.0.{ch}.3`, `service.scraper.kanso @ 1.0.0.{ch}.2`, `service.kanso.megacloud @ 1.1.0.{ch}.1`, `context.kanso` & `service.subtitles.kanso @ 1.0.0.{ch}.2`), tag, and push.

## 2. Mandatory Versioning & Metadata Rules

- **Always Roll Versions (Never Reuse Tags/Versions):** Every release MUST strictly increment the channel version (e.g., `1.2.0.omega.3` / `1.2.0.piers.3`, `1.0.0.omega.2` / `1.0.0.piers.2`). Never force-overwrite or reuse an already-published tag or version — Kodi AddonManager ignores changes at the same version string.
- **URL-Safe Channel Suffixes:** Always use `.omega.N` and `.piers.N` (never `+omega.N` because Kodi URL-decodes `+` into space).
- **Safe Regex for `addon.xml`:** Always target `<addon\b[^>]*\bversion="[^"]+"` with `count=1` — NEVER a bare `version="..."` regex (which corrupts `<?xml version="1.0"?>`).
- **Regex Sync for `news.txt` & `changelog.txt`:** Use `re.sub` (not exact-string `.replace()`) so prior channel headers (`v1.2.0.piers.1`) are always rolled cleanly to the new version (`v1.2.0.piers.3`). Keep `=`/`-` dividers `<= 32` chars.
- **Extension Order & `Textures13.db` Cache Busting:**
  - Multi-role module add-ons MUST place `xbmc.service` or `xbmc.python.pluginsource` **before** `xbmc.python.module` so Kodi does not hide them from the repository browser, and keep executable/service entrypoints at add-on root (outside `lib/`).
  - When changing add-on artwork after an initial release, point `<assets>` in `addon.xml` to a new path (e.g., `resources/kanso_{icon,fanart,logo,poster}.png`) so Kodi's `Textures13.db` refreshes immediately.
- **Git Signing Invariant:** Always pass `--no-gpg-sign` on `git commit` and `--no-sign` on `git tag`.

## 3. Pre-Flight Verification Gates

Run from the modified repo root(s) before committing/tagging:

1. **`plugin.video.kanso`:**
   ```bash
   python3 scripts/verify_all.py --fail-below 95
   python3 scripts/e2e_v630_suite.py
   ```
   - Enforces `ruff` (`E9,F63,F7,F82,F811,F405,F541`), `compileall`, strict project warnings-as-errors, `100.0%` module coverage, `>= 95%` function coverage (`1,591+` main tests), and `140` E2E tests.
   - After merging `main` into `omega` / `piers`, **never leave unchannelled `<import>` versions** (`1.0.0`, `1.1.1`, `1.2.2`) in `addon.xml` — restore/pin every companion `<import>` to its `.{omega,piers}.N` channel version and run metadata + lockstep validation on each channel branch before tagging:
     ```bash
     python3 -m pytest -q tests/e2e_v630/suite_cr.py -k "news_txt or test_abi_t2_tri_addon_version_lockstep or test_cr04_t1_release_addon_dry_run"
     ```
2. **Standalone Companion Repos (`service.scraper.kanso`, `service.kanso`, `service.kanso.megacloud`, etc.):**
   ```bash
   ruff check --select E9,F63,F7,F82,F811,F405,F541 .
   python3 -W error::ResourceWarning -m pytest -v tests
   python3 -m compileall -q .
   ```
   - Ensure `requirements-dev.txt` lists any non-stdlib test dependencies (e.g. `beautifulsoup4`) required by `reusable-kodi-test.yml` on bare-Python CI runners.
3. **Cross-Repo Ecosystem Audit:**
   ```bash
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/audit_rebrand.py
   python3 /mnt/sharedroot/projects/Kanso-Project/development.kanso/scripts/verify_kanso_ecosystem.py
   ```

## 4. Watch Workflows & Verify Live CDN Manifests

After pushing branches and `v*` tags, **always watch every workflow to completion** (`gh run watch <id> --repo Kanso-Project/<repo> --exit-status`):
- Each released repo's **CI** and **Release** workflows (`Python 3.11 / 3.12 / 3.13`).
- `repository.kanso` **Update Modules & Publish Pages** and **CI** workflows.
- `kanso-project.github.io` **pages-build-deployment** workflow.

Then verify live CDN integrity and sync local mirrors:
```bash
python3 -c "
import gzip, hashlib, urllib.request, xml.etree.ElementTree as ET
for ch in ('omega', 'piers'):
    gz = urllib.request.urlopen(f'https://kanso-project.github.io/{ch}/zips/addons.xml.gz', timeout=15).read()
    sha = urllib.request.urlopen(f'https://kanso-project.github.io/{ch}/zips/addons.xml.gz.sha256', timeout=15).read().decode().strip()
    assert hashlib.sha256(gz).hexdigest() == sha, f'{ch} SHA mismatch'
    root = ET.fromstring(gzip.decompress(gz))
    print(f'[{ch}] SHA-256 OK ({sha[:12]}...) | {len(root.findall(\"addon\"))} addons')
    for a in root.findall('addon'):
        print(f'  - {a.get(\"id\")}: {a.get(\"version\")} (ext0={a.findall(\"extension\")[0].get(\"point\")}, icon={a.findtext(\".//assets/icon\")})')
"
git -C /mnt/sharedroot/projects/Kanso-Project/repository.kanso pull --ff-only origin main
git -C /mnt/sharedroot/projects/Kanso-Project/kanso-project.github.io fetch origin main
git -C /mnt/sharedroot/projects/Kanso-Project/kanso-project.github.io reset --hard origin/main
```

## 5. Archival Mandate

Archive all Kanso plans and walkthroughs inside private `/mnt/sharedroot/projects/Kanso-Project/development.kanso/plans/YYYY-MM-DD/<subproject>/`, catalog them in `development.kanso/plans/INDEX.md`, commit (`--no-gpg-sign`), and push to `Kanso-Project/development.kanso`.

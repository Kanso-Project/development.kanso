"""Hermetic unit tests for verify_kanso_ecosystem.py portability & anti-drift gates."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import verify_kanso_ecosystem as vke  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _init_git_repo(repo_dir: Path, files: dict[str, bytes | str], exec_files: set[str] | None = None) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init", "-b", "main")
    _git(repo_dir, "config", "user.name", "Test")
    _git(repo_dir, "config", "user.email", "test@example.com")
    for rel, content in files.items():
        p = repo_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
        if exec_files and rel in exec_files:
            os.chmod(p, 0o755)
        else:
            os.chmod(p, 0o644)
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "--no-gpg-sign", "-m", "init")


class TestPortabilityLeakScanner(unittest.TestCase):
    def test_detects_leaks_respects_allowlist_pragma_and_gitignored_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            dev = ws / "development.kanso"
            bad_mnt = "/" + "mnt/" + "sharedroot/projects/Kanso-Project"
            bad_home = "/" + "home/" + "alice/projects"
            bad_win = "C:\\" + "Users\\alice\\kodi"
            bad_ip = "10." + "13.0.16"
            bad_ip2 = "172." + "16.5.9"
            bad_ip3 = "192." + "168.1.42"
            bad_priv = "the pri" + "vate development.kanso repo"
            bad_rpdevs = "RPDevs-" + "Builds/old"

            docs_md = "\n".join([
                f"leak1: {bad_mnt}",
                f"leak2: {bad_home}",
                f"leak3: {bad_win}",
                f"leak4: {bad_ip}",
                f"leak5: {bad_ip2}",
                f"leak6: {bad_ip3}",
                f"leak7: {bad_priv}",
                f"leak8: {bad_rpdevs}",
                "ok_loopback: 127.0.0.1 localhost:4000 localhost:5124",
                "ok_rfc5737: 192.0.2.10 <lan-host>",
                "ok_version: 1.10.13.0.16",
                "ok_invalid_octet: 10.300.1.1 172.15.0.1 172.32.0.1",
                f"allowed_one_line: {bad_ip}  # portability-lint: allow",
                f"neighbor_still_fails: {bad_ip}",
            ]) + "\n"

            _init_git_repo(
                dev,
                {
                    ".gitignore": "AGENTS.local.md\n.env.local\n",
                    "LICENSE": "GPL-3.0-or-later\n",
                    "docs/sample.md": docs_md,
                },
            )
            # Untracked gitignored file with leaks MUST NOT be scanned
            (dev / "AGENTS.local.md").write_text(f"local host: {bad_ip}\n{bad_mnt}\n", encoding="utf-8")

            report = vke.GateReport()
            tracked = {"development.kanso": set(vke.git_tracked_files(dev))}
            vke.check_portability_leaks(ws, tracked, report)

            self.assertEqual(report.pragma_count, 1)
            # 8 leaks + 1 neighbor line after pragma = 9 failures
            self.assertEqual(len(report.failures), 9, report.failures)
            self.assertTrue(all("AGENTS.local.md" not in f for f in report.failures))

    def test_real_scripts_do_not_self_flag(self):
        real_ws = Path(__file__).resolve().parents[2]
        dev = real_ws / "development.kanso"
        py_files = {f for f in vke.git_tracked_files(dev) if f.startswith("scripts/") and f.endswith(".py")}
        self.assertGreater(len(py_files), 0)
        report = vke.GateReport()
        vke.check_portability_leaks(real_ws, {"development.kanso": py_files}, report)
        self.assertEqual(report.failures, [])


class TestRelativeMarkdownLinks(unittest.TestCase):
    def test_directory_links_code_stripping_titles_and_cross_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            dev = ws / "development.kanso"
            svc = ws / "service.kanso"

            _init_git_repo(
                dev,
                {
                    "LICENSE": "GPL\n",
                    "AGENTS.md": "# Master\n",
                    "docs/guide.md": "# Guide\n",
                    "README.md": "\n".join([
                        "[good file](./docs/guide.md#section \"Title\")",
                        "[good dir](docs/)",
                        "[bad dir](empty_dir/)",
                        "[bad file](docs/missing.md)",
                        "`[ignored inline](nope.md)`",
                        "```md",
                        "[ignored fence](also_nope.md)",
                        "```",
                        "~~~md",
                        "[ignored tilde](tilde_nope.md)",
                        "~~~",
                    ]) + "\n",
                },
            )
            (dev / "empty_dir").mkdir()  # untracked empty dir must fail

            _init_git_repo(
                svc,
                {
                    "LICENSE.txt": "GPL\n",
                    "AGENTS.md": "[master](../development.kanso/AGENTS.md) [broken](../development.kanso/NOPE.md)\n",
                },
            )

            tracked = {
                "development.kanso": set(vke.git_tracked_files(dev)),
                "service.kanso": set(vke.git_tracked_files(svc)),
            }
            report = vke.GateReport()
            vke.check_relative_links(ws, tracked, report)

            self.assertEqual(len(report.failures), 3, report.failures)
            joined = "\n".join(report.failures)
            self.assertIn("empty_dir/", joined)
            self.assertIn("docs/missing.md", joined)
            self.assertIn("../development.kanso/NOPE.md", joined)
            self.assertNotIn("nope.md", joined)
            self.assertNotIn("also_nope.md", joined)
            self.assertNotIn("tilde_nope.md", joined)


class TestAddonVersionChangelogAndHygiene(unittest.TestCase):
    def test_dual_changelogs_suffix_stripping_missing_and_malformed_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            # 1. Valid CHANGELOG.md skipping [Unreleased] + stripped .omega.1 suffix
            meta = ws / "metadata.anime.kanso"
            _init_git_repo(
                meta,
                {
                    "LICENSE": "GPL\n",
                    "addon.xml": '<addon id="metadata.anime.kanso" version="2.1.0.omega.1"/>\n',
                    "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n- WIP\n\n## [2.1.0] - 2026-12-16\n- Live\n",
                },
            )
            # 2. Valid BBCode changelog.txt
            aw = ws / "plugin.autowidget.kanso"
            _init_git_repo(
                aw,
                {
                    "LICENSE": "LGPL\n",
                    "addon.xml": '<addon id="plugin.autowidget.kanso" version="1.3.2"/>\n',
                    "changelog.txt": "[B]1.3.2[/B]\n- Fix\n",
                },
            )
            # 3. Missing changelog -> clean FAIL (no FileNotFoundError)
            ctx = ws / "context.kanso"
            _init_git_repo(
                ctx,
                {
                    "LICENSE.txt": "GPL\n",
                    "addon.xml": '<addon id="context.kanso" version="1.0.0"/>\n',
                },
            )
            # 4. Malformed addon.xml -> clean FAIL
            sub = ws / "service.subtitles.kanso"
            _init_git_repo(
                sub,
                {
                    "LICENSE.txt": "GPL\n",
                    "addon.xml": "<addon id='service.subtitles.kanso' unclosed",
                    "changelog.txt": "Changelog v1.0.0:\n",
                },
            )
            # 5. Non-addon repo without addon.xml -> skipped cleanly
            db = ws / "database.anime.kanso"
            _init_git_repo(db, {"LICENSE": "GPL\n", "README.md": "# DB\n"})

            tracked = {
                name: set(vke.git_tracked_files(ws / name))
                for name in (
                    "metadata.anime.kanso",
                    "plugin.autowidget.kanso",
                    "context.kanso",
                    "service.subtitles.kanso",
                    "database.anime.kanso",
                )
            }
            report = vke.GateReport()
            vke.check_addon_version_vs_changelog(ws, tracked, report)

            self.assertEqual(len(report.failures), 2, report.failures)
            joined = "\n".join(report.failures)
            self.assertIn("context.kanso", joined)
            self.assertIn("missing changelog", joined)
            self.assertIn("Malformed service.subtitles.kanso/addon.xml", joined)

    def test_text_hygiene_crlf_bom_and_exec_bit(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            svc = ws / "service.kanso"
            _init_git_repo(
                svc,
                {
                    "changelog.txt": b"\xef\xbb\xbfChangelog v1.0.0:\r\n- Bad\r\n",
                    "LICENSE.txt": "GPL\n",
                },
                exec_files={"LICENSE.txt"},
            )
            report = vke.GateReport()
            tracked = {"service.kanso": set(vke.git_tracked_files(svc))}
            vke.check_text_file_hygiene(ws, tracked, report)

            self.assertEqual(len(report.failures), 2, report.failures)
            joined = "\n".join(report.failures)
            self.assertIn("UTF-8 BOM", joined)
            self.assertIn("CRLF", joined)
            self.assertIn("100755", joined)


class TestChannelMatrixSkillsLicensesAndStrings(unittest.TestCase):
    def test_channel_matrix_from_gitmodules_without_initialized_submodules(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            rk = ws / "repository.kanso"
            gitmodules = "\n".join([
                '[submodule "repo/resource.images.studios.kanso.coloured"]',
                "\tpath = repo/resource.images.studios.kanso.coloured",
                '[submodule "repo/resource.images.studios.kanso.white"]',
                "\tpath = repo/resource.images.studios.kanso.white",
                '[submodule "omega/plugin.video.kanso"]',
                "\tpath = omega/plugin.video.kanso",
                '[submodule "piers/plugin.video.kanso"]',
                "\tpath = piers/plugin.video.kanso",
                '[submodule "omega/service.kanso.gatecrasher"]',
                "\tpath = omega/service.kanso.gatecrasher",
                '[submodule "piers/service.kanso.gatecrasher"]',
                "\tpath = piers/service.kanso.gatecrasher",
            ]) + "\n"
            _init_git_repo(
                rk,
                {
                    ".gitmodules": gitmodules,
                    "repo/repository.kanso/addon.xml": '<addon id="repository.kanso" version="2.0.0"/>\n',
                },
            )
            dev = ws / "development.kanso"
            _init_git_repo(
                dev,
                {
                    "WORKSPACE_AGENTS.md": "\n".join([
                        "| Repository | Channel(s) |",
                        "| :--- | :--- |",
                        "| `repository.kanso` | `repo` |",
                        "| `resource.images.studios.kanso.coloured` | `repo` |",
                        "| `resource.images.studios.kanso.white` | `repo` |",
                        "| `plugin.video.kanso` | `omega`, `piers` |",
                        "| `service.kanso.gatecrasher` | `omega`, `piers` |",
                    ]) + "\n",
                },
            )
            gh = ws / ".github"
            _init_git_repo(
                gh,
                {
                    "profile/README.md": "\n".join([
                        "| Repository | Channel(s) |",
                        "| :--- | :--- |",
                        "| **[repository.kanso](https://example.com)** | `repo` |",
                        "| **[resource.images.studios.kanso.coloured](https://example.com)** | `repo` |",
                        "| **[resource.images.studios.kanso.white](https://example.com)** | `repo` |",
                        "| **[plugin.video.kanso](https://example.com)** | `omega` |",  # intentionally missing piers!
                        "| **[service.kanso.gatecrasher](https://example.com)** | `omega`, `piers` |",
                    ]) + "\n",
                },
            )
            tracked = {
                "repository.kanso": set(vke.git_tracked_files(rk)),
                "development.kanso": set(vke.git_tracked_files(dev)),
                ".github": set(vke.git_tracked_files(gh)),
            }
            report = vke.GateReport()
            vke.check_channel_matrix(ws, tracked, report)
            self.assertEqual(len(report.failures), 1, report.failures)
            self.assertIn(".github/profile/README.md plugin.video.kanso", report.failures[0])

    def test_skill_frontmatter_licenses_size_and_strings_po(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            dev = ws / "development.kanso"
            _init_git_repo(
                dev,
                {
                    "AGENTS.md": "a" * 20_000,  # > 19,500 soft warn, < 22,000 hard
                    "WORKSPACE_AGENTS.md": "b" * 23_000,  # > 22,000 hard fail
                    ".agents/skills/good/SKILL.md": "---\nname: good\ndescription: Use when testing.\n---\nBody\n",
                    ".agents/skills/no_desc/SKILL.md": "---\nname: no_desc\n---\nBody\n",
                    ".agents/skills/bad_fm/SKILL.md": "---\nname: unclosed\nBody\n",
                },
            )
            svc = ws / "service.scraper.kanso"
            _init_git_repo(
                svc,
                {
                    "LICENSE.txt": "GPL\n",
                    "resources/language/resource.language.en_gb/strings.po": "\n".join([
                        'msgid ""',
                        'msgstr ""',
                        '',
                        'msgctxt "#30001"',
                        'msgid "Alpha"',
                        'msgstr ""',
                        '',
                        'msgctxt "#32010"',
                        'msgid "Beta"',
                        'msgstr ""',
                        '',
                        '#~ msgctxt "#30999"',
                        '#~ msgid "Obsolete"',
                    ]) + "\n",
                },
            )
            tracked = {
                "development.kanso": set(vke.git_tracked_files(dev)),
                "service.scraper.kanso": set(vke.git_tracked_files(svc)),
            }
            report = vke.GateReport()
            vke.check_agents_budget(ws, tracked, report)
            vke.check_licenses(ws, tracked, report)
            vke.check_skill_frontmatter(ws, tracked, report)
            po_summary = vke.audit_strings_po(ws, tracked, report)

            self.assertEqual(len(report.warnings), 1)
            self.assertIn("AGENTS.md", report.warnings[0])
            joined_fail = "\n".join(report.failures)
            self.assertIn("WORKSPACE_AGENTS.md", joined_fail)
            self.assertIn("development.kanso missing tracked license", joined_fail)
            self.assertIn("no_desc/SKILL.md", joined_fail)
            self.assertIn("bad_fm/SKILL.md", joined_fail)
            self.assertEqual(po_summary["service.scraper.kanso"]["total"], 2)
            self.assertEqual(po_summary["service.scraper.kanso"]["30k"], 1)
            self.assertEqual(po_summary["service.scraper.kanso"]["32k"], 1)

    def test_zip_exclusion_parity_checks_agent_files_and_dot_gemini(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            gh = ws / ".github"
            _init_git_repo(
                gh,
                {
                    ".github/workflows/reusable-kodi-release.yml": "exclude_dirs = {'.git', '.agents'}\n",
                },
            )
            tracked = {".github": set(vke.git_tracked_files(gh))}
            rep_bad = vke.GateReport()
            vke.check_zip_exclusion_parity(ws, tracked, rep_bad)
            self.assertEqual(len(rep_bad.warnings), 1)
            self.assertIn("AGENTS.md", rep_bad.warnings[0])
            self.assertIn(".gemini", rep_bad.warnings[0])

            (gh / ".github/workflows/reusable-kodi-release.yml").write_text(
                "exclude_dirs = {'.git', '.agents', '.gemini'}\n"
                "exclude_files = {'AGENTS.md', 'WORKSPACE_AGENTS.md', 'AGENTS.local.md'}\n",
                encoding="utf-8",
            )
            rep_ok = vke.GateReport()
            vke.check_zip_exclusion_parity(ws, tracked, rep_ok)
            self.assertEqual(rep_ok.warnings, [])


class TestRepoScopingDocSyncAndWorkflowYaml(unittest.TestCase):
    def test_single_repo_scoping_isolates_target_resolves_symlink_and_logs_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            ws.mkdir()
            dev = ws / "development.kanso"
            _init_git_repo(
                dev,
                {
                    "LICENSE": "GPL-3.0-or-later\n",
                    "AGENTS.md": "# Master Rules\n",
                },
            )
            # Create service.kanso OUTSIDE ws and symlink it into ws (mirrors GitHub Actions reusable CI)
            external_svc = base / "github_workspace_checkout"
            _init_git_repo(
                external_svc,
                {
                    "LICENSE.txt": "GPL-3.0-or-later\n",
                    "addon.xml": '<addon id="service.kanso" version="1.3.5"><extension point="xbmc.service"/></addon>\n',
                    "changelog.txt": "Changelog v1.3.5 (2026-12-19):\n- Sync\n",
                    "AGENTS.md": "# Service Rules\n\nFollow [master](../development.kanso/AGENTS.md).\n",
                },
            )
            os.symlink(external_svc, ws / "service.kanso")

            # Unrelated sibling repo with an intentional portability leak must NOT break --repo service.kanso
            bad_ip = "10." + "13.0.16"
            _init_git_repo(
                ws / "context.kanso",
                {
                    "LICENSE.txt": "GPL\n",
                    "README.md": f"host: {bad_ip}\n",
                },
            )

            report = vke.run_static_gates(ws, repo_filter={"service.kanso"})
            self.assertEqual(report.failures, [], report.failures)
            joined_infos = "\n".join(report.infos)
            self.assertIn("[SKIP] check_channel_matrix", joined_infos)
            self.assertIn("[SKIP] check_rendered_ecosystem_docs", joined_infos)
            self.assertIn("[SKIP] check_zip_exclusion_parity", joined_infos)
            self.assertIn("[SKIP] check_root_router_wiring", joined_infos)

            # CLI --repo passes for clean symlinked target and fails for unknown repo
            self.assertEqual(vke.main(["--workspace-dir", str(ws), "--checks-only", "--repo", "service.kanso"]), 0)
            self.assertEqual(vke.main(["--workspace-dir", str(ws), "--checks-only", "--repo", "does.not.exist"]), 1)

    def test_rendered_ecosystem_docs_gate_detects_stale_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            dev = ws / "development.kanso"
            _init_git_repo(
                dev,
                {
                    "LICENSE": "GPL\n",
                    "README.md": "<!-- ECOSYSTEM-CATALOG:START -->\nstale\n<!-- ECOSYSTEM-CATALOG:END -->\n",
                    "WORKSPACE_AGENTS.md": "<!-- CHANNEL-MATRIX:START -->\nstale\n<!-- CHANNEL-MATRIX:END -->\n",
                },
            )
            tracked = {"development.kanso": set(vke.git_tracked_files(dev))}
            report = vke.GateReport()
            vke.check_rendered_ecosystem_docs(ws, tracked, report)
            self.assertEqual(len(report.failures), 2, report.failures)
            self.assertTrue(all("[DOC-SYNC]" in f for f in report.failures))

    def test_live_doc_sync_skill_frontmatter_and_workflow_yaml_valid(self):
        import yaml

        dev_root = Path(__file__).resolve().parent.parent
        skill_path = dev_root / ".agents" / "skills" / "doc-sync" / "SKILL.md"
        self.assertTrue(skill_path.is_file(), "doc-sync/SKILL.md missing")
        fm = vke.parse_skill_frontmatter(skill_path.read_text(encoding="utf-8"))
        self.assertIsNotNone(fm)
        self.assertEqual(fm.get("name"), "doc-sync")
        self.assertGreaterEqual(len(fm.get("description", "")), 25)

        drift_wf = dev_root / ".github" / "workflows" / "ecosystem-drift.yml"
        self.assertTrue(drift_wf.is_file(), "ecosystem-drift.yml missing")
        parsed_drift = yaml.safe_load(drift_wf.read_text(encoding="utf-8"))
        self.assertIsInstance(parsed_drift, dict)
        audit_steps = parsed_drift["jobs"]["audit"]["steps"]
        audit_step = next(s for s in audit_steps if s.get("id") == "audit")
        self.assertIn("set +e", audit_step["run"])
        self.assertIn("audit_ran=true", audit_step["run"])
        report_step = audit_steps[-1]
        self.assertEqual(report_step["env"]["DRIFT_REPORT_PATH"], "${{ runner.temp }}/drift_report.txt")

        reusable_wf = dev_root.parent / ".github" / ".github" / "workflows" / "reusable-kodi-test.yml"
        if reusable_wf.is_file():
            parsed_reusable = yaml.safe_load(reusable_wf.read_text(encoding="utf-8"))
            self.assertIsInstance(parsed_reusable, dict)
            steps = parsed_reusable["jobs"]["verify"]["steps"]
            doc_step = next(s for s in steps if "Portability" in s.get("name", ""))
            # Ensure zero ${{ ... }} expression interpolation inside the new step's shell run block
            self.assertNotIn("${{", doc_step["run"])
            self.assertIn("PR_BODY", doc_step["env"])

    def test_addon_xml_extension_order_blocks_module_before_primary_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            bad = ws / "service.kanso"
            _init_git_repo(
                bad,
                {
                    "LICENSE.txt": "GPL\n",
                    "addon.xml": (
                        '<addon id="service.kanso" version="1.0.0">'
                        '<extension point="xbmc.python.module" library="resources/lib"/>'
                        '<extension point="xbmc.service" library="service.py"/>'
                        "</addon>\n"
                    ),
                },
            )
            good = ws / "service.kanso.megacloud"
            _init_git_repo(
                good,
                {
                    "LICENSE.txt": "GPL\n",
                    "addon.xml": (
                        '<addon id="service.kanso.megacloud" version="1.0.0">'
                        '<extension point="xbmc.service" library="service.py"/>'
                        '<extension point="xbmc.python.module" library="resources/lib"/>'
                        "</addon>\n"
                    ),
                },
            )
            tracked = {
                "service.kanso": set(vke.git_tracked_files(bad)),
                "service.kanso.megacloud": set(vke.git_tracked_files(good)),
            }
            rep = vke.GateReport()
            vke.check_addon_xml_extension_order(ws, tracked, rep)
            self.assertEqual(len(rep.failures), 1, rep.failures)
            self.assertIn("service.kanso/addon.xml", rep.failures[0])
            self.assertIn("xbmc.python.module", rep.failures[0])

    def test_kodi_addon_checker_uses_branch_skip_deps_on_clean_stage_and_handles_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            ctx = ws / "context.kanso"
            _init_git_repo(
                ctx,
                {
                    "LICENSE.txt": "GPL\n",
                    "AGENTS.md": "# excluded\n",
                    "tests/test_x.py": "pass\n",
                    "addon.xml": '<addon id="context.kanso" version="1.1.0"/>\n',
                },
            )
            tracked = {"context.kanso": set(vke.git_tracked_files(ctx))}
            seen_cmds: list[list[str]] = []
            seen_stage_contents: list[set[str]] = []

            def _fake_run(cmd, **_kwargs):
                seen_cmds.append(list(cmd))
                staged_dir = Path(cmd[-1])
                seen_stage_contents.append({p.name for p in staged_dir.iterdir()})
                return subprocess.CompletedProcess(cmd, 0, "", "")

            rep = vke.GateReport()
            with mock.patch("verify_kanso_ecosystem.shutil.which", return_value="/usr/bin/kodi-addon-checker"):
                with mock.patch("verify_kanso_ecosystem.subprocess.run", side_effect=_fake_run):
                    vke.run_kodi_addon_checker(ws, tracked, rep, branch="piers")

            self.assertEqual(rep.warnings, [])
            self.assertTrue(any("pass (1 add-on(s))" in i for i in rep.infos))
            self.assertEqual(seen_cmds[0][:4], ["/usr/bin/kodi-addon-checker", "--branch", "piers", "--skip-dependency-checks"])
            self.assertNotIn("AGENTS.md", seen_stage_contents[0])
            self.assertNotIn("tests", seen_stage_contents[0])
            self.assertIn("addon.xml", seen_stage_contents[0])

            # Timeout degrades gracefully to warning
            rep_to = vke.GateReport()
            with mock.patch("verify_kanso_ecosystem.shutil.which", return_value="/usr/bin/kodi-addon-checker"):
                with mock.patch(
                    "verify_kanso_ecosystem.subprocess.run",
                    side_effect=subprocess.TimeoutExpired(cmd=["kodi-addon-checker"], timeout=5),
                ):
                    vke.run_kodi_addon_checker(ws, tracked, rep_to, timeout_s=5)
            self.assertEqual(len(rep_to.warnings), 1)
            self.assertIn("timed out", rep_to.warnings[0])

            # Default run_static_gates skips networked kodi-addon-checker unless opt-in
            with mock.patch("verify_kanso_ecosystem.run_kodi_addon_checker") as mock_chk:
                vke.run_static_gates(ws, repo_filter={"context.kanso"})
                mock_chk.assert_not_called()
                vke.run_static_gates(ws, repo_filter={"context.kanso"}, run_kodi_checker=True)
                mock_chk.assert_called_once()


if __name__ == "__main__":
    unittest.main()

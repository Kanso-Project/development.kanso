"""Hermetic offline unit tests for kanso_dashboard.py, release_webext.py, and control-plane workflows."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

_DEV_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = str(_DEV_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import kanso_dashboard as kd  # noqa: E402
import release_webext as rw  # noqa: E402
import verify_kanso_ecosystem as vke  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _init_repo(repo_dir: Path, files: dict[str, str]) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init", "-b", "main")
    _git(repo_dir, "config", "user.name", "Test")
    _git(repo_dir, "config", "user.email", "test@example.com")
    for rel, content in files.items():
        p = repo_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "--no-gpg-sign", "-m", "init")


def _commit_file(repo_dir: Path, rel: str, content: str, msg: str) -> None:
    p = repo_dir / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8", newline="\n")
    _git(repo_dir, "add", rel)
    _git(repo_dir, "commit", "--no-gpg-sign", "-m", msg)


class TestUnreleasedClassification(unittest.TestCase):
    def test_no_tag_returns_not_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo, {"addon.xml": "<addon/>\n"})
            info = kd.classify_unreleased_commits(repo)
            self.assertIsNone(info["latest_tag"])
            self.assertEqual(info["unreleased_total"], 0)
            self.assertFalse(info["release_candidate"])

    def test_clean_at_tag_returns_zero_unreleased(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo, {"addon.xml": "<addon/>\n"})
            _git(repo, "tag", "-a", "v1.0.0", "-m", "Release v1.0.0", "--no-sign")
            info = kd.classify_unreleased_commits(repo)
            self.assertEqual(info["latest_tag"], "v1.0.0")
            self.assertEqual(info["unreleased_total"], 0)
            self.assertFalse(info["release_candidate"])

    def test_docs_and_ci_only_commits_skipped_unless_flag_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo, {"addon.xml": "<addon/>\n", "README.md": "# Hi\n"})
            _git(repo, "tag", "-a", "v1.0.0", "-m", "Release v1.0.0", "--no-sign")
            _commit_file(repo, "README.md", "# Updated\n", "docs: update readme")
            _commit_file(repo, ".github/workflows/ci.yml", "name: CI\n", "ci: add dispatch")
            _commit_file(repo, "docs/GUIDE.md", "# Guide\n", "docs: guide")
            _commit_file(repo, "updates.json", "{}\n", "chore(release): update self-hosted manifest [skip ci]")
            _commit_file(repo, "addon.xml", "<addon version='1.0.0'/>\n", "chore(release): trim <news>")

            info = kd.classify_unreleased_commits(repo, include_docs_only=False)
            self.assertEqual(info["code_commits"], 0)
            self.assertEqual(info["docs_only_commits"], 5)
            self.assertFalse(info["release_candidate"])

            info_inc = kd.classify_unreleased_commits(repo, include_docs_only=True)
            self.assertTrue(info_inc["release_candidate"])
            self.assertEqual(len(info_inc["subjects"]), 5)

    def test_code_commit_marks_repo_as_release_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(repo, {"default.py": "print('v1')\n", "README.md": "# Hi\n"})
            _git(repo, "tag", "-a", "v1.0.0", "-m", "Release v1.0.0", "--no-sign")
            _commit_file(repo, "README.md", "# Updated\n", "docs: tweak")
            _commit_file(repo, "default.py", "print('v2')\n", "fix: runtime bug")

            info = kd.classify_unreleased_commits(repo)
            self.assertEqual(info["code_commits"], 1)
            self.assertEqual(info["docs_only_commits"], 1)
            self.assertTrue(info["release_candidate"])
            self.assertIn("default.py", info["changed_code_files"])
            self.assertIn("fix: runtime bug", info["subjects"])

    def test_channel_tags_reconcile_already_shipped_code_commits(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(
                repo,
                {
                    "addon.xml": '<addon id="service.kanso.megacloud" version="1.0.0"/>\n',
                    "service.py": "v = 1\n",
                    "README.md": "# v1\n",
                },
            )
            _git(repo, "tag", "-a", "v1.0.0", "-m", "v1.0.0", "--no-sign")
            # Land v1.1.0 runtime code on main without creating a bare v1.1.0 tag
            _commit_file(repo, "service.py", "v = 2\n", "feat: v1.1.0 runtime")
            _commit_file(
                repo,
                "addon.xml",
                '<addon id="service.kanso.megacloud" version="1.1.0"/>\n',
                "chore(release): bump 1.1.0",
            )
            # Ship identical runtime code to omega & piers channel branches with channel-suffixed addon.xml
            for ch in ("omega", "piers"):
                _git(repo, "checkout", "-b", ch)
                _commit_file(
                    repo,
                    "addon.xml",
                    f'<addon id="service.kanso.megacloud" version="1.1.0.{ch}.1"/>\n',
                    f"chore(release): {ch}",
                )
                _git(repo, "tag", "-a", f"v1.1.0.{ch}.1", "-m", f"v1.1.0.{ch}.1", "--no-sign")
                _git(repo, "checkout", "main")
            # Add post-release docs/CI-only commits on main
            _commit_file(repo, "README.md", "# v1.1.0\n", "docs: update readme")
            _commit_file(repo, ".github/workflows/ci.yml", "name: CI\n", "ci: dispatch")

            info = kd.classify_unreleased_commits(repo)
            self.assertEqual(info["code_commits"], 0)
            self.assertEqual(info["docs_only_commits"], 2)
            self.assertEqual(info["latest_tag"], "v1.1.0.omega.1")
            self.assertFalse(info["release_candidate"])

            # Once a real runtime code commit lands AFTER channel release, it MUST become a candidate again
            _commit_file(repo, "service.py", "v = 3\n", "fix: post-release hotfix")
            info2 = kd.classify_unreleased_commits(repo)
            self.assertGreater(info2["code_commits"], 0)
            self.assertTrue(info2["release_candidate"])

    def test_partial_channel_release_or_real_addon_xml_change_stays_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            _init_repo(
                repo,
                {
                    "addon.xml": '<addon id="service.kanso.megacloud" version="1.0.0"><requires/></addon>\n',
                    "service.py": "v = 1\n",
                },
            )
            _git(repo, "tag", "-a", "v1.0.0", "-m", "v1.0.0", "--no-sign")
            # Piers stays on v1.0.0.piers.1 (old code)
            _git(repo, "checkout", "-b", "piers")
            _commit_file(
                repo,
                "addon.xml",
                '<addon id="service.kanso.megacloud" version="1.0.0.piers.1"><requires/></addon>\n',
                "chore(release): piers 1.0.0",
            )
            _git(repo, "tag", "-a", "v1.0.0.piers.1", "-m", "v1.0.0.piers.1", "--no-sign")
            _git(repo, "checkout", "main")
            # Main + omega advance to v1.1.0, leaving piers behind
            _commit_file(repo, "service.py", "v = 2\n", "feat: new code")
            _commit_file(
                repo,
                "addon.xml",
                '<addon id="service.kanso.megacloud" version="1.1.0"><requires/></addon>\n',
                "chore(release): 1.1.0",
            )
            _git(repo, "checkout", "-b", "omega")
            _commit_file(
                repo,
                "addon.xml",
                '<addon id="service.kanso.megacloud" version="1.1.0.omega.1"><requires/></addon>\n',
                "chore(release): omega 1.1.0",
            )
            _git(repo, "tag", "-a", "v1.1.0.omega.1", "-m", "v1.1.0.omega.1", "--no-sign")
            _git(repo, "checkout", "main")

            # Piers still lacks service.py v=2 -> MUST remain a release candidate
            info = kd.classify_unreleased_commits(repo)
            self.assertTrue(info["release_candidate"])

            # Even if piers catches up on service.py, a structural addon.xml diff on main must stay candidate
            _git(repo, "checkout", "piers")
            _commit_file(repo, "service.py", "v = 2\n", "feat: piers sync")
            _commit_file(
                repo,
                "addon.xml",
                '<addon id="service.kanso.megacloud" version="1.1.0.piers.1"><requires/></addon>\n',
                "chore(release): piers 1.1.0",
            )
            _git(repo, "tag", "-a", "v1.1.0.piers.1", "-m", "v1.1.0.piers.1", "--no-sign")
            _git(repo, "checkout", "main")
            _commit_file(
                repo,
                "addon.xml",
                '<addon id="service.kanso.megacloud" version="1.1.0"><requires><import addon="xbmc.python"/></requires></addon>\n',
                "fix: add xbmc.python import",
            )
            info_xml = kd.classify_unreleased_commits(repo)
            self.assertTrue(info_xml["release_candidate"])


class TestDashboardRendering(unittest.TestCase):
    def test_render_markdown_handles_drift_failures_and_missing_gh(self):
        snap = {
            "generated_at": "2026-12-20T15:30:00Z",
            "repos": [
                {
                    "repo": "plugin.video.kanso",
                    "kind": "addon",
                    "releasable": True,
                    "present": True,
                    "branch": "main",
                    "dirty": 0,
                    "main_ver": "1.4.6",
                    "channels": {"omega": {"branch": "1.4.6.omega.1", "repo_pin": "1.4.6.omega.1", "cdn": "1.4.5.omega.1"}},
                    "drift": ["omega:cdn(1.4.5.omega.1!=1.4.6.omega.1)"],
                    "unreleased": {"latest_tag": "v1.4.6", "unreleased_total": 1, "code_commits": 1, "docs_only_commits": 0, "release_candidate": True},
                    "latest_ci": {"conclusion": "failure", "url": "https://example.com/run/1"},
                    "open_issues": 2,
                },
                {
                    "repo": "development.kanso",
                    "kind": "governance",
                    "releasable": False,
                    "present": True,
                    "branch": "main",
                    "dirty": 0,
                    "main_ver": "-",
                    "channels": {},
                    "drift": [],
                    "unreleased": {"latest_tag": None, "unreleased_total": 0, "code_commits": 0, "docs_only_commits": 0, "release_candidate": False},
                    "latest_ci": None,
                    "open_issues": None,
                },
            ],
            "hygiene": {"failures": 0, "warnings": 12, "workflow_warnings": 0, "pragmas": 0, "failure_details": []},
            "summary": {
                "total_repos": 2,
                "present_repos": 2,
                "release_candidates": ["plugin.video.kanso"],
                "ci_failures": ["plugin.video.kanso"],
                "cdn_drift": ["plugin.video.kanso"],
                "open_issues": 2,
                "has_attention": True,
            },
        }
        md = kd.render_markdown(snap)
        self.assertIn("Kanso-Project Ecosystem Status Dashboard", md)
        self.assertIn("Ready to Release", md)
        self.assertIn("manual-release.yml", md)
        self.assertIn("omega:cdn(1.4.5.omega.1!=1.4.6.omega.1)", md)
        self.assertIn("https://example.com/run/1", md)
        self.assertIn("workflow=0", md)

    def test_fetch_helpers_degrade_cleanly_without_gh(self):
        with mock.patch("kanso_dashboard.shutil.which", return_value=None):
            self.assertIsNone(kd.fetch_latest_ci_run("plugin.video.kanso"))
            self.assertIsNone(kd.fetch_open_issue_count("plugin.video.kanso"))

    def test_fetch_latest_ci_run_surfaces_failing_workflow_and_ignores_self_in_progress(self):
        runs_payload = {
            "workflow_runs": [
                {
                    "workflow_id": 10,
                    "path": ".github/workflows/ecosystem-dashboard.yml",
                    "name": "Ecosystem Health & Release Monitor",
                    "event": "schedule",
                    "status": "in_progress",
                    "conclusion": None,
                    "html_url": "https://example.com/run/3",
                    "created_at": "2026-12-22T22:46:00Z",
                },
                {
                    "workflow_id": 20,
                    "path": ".github/workflows/project-sync.yml",
                    "name": "Kanso-Project CMS Sync",
                    "event": "schedule",
                    "status": "completed",
                    "conclusion": "success",
                    "html_url": "https://example.com/run/2",
                    "created_at": "2026-12-22T22:00:00Z",
                },
                {
                    "workflow_id": 30,
                    "path": ".github/workflows/ecosystem-drift.yml",
                    "name": "Weekly Ecosystem Documentation & Alignment Drift Audit",
                    "event": "schedule",
                    "status": "completed",
                    "conclusion": "failure",
                    "html_url": "https://example.com/run/1",
                    "created_at": "2026-12-21T16:36:00Z",
                },
            ]
        }
        with mock.patch("kanso_dashboard._gh_api_json", return_value=(True, runs_payload)):
            res = kd.fetch_latest_ci_run("development.kanso")
        self.assertIsNotNone(res)
        self.assertEqual(res["conclusion"], "failure")
        self.assertEqual(res["url"], "https://example.com/run/1")
        self.assertEqual(res["failed_workflows"], ["Weekly Ecosystem Documentation & Alignment Drift Audit"])

        # When all workflows pass (and one is currently in_progress with prior completed success), return success
        green_payload = {
            "workflow_runs": [
                runs_payload["workflow_runs"][0],
                {
                    "workflow_id": 10,
                    "path": ".github/workflows/ecosystem-dashboard.yml",
                    "name": "Ecosystem Health & Release Monitor",
                    "event": "schedule",
                    "status": "completed",
                    "conclusion": "success",
                    "html_url": "https://example.com/run/0",
                    "created_at": "2026-12-22T16:00:00Z",
                },
                runs_payload["workflow_runs"][1],
            ]
        }
        with mock.patch("kanso_dashboard._gh_api_json", return_value=(True, green_payload)):
            res_green = kd.fetch_latest_ci_run("development.kanso")
        self.assertEqual(res_green["conclusion"], "success")
        self.assertNotIn("failed_workflows", res_green)

    def test_fetch_latest_ci_run_ignores_obsolete_reusable_runs_on_dot_github(self):
        dot_gh_payload = {
            "workflow_runs": [
                {
                    "workflow_id": 99,
                    "path": ".github/workflows/ci.yml",
                    "name": "CI",
                    "event": "push",
                    "status": "completed",
                    "conclusion": "success",
                    "html_url": "https://example.com/run/ci",
                    "created_at": "2026-12-22T23:00:00Z",
                },
                {
                    "workflow_id": 44,
                    "path": ".github/workflows/reusable-kodi-release.yml",
                    "name": "Reusable Kodi Add-on Release",
                    "event": "push",
                    "status": "completed",
                    "conclusion": "failure",
                    "html_url": "https://example.com/run/old",
                    "created_at": "2026-12-06T00:45:00Z",
                },
            ]
        }
        with mock.patch("kanso_dashboard._gh_api_json", return_value=(True, dot_gh_payload)):
            res = kd.fetch_latest_ci_run(".github")
        self.assertEqual(res["conclusion"], "success")
        self.assertEqual(res["url"], "https://example.com/run/ci")

        # Only obsolete reusable runs present -> None
        only_obsolete = {"workflow_runs": [dot_gh_payload["workflow_runs"][1]]}
        with mock.patch("kanso_dashboard._gh_api_json", return_value=(True, only_obsolete)):
            self.assertIsNone(kd.fetch_latest_ci_run(".github"))

    def test_is_releasable_repo_filters_governance_and_repository(self):
        self.assertTrue(kd.is_releasable_repo("plugin.video.kanso"))
        self.assertTrue(kd.is_releasable_repo("service.kanso.gatecrasher"))
        self.assertTrue(kd.is_releasable_repo("gatecrasher-webext"))
        self.assertFalse(kd.is_releasable_repo("development.kanso"))
        self.assertFalse(kd.is_releasable_repo(".github"))
        self.assertFalse(kd.is_releasable_repo("repository.kanso"))
        self.assertFalse(kd.is_releasable_repo("kanso-project.github.io"))


class TestReleaseWebext(unittest.TestCase):
    def test_dry_run_does_not_mutate_manifest_or_create_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "development.kanso").mkdir()
            wx = ws / "gatecrasher-webext"
            _init_repo(
                wx,
                {"src/manifest.base.json": json.dumps({"name": "Test", "version": "2.2.3"}, indent=2) + "\n"},
            )
            _git(wx, "tag", "-a", "v2.2.3", "-m", "v2.2.3", "--no-sign")
            rc = rw.main(["--workspace-dir", str(ws), "--bump", "patch", "--skip-tests", "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertEqual(rw.read_manifest_version(wx), "2.2.3")
            tags = subprocess.run(["git", "-C", str(wx), "tag", "-l"], text=True, capture_output=True, check=True).stdout.split()
            self.assertEqual(tags, ["v2.2.3"])

    def test_existing_tag_and_invalid_version_fail_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "development.kanso").mkdir()
            wx = ws / "gatecrasher-webext"
            _init_repo(
                wx,
                {"src/manifest.base.json": json.dumps({"name": "Test", "version": "2.2.3"}, indent=2) + "\n"},
            )
            _git(wx, "tag", "-a", "v2.2.3", "-m", "v2.2.3", "--no-sign")
            self.assertEqual(
                rw.main(["--workspace-dir", str(ws), "--version", "2.2.3", "--skip-tests", "--dry-run"]),
                1,
            )
            self.assertEqual(
                rw.main(["--workspace-dir", str(ws), "--version", "bad-ver", "--skip-tests", "--dry-run"]),
                1,
            )

    def test_no_push_bumps_commits_and_tags_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "development.kanso").mkdir()
            wx = ws / "gatecrasher-webext"
            _init_repo(
                wx,
                {"src/manifest.base.json": json.dumps({"name": "Test", "version": "2.2.3"}, indent=2) + "\n"},
            )
            rc = rw.main(["--workspace-dir", str(ws), "--bump", "minor", "--title", "New feature", "--skip-tests", "--no-push"])
            self.assertEqual(rc, 0)
            self.assertEqual(rw.read_manifest_version(wx), "2.3.0")
            tags = subprocess.run(["git", "-C", str(wx), "tag", "-l"], text=True, capture_output=True, check=True).stdout.split()
            self.assertIn("v2.3.0", tags)


class TestControlPlaneWorkflows(unittest.TestCase):
    def test_new_workflows_parse_and_pass_workflow_linter_with_safe_defaults(self):
        wf_dir = _DEV_ROOT / ".github" / "workflows"
        expected = ("ci.yml", "ecosystem-dashboard.yml", "dispatch-workflows.yml", "manual-release.yml")
        for fname in expected:
            path = wf_dir / fname
            self.assertTrue(path.is_file(), f"Missing {path}")
            text = path.read_text(encoding="utf-8")
            parsed = yaml.safe_load(text)
            self.assertIsInstance(parsed, dict)
            self.assertIn("jobs", parsed)
            issues = vke.lint_workflow_text(f"development.kanso/.github/workflows/{fname}", text)
            self.assertEqual(issues, [], f"Workflow lint issues in {fname}: {issues}")

        dot_gh_ci = _DEV_ROOT.parent / ".github" / ".github" / "workflows" / "ci.yml"
        if dot_gh_ci.is_file():
            text = dot_gh_ci.read_text(encoding="utf-8")
            parsed = yaml.safe_load(text)
            self.assertIsInstance(parsed, dict)
            self.assertIn("jobs", parsed)
            self.assertEqual(vke.lint_workflow_text(".github/.github/workflows/ci.yml", text), [])

        # Verify manual-release.yml and dispatch-workflows.yml default dry_run to true
        rel = yaml.safe_load((wf_dir / "manual-release.yml").read_text(encoding="utf-8"))
        rel_on = rel.get("on", rel.get(True))
        self.assertIs(rel_on["workflow_dispatch"]["inputs"]["dry_run"]["default"], True)
        self.assertEqual(rel_on["workflow_dispatch"]["inputs"]["targets"]["default"], "auto-unreleased")

        disp = yaml.safe_load((wf_dir / "dispatch-workflows.yml").read_text(encoding="utf-8"))
        disp_on = disp.get("on", disp.get(True))
        self.assertIs(disp_on["workflow_dispatch"]["inputs"]["dry_run"]["default"], True)


if __name__ == "__main__":
    unittest.main()

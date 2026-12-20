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
        expected = ("ecosystem-dashboard.yml", "dispatch-workflows.yml", "manual-release.yml")
        for fname in expected:
            path = wf_dir / fname
            self.assertTrue(path.is_file(), f"Missing {path}")
            text = path.read_text(encoding="utf-8")
            parsed = yaml.safe_load(text)
            self.assertIsInstance(parsed, dict)
            self.assertIn("jobs", parsed)
            issues = vke.lint_workflow_text(f"development.kanso/.github/workflows/{fname}", text)
            self.assertEqual(issues, [], f"Workflow lint issues in {fname}: {issues}")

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

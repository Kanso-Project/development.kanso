"""Hermetic offline unit tests for sync_github_org.py (2:1 negative/edge-to-happy ratio)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _workspace  # noqa: E402
import sync_github_org as sgo  # noqa: E402


def _ok_proc(stdout: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=0, stdout=stdout, stderr="")


def _err_proc(stderr: str = "HTTP 500") -> SimpleNamespace:
    return SimpleNamespace(returncode=1, stdout="", stderr=stderr)


def _enabled_repo_json() -> str:
    return json.dumps({
        "security_and_analysis": {
            "secret_scanning": {"status": "enabled"},
            "secret_scanning_push_protection": {"status": "enabled"},
        }
    })


class TestSyncGithubOrg(unittest.TestCase):
    # --- Happy paths ---
    def test_metadata_covers_all_ecosystem_repos_and_reflects_public_dev_and_gatecrasher(self):
        expected = {spec.name for spec in _workspace.ECOSYSTEM_REPOS}
        self.assertEqual(set(sgo.REPO_METADATA.keys()), expected)
        dev_desc = sgo.REPO_METADATA["development.kanso"][0]
        self.assertIn("Public", dev_desc)
        self.assertNotIn("pri" + "vate", dev_desc.lower())
        gc_desc, _, gc_topics = sgo.REPO_METADATA["service.kanso.gatecrasher"]
        self.assertIn("Gatecrasher", gc_desc)
        self.assertIn("kodi-piers", gc_topics)
        wx_desc, _, wx_topics = sgo.REPO_METADATA["gatecrasher-webext"]
        self.assertIn("Gatecrasher", wx_desc)
        self.assertIn("webextension", wx_topics)

    def test_dry_run_makes_zero_subprocess_calls(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return _ok_proc()

        rc = sgo.main(["--sync-security", "--dry-run"], runner=fake_runner)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [])

    def test_sync_security_sends_exact_org_and_per_repo_payloads(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append((cmd, kwargs))
            if len(cmd) >= 5 and cmd[4].startswith("repos/"):
                return _ok_proc(_enabled_repo_json())
            return _ok_proc("{}")

        rc = sgo.main(["--only-security"], runner=fake_runner)
        self.assertEqual(rc, 0)
        # 1 org PATCH + 1 PATCH per registered repo
        self.assertEqual(len(calls), 1 + len(_workspace.ECOSYSTEM_REPOS))
        org_cmd, org_kw = calls[0]
        self.assertEqual(org_cmd[:5], ["gh", "api", "-X", "PATCH", f"orgs/{sgo.ORG}"])
        self.assertEqual(json.loads(org_kw["input"]), sgo.ORG_SECURITY_PAYLOAD)

        repo_targets = []
        for cmd, kw in calls[1:]:
            self.assertEqual(cmd[:4], ["gh", "api", "-X", "PATCH"])
            repo_targets.append(cmd[4])
            self.assertEqual(json.loads(kw["input"]), sgo.REPO_SECURITY_PAYLOAD)
        self.assertEqual(
            set(repo_targets),
            {f"repos/{sgo.ORG}/{spec.name}" for spec in _workspace.ECOSYSTEM_REPOS},
        )

    # --- Negative & edge cases (2:1 ratio) ---
    def test_org_patch_422_is_tolerated_while_all_repos_still_enable(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append(cmd)
            if len(cmd) >= 5 and cmd[4] == f"orgs/{sgo.ORG}":
                return _err_proc("HTTP 422: managed by code security configuration")
            return _ok_proc(_enabled_repo_json())

        rc = sgo.main(["--only-security"], runner=fake_runner)
        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), 1 + len(_workspace.ECOSYSTEM_REPOS))

    def test_repo_security_patch_failure_returns_nonzero_and_continues_remaining_repos(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append(cmd)
            if len(cmd) >= 5 and cmd[4] == f"repos/{sgo.ORG}/service.kanso":
                return _err_proc("HTTP 403 Forbidden")
            if len(cmd) >= 5 and cmd[4].startswith("repos/"):
                return _ok_proc(_enabled_repo_json())
            return _ok_proc("{}")

        rc = sgo.main(["--only-security"], runner=fake_runner)
        self.assertEqual(rc, 1)
        self.assertEqual(len(calls), 1 + len(_workspace.ECOSYSTEM_REPOS))

    def test_repo_security_returning_disabled_status_fails_verification(self):
        def fake_runner(cmd, **kwargs):
            if len(cmd) >= 5 and cmd[4] == f"repos/{sgo.ORG}/development.kanso":
                return _ok_proc(json.dumps({
                    "security_and_analysis": {
                        "secret_scanning": {"status": "enabled"},
                        "secret_scanning_push_protection": {"status": "disabled"},
                    }
                }))
            if len(cmd) >= 5 and cmd[4].startswith("repos/"):
                return _ok_proc(_enabled_repo_json())
            return _ok_proc("{}")

        rc = sgo.main(["--only-security"], runner=fake_runner)
        self.assertEqual(rc, 1)

    def test_skip_labels_updates_repo_metadata_without_label_commands(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append(cmd)
            return _ok_proc()

        rc = sgo.main(["--skip-labels"], runner=fake_runner)
        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), len(_workspace.ECOSYSTEM_REPOS))
        self.assertTrue(all(c[:3] == ["gh", "repo", "edit"] for c in calls))

    def test_metadata_sync_failure_returns_nonzero(self):
        def fake_runner(cmd, **kwargs):
            if cmd[:3] == ["gh", "repo", "edit"] and cmd[3] == f"{sgo.ORG}/development.kanso":
                return _err_proc("HTTP 404")
            return _ok_proc()

        rc = sgo.main(["--skip-labels"], runner=fake_runner)
        self.assertEqual(rc, 1)

    def test_missing_repo_metadata_entry_exits_nonzero_before_calling_gh(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append(cmd)
            return _ok_proc()

        orig = sgo.REPO_METADATA.pop("service.kanso")
        try:
            rc = sgo.main(["--skip-labels"], runner=fake_runner)
            self.assertEqual(rc, 1)
            self.assertEqual(calls, [])
        finally:
            sgo.REPO_METADATA["service.kanso"] = orig


if __name__ == "__main__":
    unittest.main()

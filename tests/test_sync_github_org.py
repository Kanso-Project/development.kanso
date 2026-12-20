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

    def test_standard_labels_are_lean_and_include_priority_critical(self):
        label_names = {name for name, _, _ in sgo.STANDARD_LABELS}
        self.assertIn("priority:critical", label_names)
        self.assertIn("priority:high", label_names)
        for forbidden in ("status:blocked", "status:in-review", "type:bug", "type:concern", "type:perf", "type:release", "type:docs"):
            self.assertNotIn(forbidden, label_names)

    def test_sync_issue_types_updates_creates_and_preserves_existing_ids(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append((cmd, kwargs))
            if cmd[:3] == ["gh", "api", f"orgs/{sgo.ORG}/issue-types"]:
                return _ok_proc(json.dumps([
                    {"id": 101, "name": "Task", "color": "yellow", "description": "A specific piece of work", "is_enabled": True},
                    {"id": 102, "name": "Bug", "color": "gray", "description": "Old desc", "is_enabled": True},
                ]))
            return _ok_proc("{}")

        rc = sgo.main(["--only-issue-types"], runner=fake_runner)
        self.assertEqual(rc, 0)
        # Task unchanged (no PUT), Bug updated via PUT /102, remaining 9 created via POST
        puts = [c for c, _ in calls if len(c) >= 5 and c[3] == "PUT"]
        posts = [c for c, _ in calls if len(c) >= 5 and c[3] == "POST"]
        self.assertEqual(len(puts), 1)
        self.assertIn("/issue-types/102", puts[0][4])
        self.assertEqual(len(posts), 9)

    def test_sync_issue_fields_allows_replacing_zero_use_default_options_and_blocks_in_use(self):
        rest_fields = [
            {
                "id": 49869947,
                "node_id": "IFSS_PRI",
                "name": "Priority",
                "description": "Current importance level assigned to this issue",
                "data_type": "single_select",
                "visibility": "organization_members_only",
                "options": [
                    {"id": 1, "name": "Urgent", "color": "pink", "description": None, "priority": 1},
                    {"id": 2, "name": "High", "color": "red", "description": None, "priority": 2},
                ],
            },
        ]

        def _gql_state(in_use_urgent: bool) -> str:
            issues = []
            if in_use_urgent:
                issues.append({
                    "number": 1,
                    "issueFieldValues": {
                        "nodes": [{
                            "__typename": "IssueFieldSingleSelectValue",
                            "name": "Urgent",
                            "optionId": "IFSSO_1",
                            "field": {"id": "IFSS_PRI", "name": "Priority"},
                        }]
                    },
                })
            return json.dumps({
                "data": {
                    "organization": {
                        "id": "O_ORG",
                        "issueFields": {"nodes": []},
                        "issueTypes": {"nodes": [{"id": "IT_1", "name": "Concern", "pinnedFields": []}]},
                        "repositories": {"nodes": [{"name": "plugin.video.kanso", "issues": {"nodes": issues}}]},
                    }
                }
            })

        # Case 1: in_use_count == 0 -> replaces default Priority options cleanly without --allow-option-delete
        calls_zero = []

        def runner_zero(cmd, **kwargs):
            calls_zero.append((cmd, kwargs))
            if cmd[:3] == ["gh", "api", f"orgs/{sgo.ORG}/issue-fields"]:
                return _ok_proc(json.dumps(rest_fields))
            if cmd[:3] == ["gh", "api", "graphql"]:
                return _ok_proc(_gql_state(in_use_urgent=False))
            return _ok_proc("{}")

        rc1 = sgo.main(["--only-issue-fields"], runner=runner_zero)
        self.assertEqual(rc1, 0)
        patch_calls = [c for c, _ in calls_zero if len(c) >= 5 and c[3] == "PATCH" and "/issue-fields/49869947" in c[4]]
        self.assertEqual(len(patch_calls), 1)

        # Case 2: in_use_count > 0 -> refuses to drop 'Urgent' without --allow-option-delete
        calls_used = []

        def runner_used(cmd, **kwargs):
            calls_used.append((cmd, kwargs))
            if cmd[:3] == ["gh", "api", f"orgs/{sgo.ORG}/issue-fields"]:
                return _ok_proc(json.dumps(rest_fields))
            if cmd[:3] == ["gh", "api", "graphql"]:
                return _ok_proc(_gql_state(in_use_urgent=True))
            return _ok_proc("{}")

        rc2 = sgo.main(["--only-issue-fields"], runner=runner_used)
        self.assertEqual(rc2, 1)
        self.assertFalse(any(len(c) >= 5 and c[3] == "PATCH" and "/issue-fields/49869947" in c[4] for c, _ in calls_used))

        # Case 3: in_use_count > 0 WITH --allow-option-delete -> succeeds
        rc3 = sgo.main(["--only-issue-fields", "--allow-option-delete"], runner=runner_used)
        self.assertEqual(rc3, 0)


if __name__ == "__main__":
    unittest.main()

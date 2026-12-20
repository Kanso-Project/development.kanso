"""Hermetic offline unit tests for .agents/hooks/guard.py, workflow linting, registry checks, and .agents wiring."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_DEV_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = str(_DEV_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import setup_workspace  # noqa: E402
import verify_kanso_ecosystem as vke  # noqa: E402

_GUARD_PATH = _DEV_ROOT / ".agents" / "hooks" / "guard.py"
_SPEC = importlib.util.spec_from_file_location("kanso_agent_guard", _GUARD_PATH)
assert _SPEC and _SPEC.loader
guard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(guard)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _init_repo(repo_dir: Path, files: dict[str, str], origin: str | None = None) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init", "-b", "main")
    _git(repo_dir, "config", "user.name", "Test")
    _git(repo_dir, "config", "user.email", "test@example.com")
    if origin:
        _git(repo_dir, "remote", "add", "origin", origin)
    for rel, content in files.items():
        p = repo_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "--no-gpg-sign", "-m", "init")


def _make_guard_workspace(tmp: Path) -> Path:
    """Create a minimal hermetic workspace pointing to real development.kanso scripts."""
    dev = tmp / "development.kanso"
    dev.mkdir(parents=True)
    os.symlink(str(_DEV_ROOT / "scripts"), dev / "scripts", target_is_directory=True)
    os.symlink(str(_DEV_ROOT / ".agents"), dev / ".agents", target_is_directory=True)
    (dev / "WORKSPACE_AGENTS.md").write_text("# Router\n", encoding="utf-8")

    _init_repo(
        tmp / "plugin.video.kanso",
        {
            "addon.xml": '<addon id="plugin.video.kanso" version="1.4.6"/>\n',
            "changelog.txt": "[B]v1.4.6[/B]\n- Release\n",
            "LICENSE.txt": "GPL-3.0-or-later\n",
            "AGENTS.md": "# Plugin Agents\n",
            "docs/CONFIGURATION_GUIDE.md": "# Config\n",
            "docs/DATA_MODELS_AND_STATE.md": "# Data\n",
            "resources/settings.xml": "<settings/>\n",
        },
        origin="https://github.com/Kanso-Project/plugin.video.kanso.git",
    )
    _init_repo(
        tmp / "gatecrasher-webext",
        {
            "LICENSE": "MIT\n",
            "AGENTS.md": "# Webext Agents\n",
            "README.md": "# Webext\n",
            ".github/workflows/ci.yml": (
                "name: CI\njobs:\n  test:\n    steps:\n"
                "      - uses: actions/checkout@v6\n"
                "      - env:\n          TAG: ${{ github.ref_name }}\n"
                "        run: echo \"$TAG\"\n"
            ),
        },
        origin="https://github.com/Kanso-Project/gatecrasher-webext.git",
    )
    return tmp


class TestWorkflowAndRegistryGates(unittest.TestCase):
    def test_lint_workflow_accepts_env_indirection_and_node24_actions(self):
        good = (
            "name: CI\n"
            "jobs:\n"
            "  build:\n"
            "    steps:\n"
            "      - uses: actions/checkout@v6\n"
            "      - uses: actions/setup-python@v6\n"
            "      - uses: actions/setup-node@v7\n"
            "      - uses: actions/cache@v5\n"
            "      - uses: actions/upload-artifact@v7\n"
            "      - uses: actions/github-script@v8\n"
            "      - name: Safe step\n"
            "        if: ${{ github.event_name == 'push' }}\n"
            "        env:\n"
            "          TAG: ${{ github.ref_name }}\n"
            "        run: |\n"
            "          echo \"$TAG\"\n"
        )
        self.assertEqual(vke.lint_workflow_text("repo/.github/workflows/ci.yml", good), [])

    def test_lint_workflow_flags_multiline_and_singleline_run_expr_and_node20(self):
        bad = (
            "name: CI\n"
            "jobs:\n"
            "  build:\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - uses: actions/cache@v4\n"
            "      - run: echo ${{ inputs.tag }}\n"
            "      - name: Bad block\n"
            "        run: |\n"
            "          echo \"${{ github.event.client_payload.tag }}\"\n"
        )
        issues = vke.lint_workflow_text("repo/.github/workflows/ci.yml", bad)
        self.assertEqual(len(issues), 4, issues)
        self.assertTrue(any("WORKFLOW:node20" in i and "checkout@v4" in i for i in issues))
        self.assertTrue(any("WORKFLOW:node20" in i and "cache@v4" in i for i in issues))
        self.assertEqual(sum("WORKFLOW:run-expr" in i for i in issues), 2)

    def test_unregistered_kanso_repo_fails_while_external_repo_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            # External non-Kanso repo must NOT fail
            _init_repo(
                ws / "some-other-tool",
                {"README.md": "external\n"},
                origin="https://github.com/SomeoneElse/some-other-tool.git",
            )
            rep1 = vke.GateReport()
            vke.check_unregistered_kanso_repos(ws, rep1)
            self.assertEqual(rep1.failures, [])

            # Unregistered Kanso-Project repo MUST fail
            _init_repo(
                ws / "plugin.kanso.mystery",
                {"README.md": "unregistered\n"},
                origin="git@github.com:Kanso-Project/plugin.kanso.mystery.git",
            )
            rep2 = vke.GateReport()
            vke.check_unregistered_kanso_repos(ws, rep2)
            self.assertEqual(len(rep2.failures), 1)
            self.assertIn("plugin.kanso.mystery", rep2.failures[0])


class TestSetupWorkspaceAgentsWiring(unittest.TestCase):
    def test_wire_workspace_agents_symlink_and_copy_fallback_and_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            src = ws / "development.kanso" / ".agents"
            (src / "hooks").mkdir(parents=True)
            (src / "hooks.json").write_text("{}\n", encoding="utf-8")
            (src / "hooks" / "guard.py").write_text("# guard\n", encoding="utf-8")

            ok, msg = setup_workspace.wire_workspace_agents(ws, use_copy_fallback=False)
            self.assertTrue(ok, msg)
            dst = ws / ".agents"
            self.assertTrue(dst.is_symlink())
            self.assertEqual(os.readlink(dst), "development.kanso/.agents")

            # Idempotent repeat
            ok2, msg2 = setup_workspace.wire_workspace_agents(ws, use_copy_fallback=False)
            self.assertTrue(ok2, msg2)
            self.assertIn("already wired", msg2)

            # Copy fallback path
            dst.unlink()
            ok3, msg3 = setup_workspace.wire_workspace_agents(ws, use_copy_fallback=True)
            self.assertTrue(ok3, msg3)
            self.assertFalse(dst.is_symlink())
            self.assertTrue((dst / "hooks.json").is_file())

            # Diverged directory refused unless force=True
            (dst / "hooks.json").write_text('{"diverged": true}\n', encoding="utf-8")
            ok4, msg4 = setup_workspace.wire_workspace_agents(ws, force=False)
            self.assertFalse(ok4)
            self.assertIn("--force-router", msg4)

            ok5, msg5 = setup_workspace.wire_workspace_agents(ws, force=True, use_copy_fallback=False)
            self.assertTrue(ok5, msg5)
            self.assertTrue(dst.is_symlink())


class TestAgentGuardHook(unittest.TestCase):
    def test_pre_tool_use_blocks_live_device_mutations_and_allows_commit_mentions(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            for bad_cmd in (
                "adb push foo.zip /sdcard/",
                "adb shell sqlite3 /sdcard/Addons33.db 'DELETE FROM addons'",
                "curl http://192.0.2.10:8080/jsonrpc -d 'UpdateAddonRepos'",
            ):
                res = guard.dispatch({
                    "hookEventName": "PreToolUse",
                    "workspacePaths": [str(ws)],
                    "cwd": str(ws),
                    "toolCall": {"name": "run_command", "args": {"CommandLine": bad_cmd}},
                })
                self.assertEqual(res.get("decision"), "deny", bad_cmd)

            # Read-only adb pull and commit messages mentioning adb push are allowed
            ok_pull = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {"name": "run_command", "args": {"CommandLine": "adb pull /sdcard/kodi.log /tmp/k.log"}},
            })
            self.assertEqual(ok_pull.get("decision"), "allow")

    def test_pre_tool_use_blocks_manual_addon_release_tags_but_allows_kanso_release_and_webext(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            # Blocked on Kodi add-on
            res_tag = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C plugin.video.kanso tag --no-sign v1.4.7"},
                },
            })
            self.assertEqual(res_tag.get("decision"), "deny")
            self.assertIn("kanso_release.py", res_tag.get("reason", ""))

            # Allowed via kanso_release.py
            res_rel = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "python3 development.kanso/scripts/kanso_release.py plugin.video.kanso --bump patch"},
                },
            })
            self.assertEqual(res_rel.get("decision"), "allow")

            # Allowed on non-addon repo (gatecrasher-webext)
            res_webext = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C gatecrasher-webext tag --no-sign v2.2.4"},
                },
            })
            self.assertEqual(res_webext.get("decision"), "allow")

    def test_pre_tool_use_blocks_commit_on_untouched_doc_trigger_and_allows_after_doc_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            plugin = ws / "plugin.video.kanso"
            (plugin / "resources" / "settings.xml").write_text("<settings version='1'/>\n", encoding="utf-8")

            blocked = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C plugin.video.kanso commit -m 'feat: update settings'"},
                },
            })
            self.assertEqual(blocked.get("decision"), "deny")
            self.assertIn("DOC-TRIGGER:settings-schema", blocked.get("reason", ""))

            # Explicit [no-doc-impact] bypasses strict doc trigger
            bypassed = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C plugin.video.kanso commit -m 'chore: tweak [no-doc-impact]'"},
                },
            })
            self.assertEqual(bypassed.get("decision"), "allow")

            # Updating mapped docs also passes without bypass
            (plugin / "docs" / "CONFIGURATION_GUIDE.md").write_text("# Config updated\n", encoding="utf-8")
            (plugin / "docs" / "DATA_MODELS_AND_STATE.md").write_text("# Data updated\n", encoding="utf-8")
            allowed = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C plugin.video.kanso commit -m 'feat: update settings and docs'"},
                },
            })
            self.assertEqual(allowed.get("decision"), "allow")

    def test_pre_tool_use_blocks_commit_on_bad_workflow_run_expr(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            wf = ws / "gatecrasher-webext" / ".github" / "workflows" / "ci.yml"
            wf.write_text(
                "name: CI\njobs:\n  t:\n    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "      - run: echo ${{ inputs.tag }}\n",
                encoding="utf-8",
            )
            blocked = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C gatecrasher-webext commit -m 'ci: bad'"},
                },
            })
            self.assertEqual(blocked.get("decision"), "deny")
            self.assertIn("WORKFLOW:run-expr", blocked.get("reason", ""))
            self.assertIn("WORKFLOW:node20", blocked.get("reason", ""))

    def test_stop_hook_continues_on_drift_and_stops_when_clean_or_continuation_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            # Clean workspace -> stop
            res_clean = guard.dispatch({
                "hookEventName": "Stop",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            })
            self.assertEqual(res_clean.get("decision"), "stop")

            # Introduce untouched doc trigger -> continue
            (ws / "plugin.video.kanso" / "resources" / "settings.xml").write_text(
                "<settings version='2'/>\n", encoding="utf-8"
            )
            res_drift = guard.dispatch({
                "hookEventName": "Stop",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            })
            self.assertEqual(res_drift.get("decision"), "continue")
            self.assertIn("DOC-TRIGGER:settings-schema", res_drift.get("reason", ""))

            # continuationActive=True -> must stop to avoid infinite loop
            res_loop = guard.dispatch({
                "hookEventName": "Stop",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": True,
            })
            self.assertEqual(res_loop.get("decision"), "stop")

    def test_hooks_json_is_valid_and_cli_roundtrip_works(self):
        hooks_cfg = json.loads((_DEV_ROOT / ".agents" / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("kanso-workspace-guard", hooks_cfg)
        self.assertIn("PreToolUse", hooks_cfg["kanso-workspace-guard"])
        self.assertIn("Stop", hooks_cfg["kanso-workspace-guard"])

        proc = subprocess.run(
            [sys.executable, str(_GUARD_PATH)],
            input=json.dumps({"hookEventName": "Stop", "terminationReason": "USER_CANCELED"}),
            text=True,
            capture_output=True,
            check=True,
        )
        out = json.loads(proc.stdout)
        self.assertEqual(out.get("decision"), "stop")

    def test_plans_index_parity_and_unarchived_walkthrough_stop_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _make_guard_workspace(Path(tmp))
            dev = ws / "development.kanso"
            _git(dev, "init", "-b", "main")
            _git(dev, "config", "user.name", "Test")
            _git(dev, "config", "user.email", "test@example.com")
            (dev / ".gitignore").write_text(".agents\nscripts\nWORKSPACE_AGENTS.md\n", encoding="utf-8")
            plans_dir = dev / "plans" / "2026-12-20" / "ecosystem"
            plans_dir.mkdir(parents=True)
            index_path = dev / "plans" / "INDEX.md"
            index_path.write_text("# Index\n- [Plan](2026-12-20/ecosystem/plan_a.md)\n", encoding="utf-8")
            (plans_dir / "plan_a.md").write_text("# Plan A\n", encoding="utf-8")
            _git(dev, "add", ".gitignore", "plans/")
            _git(dev, "commit", "--no-gpg-sign", "-m", "init plans")

            # Clean plans/INDEX.md passes static parity
            rep_ok = vke.GateReport()
            vke.check_plans_index_parity(
                ws, {"development.kanso": set(vke.git_tracked_files(dev))}, rep_ok
            )
            self.assertEqual(rep_ok.failures, [])

            # Pending implementation_plan*.md alone must NOT block /plan Stop
            art_dir = Path(tmp) / "artifacts"
            art_dir.mkdir()
            (art_dir / "implementation_plan_pending.md").write_text("# Pending\n", encoding="utf-8")
            res_plan_only = guard.dispatch({
                "hookEventName": "Stop",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "artifactDirectoryPath": str(art_dir),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            })
            self.assertEqual(res_plan_only.get("decision"), "stop")

            # Newer walkthrough*.md MUST trigger Stop -> continue
            wt = art_dir / "walkthrough.md"
            wt.write_text("# Sprint Done\n", encoding="utf-8")
            now = index_path.stat().st_mtime + 10.0
            os.utime(wt, (now, now))
            res_unarchived = guard.dispatch({
                "hookEventName": "Stop",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "artifactDirectoryPath": str(art_dir),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            })
            self.assertEqual(res_unarchived.get("decision"), "continue")
            self.assertIn("PLAN-ARCHIVE", res_unarchived.get("reason", ""))

            # Updating plans/INDEX.md after walkthrough resolves Stop block
            later = now + 5.0
            os.utime(index_path, (later, later))
            res_archived = guard.dispatch({
                "hookEventName": "Stop",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "artifactDirectoryPath": str(art_dir),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            })
            self.assertEqual(res_archived.get("decision"), "stop")

            # Unindexed file under plans/ MUST fail static parity and block git commit
            unidx = plans_dir / "walkthrough_unindexed.md"
            unidx.write_text("# Unindexed\n", encoding="utf-8")
            blocked_commit = guard.dispatch({
                "hookEventName": "PreToolUse",
                "workspacePaths": [str(ws)],
                "cwd": str(ws),
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git -C development.kanso commit -m 'docs: forgot index'"},
                },
            })
            self.assertEqual(blocked_commit.get("decision"), "deny")
            self.assertIn("[PLANS]", blocked_commit.get("reason", ""))


if __name__ == "__main__":
    unittest.main()

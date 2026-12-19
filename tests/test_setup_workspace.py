"""Hermetic offline unit tests for _workspace.py, setup_workspace.py, and log-host resolution."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _workspace  # noqa: E402
import audit_onn_logs  # noqa: E402
import setup_workspace  # noqa: E402


def _make_fake_workspace(base: Path) -> Path:
    dev = base / "development.kanso"
    dev.mkdir(parents=True)
    (dev / "WORKSPACE_AGENTS.md").write_text("# Workspace Router\n", encoding="utf-8")
    return base


class TestWorkspaceHelpers(unittest.TestCase):
    def test_resolve_workspace_root_validates_development_kanso(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                _workspace.resolve_workspace_root(root)
            (root / "development.kanso").mkdir()
            self.assertEqual(_workspace.resolve_workspace_root(root), root.resolve())

    def test_resolve_workspace_root_env_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            with mock.patch.dict(os.environ, {"KANSO_WORKSPACE_DIR": str(root)}, clear=False):
                self.assertEqual(_workspace.resolve_workspace_root(), root.resolve())

    def test_resolve_log_url_and_missing_host_usage(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KANSO_LOG_HOST", None)
            with self.assertRaises(ValueError) as ctx:
                _workspace.resolve_log_url()
            self.assertIn("KANSO_LOG_HOST", str(ctx.exception))
            self.assertIn("--host", str(ctx.exception))

            self.assertEqual(_workspace.resolve_log_url(host_arg="192.0.2.10"), "http://192.0.2.10:8081/tail")
            self.assertEqual(_workspace.resolve_log_url(host_arg="192.0.2.10:9090"), "http://192.0.2.10:9090/tail")
            self.assertEqual(
                _workspace.resolve_log_url(url_arg="http://192.0.2.10:8081"),
                "http://192.0.2.10:8081/tail",
            )

        with mock.patch.dict(os.environ, {"KANSO_LOG_HOST": "192.0.2.25"}, clear=False):
            self.assertEqual(_workspace.resolve_log_url(), "http://192.0.2.25:8081/tail")

    def test_audit_onn_logs_cli_fails_cleanly_without_host(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KANSO_LOG_HOST", None)
            rc = audit_onn_logs.main(["--offset", "0"])
            self.assertEqual(rc, 1)


class TestSetupWorkspaceRouter(unittest.TestCase):
    def test_posix_symlink_creation_and_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            ok, msg = setup_workspace.wire_workspace_router(root, use_copy_fallback=False)
            self.assertTrue(ok, msg)
            dst = root / "AGENTS.md"
            self.assertTrue(dst.is_symlink())
            self.assertEqual(os.readlink(dst), "development.kanso/WORKSPACE_AGENTS.md")

            ok2, msg2 = setup_workspace.wire_workspace_router(root, use_copy_fallback=False)
            self.assertTrue(ok2, msg2)
            self.assertIn("already wired", msg2)

    def test_dot_slash_symlink_target_is_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            os.symlink("./development.kanso/WORKSPACE_AGENTS.md", root / "AGENTS.md")
            ok, msg = setup_workspace.wire_workspace_router(root, use_copy_fallback=False)
            self.assertTrue(ok, msg)
            self.assertIn("already wired", msg)

    def test_windows_or_oserror_copy_fallback_and_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            with mock.patch("os.symlink", side_effect=OSError("symlinks disabled")):
                ok, msg = setup_workspace.wire_workspace_router(root, use_copy_fallback=False)
            self.assertTrue(ok, msg)
            self.assertIn("copy fallback", msg)
            dst = root / "AGENTS.md"
            self.assertFalse(dst.is_symlink())
            self.assertEqual(dst.read_text(encoding="utf-8"), "# Workspace Router\n")

            ok2, msg2 = setup_workspace.wire_workspace_router(root)
            self.assertTrue(ok2, msg2)
            self.assertIn("byte-identical copy", msg2)

    def test_refuses_diverged_file_unless_force_router(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            dst = root / "AGENTS.md"
            dst.write_text("# Custom local router\n", encoding="utf-8")

            ok, msg = setup_workspace.wire_workspace_router(root, force=False)
            self.assertFalse(ok)
            self.assertIn("--force-router", msg)
            self.assertEqual(dst.read_text(encoding="utf-8"), "# Custom local router\n")

            ok2, msg2 = setup_workspace.wire_workspace_router(root, force=True, use_copy_fallback=False)
            self.assertTrue(ok2, msg2)
            self.assertTrue(dst.is_symlink())
            self.assertEqual(os.readlink(dst), "development.kanso/WORKSPACE_AGENTS.md")

    def test_refuses_wrong_target_and_dangling_symlinks_unless_force_router(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            other = root / "OTHER.md"
            other.write_text("other\n", encoding="utf-8")
            dst = root / "AGENTS.md"

            # Wrong-target existing symlink
            os.symlink("OTHER.md", dst)
            ok, msg = setup_workspace.wire_workspace_router(root, force=False)
            self.assertFalse(ok)
            self.assertIn("--force-router", msg)

            ok_f, msg_f = setup_workspace.wire_workspace_router(root, force=True, use_copy_fallback=False)
            self.assertTrue(ok_f, msg_f)
            self.assertEqual(os.readlink(dst), "development.kanso/WORKSPACE_AGENTS.md")

            # Dangling symlink (dst.exists() is False, dst.is_symlink() is True)
            dst.unlink()
            os.symlink("nonexistent/missing.md", dst)
            self.assertTrue(dst.is_symlink())
            self.assertFalse(dst.exists())

            ok_d, msg_d = setup_workspace.wire_workspace_router(root, force=False)
            self.assertFalse(ok_d)
            self.assertIn("dangling symlink", msg_d)

            ok_df, msg_df = setup_workspace.wire_workspace_router(root, force=True, use_copy_fallback=False)
            self.assertTrue(ok_df, msg_df)
            self.assertEqual(os.readlink(dst), "development.kanso/WORKSPACE_AGENTS.md")

    def test_dry_run_makes_zero_filesystem_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            rc = setup_workspace.main(["--workspace-dir", str(root), "--clone-all", "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertFalse((root / "AGENTS.md").exists())
            self.assertFalse((root / ".github").exists())


class TestSetupWorkspaceCloneAll(unittest.TestCase):
    def test_clone_all_https_skips_existing_and_pages_includes_dot_github(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            (root / "plugin.video.kanso").mkdir()

            calls: list[tuple[list[str], dict]] = []

            def fake_run(cmd, env=None, check=False):
                calls.append((cmd, env or {}))
                return SimpleNamespace(returncode=0)

            summary = setup_workspace.clone_missing_repos(
                root, protocol="https", include_pages=False, shallow=False, runner=fake_run
            )

            self.assertIn("development.kanso", summary["skipped"])
            self.assertIn("plugin.video.kanso", summary["skipped"])
            self.assertIn(".github", summary["cloned"])
            self.assertNotIn("kanso-project.github.io", summary["cloned"])
            self.assertEqual(summary["failed"], [])

            github_cmds = [c for c, _ in calls if c[-1].endswith("/.github")]
            self.assertEqual(len(github_cmds), 1)
            self.assertEqual(github_cmds[0][:3], ["git", "clone", "https://github.com/Kanso-Project/.github.git"])
            for _, env in calls:
                self.assertEqual(env.get("GIT_TERMINAL_PROMPT"), "0")

    def test_clone_all_ssh_shallow_and_include_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            calls: list[list[str]] = []

            def fake_run(cmd, env=None, check=False):
                calls.append(cmd)
                return SimpleNamespace(returncode=0)

            summary = setup_workspace.clone_missing_repos(
                root, protocol="ssh", include_pages=True, shallow=True, runner=fake_run
            )

            self.assertIn("kanso-project.github.io", summary["cloned"])
            self.assertTrue(all("--depth" in c and "1" in c for c in calls))
            self.assertTrue(all(any(arg.startswith("git@github.com:Kanso-Project/") for arg in c) for c in calls))

    def test_partial_clone_failure_is_fail_soft_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_fake_workspace(Path(tmp))
            seen: list[str] = []

            def fake_run(cmd, env=None, check=False):
                repo_name = Path(cmd[-1]).name
                seen.append(repo_name)
                return SimpleNamespace(returncode=128 if repo_name == "service.kanso" else 0)

            with mock.patch("setup_workspace.subprocess.run", side_effect=fake_run):
                rc = setup_workspace.main(["--workspace-dir", str(root), "--clone-all"])

            self.assertEqual(rc, 1)
            self.assertIn("service.kanso", seen)
            self.assertIn("plugin.video.kanso", seen)  # continued after service.kanso failed


if __name__ == "__main__":
    unittest.main()

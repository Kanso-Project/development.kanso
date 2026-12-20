"""Hermetic offline unit tests for render_ecosystem_docs.py (2:1 negative/edge-to-happy)."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import render_ecosystem_docs as red  # noqa: E402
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


def _make_sample_workspace(root: Path, addon_ver: str = "1.2.3") -> None:
    gitmodules = "\n".join([
        '[submodule "repo/resource.images.studios.kanso.coloured"]',
        "\tpath = repo/resource.images.studios.kanso.coloured",
        '[submodule "repo/resource.images.studios.kanso.white"]',
        "\tpath = repo/resource.images.studios.kanso.white",
        '[submodule "omega/plugin.video.kanso"]',
        "\tpath = omega/plugin.video.kanso",
        '[submodule "piers/plugin.video.kanso"]',
        "\tpath = piers/plugin.video.kanso",
        '[submodule "omega/plugin.autowidget.kanso"]',
        "\tpath = omega/plugin.autowidget.kanso",
        '[submodule "piers/plugin.autowidget.kanso"]',
        "\tpath = piers/plugin.autowidget.kanso",
        '[submodule "omega/service.kanso"]',
        "\tpath = omega/service.kanso",
        '[submodule "piers/service.kanso"]',
        "\tpath = piers/service.kanso",
        '[submodule "omega/service.scraper.kanso"]',
        "\tpath = omega/service.scraper.kanso",
        '[submodule "piers/service.scraper.kanso"]',
        "\tpath = piers/service.scraper.kanso",
        '[submodule "omega/context.kanso"]',
        "\tpath = omega/context.kanso",
        '[submodule "piers/context.kanso"]',
        "\tpath = piers/context.kanso",
        '[submodule "omega/service.subtitles.kanso"]',
        "\tpath = omega/service.subtitles.kanso",
        '[submodule "piers/service.subtitles.kanso"]',
        "\tpath = piers/service.subtitles.kanso",
        '[submodule "omega/metadata.anime.kanso"]',
        "\tpath = omega/metadata.anime.kanso",
        '[submodule "piers/metadata.anime.kanso"]',
        "\tpath = piers/metadata.anime.kanso",
        '[submodule "omega/service.kanso.megacloud"]',
        "\tpath = omega/service.kanso.megacloud",
        '[submodule "piers/service.kanso.megacloud"]',
        "\tpath = piers/service.kanso.megacloud",
        '[submodule "omega/service.kanso.gatecrasher"]',
        "\tpath = omega/service.kanso.gatecrasher",
        '[submodule "piers/service.kanso.gatecrasher"]',
        "\tpath = piers/service.kanso.gatecrasher",
    ]) + "\n"

    _init_repo(
        root / "repository.kanso",
        {
            ".gitmodules": gitmodules,
            "repo/repository.kanso/addon.xml": (
                '<addon id="repository.kanso" version="2.0.0">'
                '<extension point="xbmc.addon.repository"/>'
                '<extension point="xbmc.addon.metadata"/>'
                "</addon>\n"
            ),
        },
    )
    # Exact XML extension order matters: xbmc.service MUST stay before xbmc.python.module
    _init_repo(
        root / "service.kanso",
        {
            "addon.xml": (
                f'<addon id="service.kanso" version="{addon_ver}">'
                '<extension point="xbmc.service"/>'
                '<extension point="xbmc.python.module"/>'
                '<extension point="xbmc.addon.metadata"/>'
                "</addon>\n"
            ),
        },
    )
    _init_repo(
        root / "development.kanso",
        {
            "README.md": (
                "# Header Prose\n\n"
                f"{red.CATALOG_START}\nstale\n{red.CATALOG_END}\n\n"
                "## Footer Prose\n"
            ),
            "WORKSPACE_AGENTS.md": (
                "# Router Header\n\n"
                f"{red.MATRIX_START}\nstale\n{red.MATRIX_END}\n\n"
                "Router Footer\n"
            ),
        },
    )
    _init_repo(
        root / ".github",
        {
            "profile/README.md": (
                "# Org Profile\n\n"
                f"{red.MATRIX_START}\nstale\n{red.MATRIX_END}\n\n"
                "Org Footer\n"
            ),
        },
    )


class TestRenderEcosystemDocs(unittest.TestCase):
    # --- Happy paths ---
    def test_write_preserves_prose_exact_extension_order_lf_0644_and_check_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)

            rc = red.main(["--workspace-dir", str(ws), "--write"])
            self.assertEqual(rc, 0)

            readme = (ws / "development.kanso" / "README.md").read_text(encoding="utf-8")
            self.assertIn("# Header Prose", readme)
            self.assertIn("## Footer Prose", readme)
            # Exact XML order preserved: xbmc.service before xbmc.python.module (NOT alphabetical!)
            svc_line = next(ln for ln in readme.splitlines() if "`service.kanso`" in ln)
            self.assertLess(
                svc_line.index("`xbmc.service`"),
                svc_line.index("`xbmc.python.module`"),
                f"Extension points were reordered: {svc_line}",
            )
            # Volatile patch version MUST NOT be rendered into the catalog
            self.assertNotIn("1.2.3", svc_line)

            # Verify LF-only and 0644 permissions on all 3 targets
            for rel in (
                "development.kanso/README.md",
                "development.kanso/WORKSPACE_AGENTS.md",
                ".github/profile/README.md",
            ):
                p = ws / rel
                raw = p.read_bytes()
                self.assertNotIn(b"\r\n", raw)
                self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
                self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o644)

            # Repeat --write is byte-for-byte idempotent, and --check exits 0
            before = {
                rel: (ws / rel).read_bytes()
                for rel in (
                    "development.kanso/README.md",
                    "development.kanso/WORKSPACE_AGENTS.md",
                    ".github/profile/README.md",
                )
            }
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--write"]), 0)
            for rel, prev in before.items():
                self.assertEqual((ws / rel).read_bytes(), prev)
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--check"]), 0)

    def test_patch_version_bump_does_not_cause_check_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws, addon_ver="1.2.3")
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--write"]), 0)

            # Bump addon.xml patch version only; structural output must remain identical
            (ws / "service.kanso" / "addon.xml").write_text(
                '<addon id="service.kanso" version="1.2.4">'
                '<extension point="xbmc.service"/>'
                '<extension point="xbmc.python.module"/>'
                '<extension point="xbmc.addon.metadata"/>'
                "</addon>\n",
                encoding="utf-8",
            )
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--check"]), 0)

    def test_rendered_channel_tables_match_verify_kanso_ecosystem_parser_100_percent(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--write"]), 0)

            tracked = {
                "repository.kanso": set(vke.git_tracked_files(ws / "repository.kanso")),
                "development.kanso": set(vke.git_tracked_files(ws / "development.kanso")),
                ".github": set(vke.git_tracked_files(ws / ".github")),
            }
            report = vke.GateReport()
            vke.check_channel_matrix(ws, tracked, report)
            self.assertEqual(report.failures, [], f"Channel matrix mismatch: {report.failures}")

    # --- Negative & edge cases (2:1 ratio) ---
    def test_check_fails_on_stale_block_without_mutating_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            readme_path = ws / "development.kanso" / "README.md"
            original = readme_path.read_bytes()

            ok, messages = red.sync_workspace_docs(ws, check_only=True)
            self.assertFalse(ok)
            drift_msgs = [m for m in messages if m.startswith("[DRIFT]")]
            self.assertEqual(len(drift_msgs), 3, messages)
            self.assertTrue(any("-stale" in m for m in drift_msgs))
            self.assertEqual(readme_path.read_bytes(), original)
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--check"]), 1)
            self.assertEqual(readme_path.read_bytes(), original)

    def test_missing_marker_pair_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            (ws / "development.kanso" / "README.md").write_text("# No markers here\n", encoding="utf-8")

            ok, messages = red.sync_workspace_docs(ws, check_only=True)
            self.assertFalse(ok)
            self.assertTrue(any("missing marker pair" in m for m in messages), messages)
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--check"]), 1)

    def test_duplicate_marker_fails_cleanly(self):
        text = (
            f"{red.CATALOG_START}\na\n{red.CATALOG_END}\n"
            f"{red.CATALOG_START}\nb\n{red.CATALOG_END}\n"
        )
        with self.assertRaisesRegex(ValueError, "duplicate marker"):
            red.inject_marker_block(text, red.CATALOG_START, red.CATALOG_END, "new", label="README.md")

    def test_inverted_markers_fail_cleanly(self):
        text = f"{red.CATALOG_END}\nmiddle\n{red.CATALOG_START}\n"
        with self.assertRaisesRegex(ValueError, "inverted markers"):
            red.inject_marker_block(text, red.CATALOG_START, red.CATALOG_END, "new", label="README.md")

    def test_malformed_addon_xml_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            (ws / "service.kanso" / "addon.xml").write_text("<addon id='service.kanso' unclosed", encoding="utf-8")

            ok, messages = red.sync_workspace_docs(ws, check_only=True)
            self.assertFalse(ok)
            self.assertTrue(any("[FAIL]" in m for m in messages), messages)
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--check"]), 1)

    def test_mismatched_addon_xml_id_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            (ws / "service.kanso" / "addon.xml").write_text(
                '<addon id="wrong.addon.id" version="1.0.0"/>\n', encoding="utf-8"
            )
            ok, messages = red.sync_workspace_docs(ws, check_only=True)
            self.assertFalse(ok)
            self.assertTrue(any("wrong.addon.id" in m for m in messages), messages)

    def test_uninitialized_submodules_work_via_gitmodules_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            # Confirm omega/ and piers/ directories do NOT exist on disk (uninitialized submodules)
            self.assertFalse((ws / "repository.kanso" / "omega").exists())
            self.assertFalse((ws / "repository.kanso" / "piers").exists())

            channels = red.derive_live_channels(ws / "repository.kanso")
            self.assertEqual(channels["plugin.video.kanso"], ("omega", "piers"))
            self.assertEqual(channels["service.kanso.gatecrasher"], ("omega", "piers"))
            self.assertEqual(channels["repository.kanso"], ("repo",))

    def test_missing_org_profile_file_still_renders_development_kanso_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _make_sample_workspace(ws)
            os.remove(ws / ".github" / "profile" / "README.md")
            rc = red.main(["--workspace-dir", str(ws), "--write"])
            self.assertEqual(rc, 0)
            self.assertEqual(red.main(["--workspace-dir", str(ws), "--check"]), 0)


if __name__ == "__main__":
    unittest.main()

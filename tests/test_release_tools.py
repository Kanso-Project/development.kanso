# -*- coding: utf-8 -*-
"""Offline unit tests for development.kanso/scripts/kanso_release.py and kanso_status.py."""

import os
import sys
import tempfile
import unittest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import kanso_release  # noqa: E402
import kanso_status  # noqa: E402


class TestKansoReleaseHelpers(unittest.TestCase):
    def test_calculate_next_version_patch_minor_major_and_explicit(self):
        self.assertEqual(kanso_release.calculate_next_version("1.3.11", "patch"), "1.3.12")
        self.assertEqual(kanso_release.calculate_next_version("1.3.11", "minor"), "1.4.0")
        self.assertEqual(kanso_release.calculate_next_version("1.3.11", "major"), "2.0.0")
        self.assertEqual(kanso_release.calculate_next_version("1.3.11", "patch", "v2.5.0"), "2.5.0")

    def test_replace_addon_xml_version_preserves_xml_declaration(self):
        raw = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<addon id="plugin.video.kanso" name="Kanso" version="1.3.11" provider-name="Kanso Project">\n'
            '  <requires><import addon="service.kanso" version="1.1.1"/></requires>\n'
            '</addon>\n'
        )
        updated = kanso_release.replace_addon_xml_version(raw, "plugin.video.kanso", "1.3.12")
        self.assertIn('<?xml version="1.0"', updated)
        self.assertIn('version="1.3.12"', updated)
        self.assertIn('addon="service.kanso" version="1.1.1"', updated)

    def test_preserve_channel_imports_keeps_omega_pins_and_updates_news(self):
        main_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<addon id="plugin.autowidget.kanso" name="Kanso AutoWidget" version="1.3.3" provider-name="Kanso">\n'
            '  <requires><import addon="service.kanso" version="1.1.1"/></requires>\n'
            '  <extension point="xbmc.addon.metadata"><news>v1.3.3\n- Fix A</news></extension>\n'
            '</addon>\n'
        )
        omega_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<addon id="plugin.autowidget.kanso" name="Kanso AutoWidget" version="1.3.2.omega.1" provider-name="Kanso">\n'
            '  <requires><import addon="service.kanso" version="1.1.1.omega.1"/></requires>\n'
            '  <extension point="xbmc.addon.metadata"><news>v1.3.2\n- Old</news></extension>\n'
            '</addon>\n'
        )
        merged = kanso_release.preserve_channel_imports(main_xml, omega_xml, "plugin.autowidget.kanso", "1.3.3.omega.1")
        self.assertIn('version="1.3.3.omega.1"', merged)
        self.assertIn('addon="service.kanso" version="1.1.1.omega.1"', merged)
        self.assertIn("v1.3.3\n- Fix A", merged)

    def test_kanso_news_dividers_respect_32_char_limit(self):
        block = kanso_release.format_kanso_news_block("1.3.12", "Streamlined CI & Releases", ["Faster parallel gate"])
        for line in block.splitlines():
            s = line.strip()
            if s and set(s) <= {"=", "-"}:
                self.assertLessEqual(len(s), 32)
        self.assertIn("[B]KANSO v1.3.12[/B]", block)

    def test_update_addon_metadata_files_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "addon.xml"), "w", encoding="utf-8") as fh:
                fh.write(
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<addon id="plugin.video.kanso" name="Kanso" version="1.3.11" provider-name="Kanso"/>\n'
                )
            with open(os.path.join(tmp, "news.txt"), "w", encoding="utf-8") as fh:
                fh.write("========================\n[B]KANSO v1.3.11[/B]\n")
            with open(os.path.join(tmp, "changelog.txt"), "w", encoding="utf-8") as fh:
                fh.write("Changelog v1.3.11 (2026-12-13):\n- Old\n")

            kanso_release.update_addon_metadata_files(
                tmp, "plugin.video.kanso", "1.3.12", "Fast Deploy", ["Item one", "Item two"], "kanso"
            )
            with open(os.path.join(tmp, "addon.xml"), encoding="utf-8") as fh:
                self.assertIn('version="1.3.12"', fh.read())
            with open(os.path.join(tmp, "news.txt"), encoding="utf-8") as fh:
                self.assertIn("[B]KANSO v1.3.12[/B]", fh.read())
            with open(os.path.join(tmp, "changelog.txt"), encoding="utf-8") as fh:
                self.assertIn("Changelog v1.3.12 (", fh.read())

    def test_build_batch_updates_payload_and_dependency_ordering(self):
        payload = kanso_release.build_batch_updates_payload([
            {"addon_id": "plugin.autowidget.kanso", "channel_tags": {"omega": "v1.3.3.omega.1", "piers": "v1.3.3.piers.1"}},
            {"addon_id": "plugin.video.kanso", "channel_tags": {"omega": "v1.3.12.omega.1", "piers": "v1.3.12.piers.1"}},
        ])
        self.assertEqual(len(payload), 4)
        self.assertEqual(payload[0], {"addon_id": "plugin.autowidget.kanso", "channel": "omega", "tag": "v1.3.3.omega.1"})
        self.assertLess(
            kanso_release.ADDON_SPECS["service.kanso"]["order"],
            kanso_release.ADDON_SPECS["plugin.video.kanso"]["order"],
        )

    def test_sync_dependency_imports_updates_companion_pins_for_main_and_channels(self):
        main_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<addon id="plugin.video.kanso" name="Kanso" version="1.3.12" provider-name="Kanso">\n'
            '  <requires>\n'
            '    <import addon="service.kanso" version="1.1.1"/>\n'
            '    <import addon="service.scraper.kanso" version="1.2.2"/>\n'
            '  </requires>\n'
            '</addon>\n'
        )
        omega_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<addon id="plugin.video.kanso" name="Kanso" version="1.3.12.omega.1" provider-name="Kanso">\n'
            '  <requires>\n'
            '    <import addon="service.kanso" version="1.1.1.omega.1"/>\n'
            '    <import addon="service.scraper.kanso" version="1.2.2.omega.1"/>\n'
            '  </requires>\n'
            '</addon>\n'
        )
        updated_main = kanso_release.sync_dependency_imports(
            main_xml, {"service.kanso": "1.1.3", "service.scraper.kanso": "1.2.4"}
        )
        self.assertIn('addon="service.kanso" version="1.1.3"', updated_main)
        self.assertIn('addon="service.scraper.kanso" version="1.2.4"', updated_main)

        merged_omega = kanso_release.preserve_channel_imports(
            updated_main,
            omega_xml,
            "plugin.video.kanso",
            "1.3.13.omega.1",
            dep_versions={"service.kanso": "1.1.3.omega.1", "service.scraper.kanso": "1.2.4.omega.1"},
        )
        self.assertIn('version="1.3.13.omega.1"', merged_omega)
        self.assertIn('addon="service.kanso" version="1.1.3.omega.1"', merged_omega)
        self.assertIn('addon="service.scraper.kanso" version="1.2.4.omega.1"', merged_omega)

    def test_kanso_status_renders_clean_table(self):
        rows = kanso_status.collect_status(include_cdn=False)
        self.assertGreaterEqual(len(rows), 12)
        table = kanso_status.render_table(rows, include_cdn=False)
        self.assertIn("plugin.video.kanso", table)
        self.assertIn("repository.kanso", table)

    def test_run_doc_preflight_invokes_verify_and_render_check(self):
        calls = []

        def fake_runner(cmd, cwd=None, check=True, capture=True):
            calls.append((cmd, cwd))
            return None

        kanso_release.run_doc_preflight(
            ["service.kanso", "plugin.video.kanso"],
            workspace_root="/virtual/ws",
            skip_doc_check=False,
            runner=fake_runner,
        )
        self.assertEqual(len(calls), 2)
        verify_cmd, verify_cwd = calls[0]
        render_cmd, render_cwd = calls[1]
        self.assertEqual(verify_cwd, "/virtual/ws")
        self.assertEqual(render_cwd, "/virtual/ws")
        self.assertTrue(verify_cmd[1].endswith("verify_kanso_ecosystem.py"))
        self.assertIn("--checks-only", verify_cmd)
        self.assertIn("service.kanso", verify_cmd)
        self.assertIn("plugin.video.kanso", verify_cmd)
        self.assertTrue(render_cmd[1].endswith("render_ecosystem_docs.py"))
        self.assertIn("--check", render_cmd)

    def test_run_doc_preflight_failure_blocks_release(self):
        def failing_runner(cmd, cwd=None, check=True, capture=True):
            raise RuntimeError("doc drift detected")

        with self.assertRaisesRegex(RuntimeError, "doc drift detected"):
            kanso_release.run_doc_preflight(
                ["plugin.video.kanso"],
                workspace_root="/virtual/ws",
                skip_doc_check=False,
                runner=failing_runner,
            )

    def test_run_doc_preflight_skip_flag_bypasses_with_warning(self):
        import io
        from contextlib import redirect_stdout

        calls = []

        def fake_runner(cmd, cwd=None, check=True, capture=True):
            calls.append(cmd)

        buf = io.StringIO()
        with redirect_stdout(buf):
            kanso_release.run_doc_preflight(
                ["plugin.video.kanso"],
                workspace_root="/virtual/ws",
                skip_doc_check=True,
                runner=fake_runner,
            )
        self.assertEqual(calls, [])
        self.assertIn("[WARN]", buf.getvalue())
        self.assertIn("--skip-doc-check", buf.getvalue())


if __name__ == "__main__":
    unittest.main()

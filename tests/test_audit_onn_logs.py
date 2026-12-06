"""Unit and AST read-only safety tests for development.kanso/scripts/audit_onn_logs.py."""
import ast
import json
import os
import sys
import tempfile
import unittest

DEV_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SCRIPTS_DIR = os.path.join(DEV_ROOT, 'scripts')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import audit_onn_logs  # noqa: E402


class TestAuditOnnLogs(unittest.TestCase):
    def test_analyze_log_text_and_metrics_out_rollup(self):
        sample_log = "\n".join([
            "2026-12-06 01:05:26 T:1 info <general>: Addon Manager: Found addon: 'plugin.video.kanso v1.0.0.piers.3'",
            "2026-12-06 01:05:26 T:1 info <general>: Addon Manager: Found addon: 'service.kanso.megacloud v1.1.0.piers.1'",
            "2026-12-06 01:06:01 T:1 info <general>: KANSO (1): KANSO_METRIC event=scrape_summary cached_torrents=0 elapsed_ms=4200 embed_grace_s=4",
            "2026-12-06 01:06:02 T:1 info <general>: KANSO (1): KANSO_METRIC event=scrape_summary cached_torrents=3 elapsed_ms=1800 embed_grace_s=0",
            "2026-12-06 01:06:03 T:1 info <general>: KANSO (1): KANSO_METRIC event=zero_wait_hit attempts=1 mal_id=52991 provider=nyaa",
            "2026-12-06 01:06:04 T:1 warning <general>: KANSO (1): KANSO_METRIC event=zero_wait_miss mal_id=100 pruned=2",
            "2026-12-06 01:06:05 T:1 info <general>: KANSO (1): KANSO_METRIC event=failover attempt=1 provider=animetosho reason=curl56 success=true",
            "2026-12-06 01:06:06 T:1 info <general>: KANSO (1): KANSO_METRIC event=route build_ms=150 cache_disc=true content=tvshows ctx=widget delay_ms=0 draw_ms=50 init_ms=300 items=38 ok=true post_ms=0 route=tv_shows/trending_this_year total_ms=500",
        ]) + "\n"

        report = audit_onn_logs.analyze_log_text(sample_log, requested_offset=0)
        self.assertEqual(report['addon_versions']['plugin.video.kanso'], '1.0.0.piers.3')
        self.assertEqual(report['addon_versions']['service.kanso.megacloud'], '1.1.0.piers.1')
        mr = report['metrics_rollup']
        self.assertEqual(mr['total_metric_events'], 6)
        self.assertEqual(mr['scrape_summary']['count'], 2)
        self.assertEqual(mr['zero_wait'], {'hits': 1, 'misses': 1, 'hit_rate_pct': 50.0})
        self.assertEqual(mr['route_timing']['count'], 1)
        self.assertEqual(mr['route_timing']['widget_count'], 1)

        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = os.path.join(tmpdir, 'onn.log')
            metrics_jsonl = os.path.join(tmpdir, 'metrics.jsonl')
            with open(log_file, 'w', encoding='utf-8') as f:
                f.write(sample_log)
            rc = audit_onn_logs.main(['--input', log_file, '--offset', '0', '--metrics-out', metrics_jsonl])
            self.assertEqual(rc, 0)
            with open(metrics_jsonl, 'r', encoding='utf-8') as mf:
                rows = [json.loads(ln) for ln in mf if ln.strip()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['metrics_rollup']['total_metric_events'], 6)

    def test_timestamp_cursor_survives_log_rotation(self):
        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False, encoding='utf-8') as tf:
            tf.write(
                '| Field | Value |\n|---|---|\n'
                '| Log session started | 2026-12-01 11:15:03 |\n'
                '| **Last line reviewed** | **2026-12-01 14:00:00.500** |\n'
                '| **Next review offset** | **50000** |\n'
            )
            concerns_path = tf.name
        try:
            self.assertEqual(audit_onn_logs.read_concerns_last_reviewed(concerns_path), '2026-12-01 14:00:00.500')
            log_text = (
                '2026-12-01 13:59:59.000 T:1 error <general>: KANSO (1): old error before cursor\n'
                '2026-12-01 14:00:00.500 T:1 error <general>: KANSO (1): exact boundary line\n'
                '2026-12-01 14:00:00.501 T:2 info <general>: KANSO (2): new line after cursor\n'
            )
            rep = audit_onn_logs.analyze_log_text(log_text, requested_offset=0, since_timestamp='2026-12-01 14:00:00.500')
            self.assertEqual(rep['counts']['otaku_errors'], 0)
            self.assertEqual(rep['total_lines'], 1)
            self.assertEqual(rep['last_timestamp'], '2026-12-01 14:00:00.501')
        finally:
            if os.path.exists(concerns_path):
                os.remove(concerns_path)

    def test_audit_onn_logs_strictly_read_only_ast(self):
        audit_path = os.path.join(SCRIPTS_DIR, 'audit_onn_logs.py')
        with open(audit_path, 'r', encoding='utf-8') as f:
            tree = ast.parse(f.read(), filename=audit_path)

        forbidden_modules = {'subprocess', 'socket', 'ftplib', 'telnetlib', 'paramiko'}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split('.')[0], forbidden_modules)
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split('.')[0], forbidden_modules)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == 'urlopen':
                    has_timeout = any(kw.arg == 'timeout' for kw in node.keywords) or len(node.args) >= 3
                    self.assertTrue(has_timeout, f"urlopen missing timeout at line {node.lineno}")
                if node.func.attr == 'Request':
                    for kw in node.keywords:
                        if kw.arg == 'method' and isinstance(kw.value, ast.Constant):
                            self.assertEqual(str(kw.value.value).upper(), 'GET')

    def test_concerns_md_cursor_parseable(self):
        concerns_path = os.path.join(DEV_ROOT, 'docs', 'CONCERNS.md')
        self.assertIsNotNone(audit_onn_logs.read_concerns_offset(concerns_path))
        self.assertIsNotNone(audit_onn_logs.read_concerns_last_reviewed(concerns_path))
        self.assertIsNotNone(audit_onn_logs.read_concerns_session_start(concerns_path))


if __name__ == '__main__':
    unittest.main()

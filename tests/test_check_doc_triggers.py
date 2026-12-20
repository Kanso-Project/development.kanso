"""Hermetic offline unit tests for check_doc_triggers.py & doc_triggers.json (2:1 negative/edge-to-happy)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import check_doc_triggers as cdt  # noqa: E402


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        text=True,
        capture_output=True,
    )
    return proc.stdout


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
    _git(repo_dir, "commit", "--no-gpg-sign", "-m", "initial commit")


def _commit_changes(repo_dir: Path, updates: dict[str, str | None], message: str) -> None:
    for rel, content in updates.items():
        p = repo_dir / rel
        if content is None:
            if p.exists():
                p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8", newline="\n")
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "--no-gpg-sign", "-m", message)


class TestCheckDocTriggers(unittest.TestCase):
    # --- Happy paths ---
    def test_strict_passes_when_triggered_code_and_mapped_doc_both_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "plugin.video.kanso"
            _init_repo(
                repo,
                {
                    "AGENTS.md": "# Rules\n",
                    "docs/ROUTING_AND_UI_MAP.md": "# Routes\n",
                    "resources/lib/routes/search.py": "def run(): pass\n",
                },
            )
            base = _git(repo, "rev-parse", "HEAD").strip()
            _commit_changes(
                repo,
                {
                    "resources/lib/routes/search.py": "def run(): return 1\n",
                    "docs/ROUTING_AND_UI_MAP.md": "# Routes\n- updated\n",
                },
                "feat(routes): update search and docs",
            )
            rc = cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"])
            self.assertEqual(rc, 0)

    def test_strict_passes_for_non_triggered_code_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "plugin.video.kanso"
            _init_repo(repo, {"AGENTS.md": "# Rules\n", "tests/unit/test_demo.py": "x = 1\n"})
            base = _git(repo, "rev-parse", "HEAD").strip()
            _commit_changes(repo, {"tests/unit/test_demo.py": "x = 2\n"}, "test: tweak unit test")
            rc = cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"])
            self.assertEqual(rc, 0)

    def test_recursive_globs_match_kanso_scraper_strings_po_skills_and_gitmodules(self):
        config = cdt.load_trigger_config()
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "demo"
            _init_repo(
                repo,
                {
                    "AGENTS.md": "# Rules\n",
                    "README.md": "# Readme\n",
                    "docs/CONFIGURATION_GUIDE.md": "# Config\n",
                    "python/lib/kanso_scraper/deep/cleaner.py": "a = 1\n",
                    "resources/language/resource.language.en_gb/strings.po": 'msgctxt "#30001"\n',
                    ".agents/skills/doc-sync/SKILL.md": "---\nname: doc-sync\n---\n",
                    ".gitmodules": '[submodule "x"]\n',
                },
            )
            hits = cdt.evaluate_triggers(
                repo,
                [
                    "python/lib/kanso_scraper/deep/cleaner.py",
                    "resources/language/resource.language.en_gb/strings.po",
                    ".agents/skills/doc-sync/SKILL.md",
                    ".gitmodules",
                ],
                config,
            )
            by_code: dict[str, set[str]] = {}
            for hit in hits:
                untouched = {d["doc"] for d in hit["docs"] if not d["updated"]}
                for cf in hit["code_files"]:
                    by_code.setdefault(cf, set()).update(untouched)
            self.assertIn("AGENTS.md", by_code["python/lib/kanso_scraper/deep/cleaner.py"])
            self.assertIn("docs/CONFIGURATION_GUIDE.md", by_code["resources/language/resource.language.en_gb/strings.po"])
            self.assertIn("AGENTS.md", by_code[".agents/skills/doc-sync/SKILL.md"])
            self.assertIn("README.md", by_code[".gitmodules"])

    # --- Negative & edge cases (2:1 ratio) ---
    def test_advisory_exits_0_and_strict_exits_1_when_mapped_doc_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "plugin.video.kanso"
            _init_repo(
                repo,
                {
                    "AGENTS.md": "# Rules\n",
                    "docs/CONFIGURATION_GUIDE.md": "# Config\n",
                    "resources/settings.xml": "<settings/>\n",
                },
            )
            base = _git(repo, "rev-parse", "HEAD").strip()
            _commit_changes(repo, {"resources/settings.xml": "<settings><setting id='a'/></settings>\n"}, "feat: add setting")

            self.assertEqual(cdt.main(["--repo", str(repo), "--base", base, "--mode", "advisory"]), 0)
            self.assertEqual(cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"]), 1)

    def test_no_doc_impact_in_earlier_commit_of_multi_commit_range_bypasses_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "service.kanso"
            _init_repo(
                repo,
                {
                    "AGENTS.md": "# Rules\n",
                    "service.py": "x = 1\n",
                },
            )
            base = _git(repo, "rev-parse", "HEAD").strip()
            # Commit 1 carries [no-doc-impact]; Commit 2 does NOT — multi-commit base..HEAD scan must still find it!
            _commit_changes(repo, {"service.py": "x = 2\n"}, "refactor: internal tweak\n\n[no-doc-impact]")
            _commit_changes(repo, {"service.py": "x = 3\n"}, "refactor: follow-up nit")

            rc = cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"])
            self.assertEqual(rc, 0)

    def test_no_doc_impact_in_pr_body_env_bypasses_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "service.kanso"
            _init_repo(repo, {"AGENTS.md": "# Rules\n", "service.py": "x = 1\n"})
            base = _git(repo, "rev-parse", "HEAD").strip()
            _commit_changes(repo, {"service.py": "x = 2\n"}, "fix: internal timing")

            prev_env = os.environ.get("PR_BODY")
            try:
                os.environ["PR_BODY"] = "Internal refactor only.\n[no-doc-impact]\n"
                self.assertEqual(cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"]), 0)
            finally:
                if prev_env is None:
                    os.environ.pop("PR_BODY", None)
                else:
                    os.environ["PR_BODY"] = prev_env

    def test_nonexistent_mapped_docs_in_minimal_repo_are_ignored_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "minimal.repo"
            # No docs/ROUTING_AND_UI_MAP.md exists in this repo
            _init_repo(repo, {"resources/lib/routes/foo.py": "a = 1\n"})
            base = _git(repo, "rev-parse", "HEAD").strip()
            _commit_changes(repo, {"resources/lib/routes/foo.py": "a = 2\n"}, "fix: route")

            rc = cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"])
            self.assertEqual(rc, 0)

    def test_deleted_and_renamed_files_handled_without_file_not_found_and_no_renames(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "plugin.video.kanso"
            _init_repo(
                repo,
                {
                    "AGENTS.md": "# Rules\n",
                    "docs/ROUTING_AND_UI_MAP.md": "# Routes\n",
                    "resources/lib/routes/old_route.py": "def route():\n    return 'same body' * 10\n",
                },
            )
            base = _git(repo, "rev-parse", "HEAD").strip()
            # Rename route file OUT of routes/ — with --no-renames, old path MUST still trigger!
            _commit_changes(
                repo,
                {
                    "resources/lib/routes/old_route.py": None,
                    "misc/moved_route.py": "def route():\n    return 'same body' * 10\n",
                },
                "refactor: move old route",
            )
            changed = cdt.collect_changed_files(repo, base, working_tree=False)
            self.assertIn("resources/lib/routes/old_route.py", changed)
            self.assertIn("misc/moved_route.py", changed)
            self.assertEqual(cdt.main(["--repo", str(repo), "--base", base, "--mode", "strict"]), 1)

    def test_working_tree_includes_staged_unstaged_and_untracked_non_ignored_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "development.kanso"
            _init_repo(
                repo,
                {
                    ".gitignore": "ignored_dir/\n",
                    "AGENTS.md": "# Master\n",
                    "scripts/SCRIPTS.md": "# Scripts\n",
                    "scripts/existing.py": "x = 1\n",
                },
            )
            # 1. Unstaged modification
            (repo / "scripts" / "existing.py").write_text("x = 2\n", encoding="utf-8")
            # 2. Untracked non-ignored skill file (before git add!)
            skill_p = repo / ".agents" / "skills" / "new-skill" / "SKILL.md"
            skill_p.parent.mkdir(parents=True, exist_ok=True)
            skill_p.write_text("---\nname: new-skill\ndescription: Test.\n---\n", encoding="utf-8")
            # 3. Ignored file must NOT appear
            ign_p = repo / "ignored_dir" / "junk.py"
            ign_p.parent.mkdir(parents=True, exist_ok=True)
            ign_p.write_text("y = 1\n", encoding="utf-8")

            changed = cdt.collect_changed_files(repo, None, working_tree=True)
            self.assertIn("scripts/existing.py", changed)
            self.assertIn(".agents/skills/new-skill/SKILL.md", changed)
            self.assertNotIn("ignored_dir/junk.py", changed)
            self.assertEqual(cdt.main(["--repo", str(repo), "--working-tree", "--mode", "strict"]), 1)

    def test_empty_diff_and_single_commit_repo_degrade_gracefully(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "single.repo"
            _init_repo(repo, {"AGENTS.md": "# Rules\n", "service.py": "x = 1\n"})
            # Only 1 commit, no HEAD~1, no origin/main -> advisory degrades gracefully with exit 0
            self.assertEqual(cdt.main(["--repo", str(repo), "--mode", "advisory"]), 0)
            # Explicit HEAD..HEAD empty diff -> exit 0 even in strict mode
            self.assertEqual(cdt.main(["--repo", str(repo), "--base", "HEAD", "--mode", "strict"]), 0)

    def test_missing_explicit_base_fails_strict_and_degrades_in_advisory(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "single.repo"
            _init_repo(repo, {"AGENTS.md": "# Rules\n", "service.py": "x = 1\n"})
            self.assertEqual(cdt.main(["--repo", str(repo), "--base", "nonexistent-ref", "--mode", "advisory"]), 0)
            self.assertEqual(cdt.main(["--repo", str(repo), "--base", "nonexistent-ref", "--mode", "strict"]), 1)


if __name__ == "__main__":
    unittest.main()

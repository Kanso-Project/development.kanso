#!/usr/bin/env python3
"""Declarative code -> documentation trigger diff guard for Kanso-Project repos.

Compares changed files in a git repository against ``doc_triggers.json`` and reports
which existing documentation files (``AGENTS.md``, ``README.md``, ``docs/*.md``,
``scripts/SCRIPTS.md``) should be reviewed alongside structural code changes.

Usage:
  python3 development.kanso/scripts/check_doc_triggers.py --repo . --working-tree
  python3 development.kanso/scripts/check_doc_triggers.py --repo plugin.video.kanso --base origin/main --mode strict
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parent / "doc_triggers.json"
DEFAULT_BYPASS_TOKEN = "[no-doc-impact]"


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Translate a POSIX glob supporting recursive ``**`` into a compiled regex."""
    pat = pattern.strip().lstrip("./")
    i = 0
    n = len(pat)
    out = ["^"]
    while i < n:
        if pat[i : i + 2] == "**":
            if i + 2 < n and pat[i + 2] == "/":
                out.append("(?:.+/)?")
                i += 3
            else:
                out.append(".*")
                i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def match_glob(rel_path: str, pattern: str) -> bool:
    """Return True if *rel_path* (POSIX forward-slash path) matches glob *pattern*."""
    norm = rel_path.replace("\\", "/").lstrip("./")
    return bool(_glob_to_regex(pattern).match(norm))


def load_trigger_config(config_path: Path = DEFAULT_CONFIG) -> dict:
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("rules"), list):
        raise ValueError(f"Invalid doc_triggers config in {config_path}")
    return raw


def _git(repo_dir: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        text=True,
        capture_output=True,
        check=False,
    )
    return proc.returncode, proc.stdout


def _ref_exists(repo_dir: Path, ref: str) -> bool:
    rc, _ = _git(repo_dir, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return rc == 0


def _has_merge_base(repo_dir: Path, base: str) -> bool:
    rc, _ = _git(repo_dir, "merge-base", base, "HEAD")
    return rc == 0


def resolve_diff_base(repo_dir: Path, explicit_base: str | None) -> tuple[str | None, str | None]:
    """Return ``(base_ref, warning_reason)`` for git diff comparison."""
    if explicit_base:
        if not _ref_exists(repo_dir, explicit_base):
            return None, f"explicit base ref {explicit_base!r} is not present locally"
        if not _has_merge_base(repo_dir, explicit_base):
            return None, f"no common merge-base between {explicit_base!r} and HEAD"
        return explicit_base, None

    for candidate in ("origin/main", "HEAD~1"):
        if _ref_exists(repo_dir, candidate) and _has_merge_base(repo_dir, candidate):
            return candidate, None
    return None, "no origin/main or HEAD~1 merge-base available (initial or shallow checkout)"


def collect_changed_files(
    repo_dir: Path,
    base_ref: str | None,
    *,
    working_tree: bool = False,
) -> list[str]:
    """Collect normalized POSIX paths changed in diff range (with --no-renames) + optional working tree."""
    changed: set[str] = set()

    if base_ref:
        rc, out = _git(repo_dir, "diff", "--name-only", "--no-renames", f"{base_ref}...HEAD")
        if rc == 0:
            for line in out.splitlines():
                if line.strip():
                    changed.add(line.strip())

    if working_tree:
        for cmd in (
            ("diff", "--cached", "--name-only", "--no-renames"),
            ("diff", "--name-only", "--no-renames"),
            ("ls-files", "--others", "--exclude-standard"),
        ):
            rc, out = _git(repo_dir, *cmd)
            if rc == 0:
                for line in out.splitlines():
                    if line.strip():
                        changed.add(line.strip())

    return sorted(changed)


def detect_bypass(
    repo_dir: Path,
    base_ref: str | None,
    bypass_token: str = DEFAULT_BYPASS_TOKEN,
    commit_msg_file: Path | None = None,
    pr_body: str | None = None,
) -> str | None:
    """Return bypass source description if *bypass_token* is present in commit messages or PR body."""
    tok = bypass_token.lower()
    if commit_msg_file and commit_msg_file.is_file():
        if tok in commit_msg_file.read_text(encoding="utf-8", errors="replace").lower():
            return f"commit-msg-file ({commit_msg_file.name})"

    if base_ref:
        rc, out = _git(repo_dir, "log", f"{base_ref}..HEAD", "--pretty=%B")
        if rc == 0 and tok in out.lower():
            return f"git log {base_ref}..HEAD"
    else:
        rc, out = _git(repo_dir, "log", "-1", "--pretty=%B")
        if rc == 0 and tok in out.lower():
            return "git log -1"

    env_body = pr_body if pr_body is not None else os.environ.get("PR_BODY", "")
    if env_body and tok in env_body.lower():
        return "PR_BODY env"

    return None


def evaluate_triggers(
    repo_dir: Path,
    changed_files: list[str],
    config: dict,
) -> list[dict]:
    """Match *changed_files* against rules, keeping only mapped docs that exist in *repo_dir*."""
    changed_set = set(changed_files)
    results: list[dict] = []

    for rule in config.get("rules", []):
        patterns = rule.get("patterns") or []
        candidate_docs = rule.get("docs") or []
        matched_code = [
            f for f in changed_files if any(match_glob(f, pat) for pat in patterns)
        ]
        if not matched_code:
            continue

        # Only trigger doc paths that actually exist on disk in the target repository
        existing_docs = [doc for doc in candidate_docs if (repo_dir / doc).is_file()]
        if not existing_docs:
            continue

        doc_statuses = [
            {"doc": doc, "updated": doc in changed_set}
            for doc in existing_docs
        ]
        results.append({
            "rule_id": rule.get("id", "unnamed"),
            "code_files": matched_code,
            "docs": doc_statuses,
            "any_untouched": any(not d["updated"] for d in doc_statuses),
        })
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check structural code diffs against mapped documentation triggers.")
    parser.add_argument("--repo", default=".", help="Path to target git repository (default: current directory).")
    parser.add_argument("--base", default=None, help="Git base ref (auto-detects origin/main or HEAD~1 if omitted).")
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help="Include staged, unstaged, and untracked non-ignored files alongside git diff.",
    )
    parser.add_argument(
        "--mode",
        choices=("advisory", "strict"),
        default="advisory",
        help="advisory prints warnings and exits 0; strict exits 1 when mapped docs are untouched.",
    )
    parser.add_argument("--commit-msg-file", default=None, help="Optional commit message file to inspect for [no-doc-impact].")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to doc_triggers.json.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo_dir = Path(args.repo).resolve()
    if not (repo_dir / ".git").exists():
        print(f"[ERROR] Target path is not a git repository: {repo_dir}", file=sys.stderr)
        return 1

    try:
        config = load_trigger_config(Path(args.config))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    bypass_token = str(config.get("bypass_token") or DEFAULT_BYPASS_TOKEN)
    base_ref, base_warn = resolve_diff_base(repo_dir, args.base)
    if base_ref is None and not args.working_tree:
        if args.mode == "advisory":
            print(f"[SKIP] Doc trigger check degraded cleanly in advisory mode: {base_warn}")
            return 0
        print(f"[FAIL] Cannot compute strict diff base: {base_warn}", file=sys.stderr)
        return 1

    changed = collect_changed_files(repo_dir, base_ref, working_tree=args.working_tree)
    if not changed:
        print("[OK] No changed files detected; 0 doc triggers fired.")
        return 0

    bypass_src = detect_bypass(
        repo_dir,
        base_ref,
        bypass_token=bypass_token,
        commit_msg_file=Path(args.commit_msg_file) if args.commit_msg_file else None,
    )
    if bypass_src:
        print(f"[BYPASS] {bypass_token} detected in {bypass_src}; skipping doc-trigger enforcement.")
        return 0

    hits = evaluate_triggers(repo_dir, changed, config)
    if not hits:
        print(f"[OK] Scanned {len(changed)} changed file(s); 0 structural doc triggers fired.")
        return 0

    untouched_rules = 0
    for hit in hits:
        print(f"[TRIGGER:{hit['rule_id']}] code: {', '.join(hit['code_files'])}")
        for d in hit["docs"]:
            status = "UPDATED" if d["updated"] else "UNTOUCHED"
            print(f"  - [{status}] {d['doc']}")
        if hit["any_untouched"]:
            untouched_rules += 1

    if untouched_rules == 0:
        print("[OK] All triggered documentation files were updated in the diff.")
        return 0

    if args.mode == "strict":
        print(
            f"[FAIL] {untouched_rules} doc-trigger rule(s) have untouched mapped docs "
            f"(update docs or include {bypass_token} in commit/PR description).",
            file=sys.stderr,
        )
        return 1

    print(
        f"[ADVISORY] {untouched_rules} doc-trigger rule(s) suggest reviewing mapped docs "
        f"(pass --mode strict to enforce, or add {bypass_token} if no doc impact)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

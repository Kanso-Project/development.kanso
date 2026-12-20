#!/usr/bin/env python3
"""Safe version bumper & tagger for Kanso-Project/gatecrasher-webext.

Bumps ``src/manifest.base.json``, validates JS syntax + pytest + pure-Python build,
commits and tags ``vX.Y.Z`` on ``main`` (``--no-gpg-sign`` / ``--no-sign``), and pushes
so ``gatecrasher-webext/.github/workflows/release.yml`` executes AMO/CRX3 signing.

Usage:
  python3 development.kanso/scripts/release_webext.py --bump patch --dry-run
  python3 development.kanso/scripts/release_webext.py --bump minor --title "Release summary"
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _workspace import resolve_workspace_root  # noqa: E402
from kanso_release import calculate_next_version  # noqa: E402

_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def _run(cmd: list[str], cwd: Path, *, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout or ''}\nSTDERR:\n{proc.stderr or ''}"
        )
    return proc


def read_manifest_version(repo_dir: Path) -> str:
    manifest = repo_dir / "src" / "manifest.base.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    ver = str(data.get("version") or "").strip()
    if not _SEMVER_RE.match(ver):
        raise ValueError(f"Invalid manifest version {ver!r} in {manifest}")
    return ver


def write_manifest_version(repo_dir: Path, new_version: str) -> None:
    if not _SEMVER_RE.match(new_version):
        raise ValueError(f"Invalid semantic version {new_version!r}; expected X.Y.Z")
    manifest = repo_dir / "src" / "manifest.base.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["version"] = new_version
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def run_webext_preflight(repo_dir: Path) -> None:
    if shutil.which("node"):
        _run(["node", "--check", "src/popup.js"], cwd=repo_dir)
    if shutil.which("pytest"):
        _run([sys.executable, "-W", "default", "-m", "pytest", "tests"], cwd=repo_dir)
    else:
        _run([sys.executable, "-W", "default", "-m", "unittest", "discover", "tests"], cwd=repo_dir)
    _run([sys.executable, "scripts/build.py"], cwd=repo_dir)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bump, validate, tag, and push gatecrasher-webext releases.")
    parser.add_argument("--workspace-dir", default=None, help="Explicit workspace root containing development.kanso/.")
    parser.add_argument("--bump", choices=("patch", "minor", "major"), default="patch")
    parser.add_argument("--version", dest="explicit_version", default="", help="Explicit X.Y.Z version.")
    parser.add_argument("--title", default="", help="Short release title.")
    parser.add_argument("--skip-tests", action="store_true", help="Skip pre-flight syntax/test/build checks.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned version bump without mutating git.")
    parser.add_argument("--no-push", action="store_true", help="Commit and tag locally without pushing.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    workspace_root = resolve_workspace_root(args.workspace_dir)
    repo_dir = workspace_root / "gatecrasher-webext"
    if not (repo_dir / "src" / "manifest.base.json").is_file():
        print(f"[ERROR] gatecrasher-webext checkout missing at {repo_dir}", file=sys.stderr)
        return 1

    cur_ver = read_manifest_version(repo_dir)
    target_ver = calculate_next_version(cur_ver, args.bump, args.explicit_version or None)
    if not _SEMVER_RE.match(target_ver):
        print(f"[ERROR] Target version {target_ver!r} must match X.Y.Z", file=sys.stderr)
        return 1

    existing_tags = set(_run(["git", "tag", "-l", "v*"], cwd=repo_dir).stdout.split())
    tag_name = f"v{target_ver}"
    if tag_name in existing_tags:
        print(f"[ERROR] Tag {tag_name} already exists in gatecrasher-webext.", file=sys.stderr)
        return 1

    print(f"gatecrasher-webext: v{cur_ver} -> {tag_name}")
    if not args.skip_tests:
        run_webext_preflight(repo_dir)

    if args.dry_run:
        print("[DRY RUN] Pre-flight checks passed; no files, commits, or tags modified.")
        return 0

    _run(["git", "checkout", "main"], cwd=repo_dir)
    write_manifest_version(repo_dir, target_ver)
    _run(["git", "add", "src/manifest.base.json"], cwd=repo_dir)
    summary = args.title.strip() or f"release {tag_name}"
    _run(["git", "commit", "--no-gpg-sign", "-m", f"Release {tag_name}: {summary}"], cwd=repo_dir)
    _run(["git", "tag", "-a", tag_name, "-m", f"Release {tag_name}: {summary}", "--no-sign"], cwd=repo_dir)

    if args.no_push:
        print(f"[--no-push] Created local commit and tag {tag_name}.")
        return 0

    _run(["git", "push", "origin", "main", tag_name], cwd=repo_dir)
    print(f"[OK] Pushed main and {tag_name}; GitHub Actions release.yml will sign & publish.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

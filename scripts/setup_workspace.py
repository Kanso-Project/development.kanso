#!/usr/bin/env python3
"""Bootstrap and maintain a portable Kanso-Project multi-repo workspace.

Default mode wires:
  - ``<workspace-root>/AGENTS.md -> development.kanso/WORKSPACE_AGENTS.md``
  - ``<workspace-root>/.agents -> development.kanso/.agents`` (shared skills & lifecycle guard hooks)
(relative symlinks on POSIX; copy fallback on Windows or symlink OSError).

Pass ``--clone-all`` to clone all missing sibling repositories into
``<workspace-root>/<repo>`` without mutating existing directories.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _workspace import (  # noqa: E402
    AGENTS_DIR_REL_PATH,
    ECOSYSTEM_REPOS,
    ROUTER_REL_PATH,
    clone_url,
    resolve_workspace_root,
)

EXPECTED_ROUTER_TARGET = PurePosixPath(ROUTER_REL_PATH)
EXPECTED_AGENTS_TARGET = PurePosixPath(AGENTS_DIR_REL_PATH)


def _normalize_link_target(raw_target: str) -> PurePosixPath:
    return PurePosixPath(raw_target.replace("\\", "/"))


def wire_workspace_router(
    workspace_root: Path,
    *,
    force: bool = False,
    dry_run: bool = False,
    use_copy_fallback: bool | None = None,
) -> tuple[bool, str]:
    """Idempotently wire ``<workspace-root>/AGENTS.md`` to ``development.kanso/WORKSPACE_AGENTS.md``.

    Returns ``(ok, status_message)``.
    """
    src = workspace_root / EXPECTED_ROUTER_TARGET
    dst = workspace_root / "AGENTS.md"

    if not src.is_file():
        return False, f"Source workspace router missing: {src}"

    # Check is_symlink() BEFORE exists() so dangling symlinks are detected accurately.
    if dst.is_symlink():
        current_target = _normalize_link_target(os.readlink(dst))
        if current_target == EXPECTED_ROUTER_TARGET and dst.exists():
            return True, f"router already wired (symlink -> {ROUTER_REL_PATH})"
        reason = "dangling symlink" if not dst.exists() else f"symlink points to {current_target!s}"
        if not force:
            return (
                False,
                f"Refusing to overwrite existing {dst} ({reason}; expected {ROUTER_REL_PATH}). "
                "Re-run with --force-router to replace it.",
            )
        if dry_run:
            return True, f"[dry-run] would replace {reason} at {dst} -> {ROUTER_REL_PATH}"
        dst.unlink()
    elif dst.exists():
        if dst.is_dir():
            return False, f"Refusing to overwrite directory at {dst}"
        if dst.read_bytes() == src.read_bytes():
            if not force:
                return True, f"router already wired (byte-identical copy of {ROUTER_REL_PATH})"
            if dry_run:
                return True, f"[dry-run] would replace byte-identical copy at {dst} -> {ROUTER_REL_PATH}"
            dst.unlink()
        else:
            if not force:
                return (
                    False,
                    f"Refusing to overwrite diverged file at {dst}. Move machine-specific notes to "
                    "AGENTS.local.md or re-run with --force-router.",
                )
            if dry_run:
                return True, f"[dry-run] would overwrite diverged file at {dst} -> {ROUTER_REL_PATH}"
            dst.unlink()
    elif dry_run:
        return True, f"[dry-run] would wire {dst} -> {ROUTER_REL_PATH}"

    prefer_copy = (os.name == "nt") if use_copy_fallback is None else bool(use_copy_fallback)
    if not prefer_copy:
        try:
            os.symlink(ROUTER_REL_PATH, dst)
            return True, f"wired symlink {dst.name} -> {ROUTER_REL_PATH}"
        except OSError:
            pass

    shutil.copyfile(src, dst)
    try:
        os.chmod(dst, 0o644)
    except OSError:
        pass
    return True, f"wired copy fallback {dst.name} <- {ROUTER_REL_PATH}"


def _tree_snapshot(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def wire_workspace_agents(
    workspace_root: Path,
    *,
    force: bool = False,
    dry_run: bool = False,
    use_copy_fallback: bool | None = None,
) -> tuple[bool, str]:
    """Idempotently wire ``<workspace-root>/.agents`` to ``development.kanso/.agents``.

    Exposes shared Kanso skills (``skills/``) and portable lifecycle guard hooks
    (``hooks.json`` + ``hooks/guard.py``) at the workspace root without modifying
    any machine-local user profile config.
    """
    src = workspace_root / EXPECTED_AGENTS_TARGET
    dst = workspace_root / ".agents"

    if not src.is_dir():
        return True, f"skipped .agents wiring ({AGENTS_DIR_REL_PATH} not present)"

    if dst.is_symlink():
        current_target = _normalize_link_target(os.readlink(dst))
        if current_target == EXPECTED_AGENTS_TARGET and dst.is_dir():
            return True, f"agents dir already wired (symlink -> {AGENTS_DIR_REL_PATH})"
        reason = "dangling symlink" if not dst.exists() else f"symlink points to {current_target!s}"
        if not force:
            return (
                False,
                f"Refusing to overwrite existing {dst} ({reason}; expected {AGENTS_DIR_REL_PATH}). "
                "Re-run with --force-router to replace it.",
            )
        if dry_run:
            return True, f"[dry-run] would replace {reason} at {dst} -> {AGENTS_DIR_REL_PATH}"
        dst.unlink()
    elif dst.exists():
        if not dst.is_dir():
            if not force:
                return (
                    False,
                    f"Refusing to overwrite non-directory file at {dst}. Re-run with --force-router.",
                )
            if dry_run:
                return True, f"[dry-run] would replace file at {dst} -> {AGENTS_DIR_REL_PATH}"
            dst.unlink()
        elif _tree_snapshot(dst) == _tree_snapshot(src):
            if not force:
                return True, f"agents dir already wired (byte-identical copy of {AGENTS_DIR_REL_PATH})"
            if dry_run:
                return True, f"[dry-run] would replace byte-identical copy at {dst} -> {AGENTS_DIR_REL_PATH}"
            shutil.rmtree(dst)
        else:
            if not force:
                return (
                    False,
                    f"Refusing to overwrite diverged directory at {dst}. Re-run with --force-router.",
                )
            if dry_run:
                return True, f"[dry-run] would overwrite diverged directory at {dst} -> {AGENTS_DIR_REL_PATH}"
            shutil.rmtree(dst)
    elif dry_run:
        return True, f"[dry-run] would wire {dst} -> {AGENTS_DIR_REL_PATH}"

    prefer_copy = (os.name == "nt") if use_copy_fallback is None else bool(use_copy_fallback)
    if not prefer_copy:
        try:
            os.symlink(AGENTS_DIR_REL_PATH, dst, target_is_directory=True)
            return True, f"wired symlink {dst.name} -> {AGENTS_DIR_REL_PATH}"
        except OSError:
            pass

    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return True, f"wired copy fallback {dst.name} <- {AGENTS_DIR_REL_PATH}"


def clone_missing_repos(
    workspace_root: Path,
    *,
    protocol: str = "https",
    include_pages: bool = False,
    shallow: bool = False,
    dry_run: bool = False,
    runner=None,
) -> dict[str, list[str]]:
    """Clone all missing sibling repos from ECOSYSTEM_REPOS (fail-soft)."""
    run_fn = runner if runner is not None else subprocess.run
    summary: dict[str, list[str]] = {"cloned": [], "skipped": [], "failed": []}
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}

    for spec in ECOSYSTEM_REPOS:
        if spec.is_pages_cdn and not include_pages:
            continue
        dest = workspace_root / spec.name
        if dest.exists():
            summary["skipped"].append(spec.name)
            continue

        url = clone_url(spec.name, protocol=protocol)
        cmd = ["git", "clone"]
        if shallow:
            cmd.extend(["--depth", "1"])
        cmd.extend([url, str(dest)])

        if dry_run:
            print(f"[dry-run] would clone {spec.name}: {' '.join(cmd)}")
            summary["cloned"].append(spec.name)
            continue

        print(f"[clone] {spec.name} <- {url}")
        proc = run_fn(cmd, env=env, check=False)
        if proc.returncode == 0:
            summary["cloned"].append(spec.name)
        else:
            print(f"[FAIL] git clone failed for {spec.name} (exit {proc.returncode})", file=sys.stderr)
            summary["failed"].append(spec.name)

    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bootstrap a portable Kanso-Project workspace (router symlink + optional sibling clones)."
    )
    parser.add_argument(
        "--workspace-dir",
        default=None,
        help="Explicit workspace root containing development.kanso/ (defaults to KANSO_WORKSPACE_DIR or parent dir).",
    )
    parser.add_argument(
        "--clone-all",
        action="store_true",
        help="Clone all missing Kanso-Project sibling repositories into the workspace root.",
    )
    parser.add_argument(
        "--protocol",
        choices=("https", "ssh"),
        default="https",
        help="Git clone protocol for --clone-all (default: https).",
    )
    parser.add_argument(
        "--include-pages",
        action="store_true",
        help="Also clone the auto-deployed kanso-project.github.io CDN repo during --clone-all.",
    )
    parser.add_argument(
        "--shallow",
        action="store_true",
        help="Pass --depth 1 to git clone during --clone-all.",
    )
    parser.add_argument(
        "--force-router",
        action="store_true",
        help="Replace an existing diverged, wrong-target, or dangling <workspace-root>/AGENTS.md.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actions without creating symlinks, files, or clones.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        workspace_root = resolve_workspace_root(args.workspace_dir)
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    ok, msg = wire_workspace_router(
        workspace_root,
        force=args.force_router,
        dry_run=args.dry_run,
    )
    stream = sys.stdout if ok else sys.stderr
    prefix = "[OK]" if ok else "[ERROR]"
    print(f"{prefix} {msg}", file=stream)
    exit_code = 0 if ok else 1

    a_ok, a_msg = wire_workspace_agents(
        workspace_root,
        force=args.force_router,
        dry_run=args.dry_run,
    )
    a_stream = sys.stdout if a_ok else sys.stderr
    a_prefix = "[OK]" if a_ok else "[ERROR]"
    print(f"{a_prefix} {a_msg}", file=a_stream)
    if not a_ok:
        exit_code = 1

    if args.clone_all:
        summary = clone_missing_repos(
            workspace_root,
            protocol=args.protocol,
            include_pages=args.include_pages,
            shallow=args.shallow,
            dry_run=args.dry_run,
        )
        print(
            f"[SUMMARY] cloned={len(summary['cloned'])} skipped={len(summary['skipped'])} "
            f"failed={len(summary['failed'])}"
        )
        if summary["failed"]:
            print(f"[ERROR] Failed repositories: {', '.join(summary['failed'])}", file=sys.stderr)
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

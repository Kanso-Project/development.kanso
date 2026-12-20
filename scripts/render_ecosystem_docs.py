#!/usr/bin/env python3
"""Marker-driven renderer for cross-repository Kanso-Project catalog & channel tables.

Reads structural metadata exclusively from:
  - ``_workspace.ECOSYSTEM_REPOS`` (single source of truth for all registered org repos)
  - ``repository.kanso/.gitmodules`` (+ ``git ls-tree``) for live ``repo``/``omega``/``piers`` channels
  - Each present add-on's ``addon.xml`` (validated via ``ElementTree``; ``<extension point="...">``
    preserved in exact declaration order for Kodi ``CAddonInfo::MainType()`` semantics)

Intentionally omits volatile patch version numbers from rendered tables so routine
patch releases never cause spurious doc-check failures.

Usage:
  python3 development.kanso/scripts/render_ecosystem_docs.py --write
  python3 development.kanso/scripts/render_ecosystem_docs.py --check
"""

from __future__ import annotations

import argparse
import difflib
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _workspace import (  # noqa: E402
    ECOSYSTEM_REPO_MAP,
    ECOSYSTEM_REPOS,
    GH_ORG,
    RepoSpec,
    read_addon_xml_meta,
    resolve_workspace_root,
)

CATALOG_START = "<!-- ECOSYSTEM-CATALOG:START -->"
CATALOG_END = "<!-- ECOSYSTEM-CATALOG:END -->"
MATRIX_START = "<!-- CHANNEL-MATRIX:START -->"
MATRIX_END = "<!-- CHANNEL-MATRIX:END -->"

CHANNEL_ORDER = ("repo", "omega", "piers")

# Explicit display order for each target table
_DEV_README_ORDER = (
    "development.kanso",
    ".github",
    "repository.kanso",
    "kanso-project.github.io",
    "database.anime.kanso",
    "resource.images.studios.kanso.coloured",
    "resource.images.studios.kanso.white",
    "plugin.autowidget.kanso",
    "service.kanso",
    "service.scraper.kanso",
    "context.kanso",
    "service.subtitles.kanso",
    "metadata.anime.kanso",
    "service.kanso.megacloud",
    "service.kanso.gatecrasher",
    "gatecrasher-webext",
    "plugin.video.kanso",
)

_WORKSPACE_AGENTS_ORDER = (
    "plugin.video.kanso",
    "plugin.autowidget.kanso",
    "service.kanso",
    "service.scraper.kanso",
    "context.kanso",
    "service.subtitles.kanso",
    "metadata.anime.kanso",
    "service.kanso.megacloud",
    "service.kanso.gatecrasher",
    "gatecrasher-webext",
    "repository.kanso",
    "resource.images.studios.kanso.coloured",
    "resource.images.studios.kanso.white",
    "database.anime.kanso",
    "development.kanso",
    ".github",
    "kanso-project.github.io",
)

_ORG_PROFILE_ORDER = (
    "repository.kanso",
    "resource.images.studios.kanso.coloured",
    "resource.images.studios.kanso.white",
    "plugin.video.kanso",
    "plugin.autowidget.kanso",
    "service.kanso",
    "service.scraper.kanso",
    "context.kanso",
    "service.subtitles.kanso",
    "metadata.anime.kanso",
    "service.kanso.megacloud",
    "service.kanso.gatecrasher",
    "gatecrasher-webext",
    "database.anime.kanso",
    "development.kanso",
)


def derive_live_channels(repo_kanso_dir: Path) -> dict[str, tuple[str, ...]]:
    """Derive live repo/omega/piers channels from repository.kanso/.gitmodules + git ls-tree."""
    raw: dict[str, set[str]] = {}
    gitmodules = repo_kanso_dir / ".gitmodules"
    if gitmodules.is_file():
        for line in gitmodules.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\s*path\s*=\s*(repo|omega|piers)/([A-Za-z0-9._-]+)\s*$", line)
            if m:
                raw.setdefault(m.group(2), set()).add(m.group(1))

    for ch in CHANNEL_ORDER:
        proc = subprocess.run(
            ["git", "-C", str(repo_kanso_dir), "ls-tree", "HEAD", f"{ch}/"],
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            continue
        for line in proc.stdout.splitlines():
            if "\t" not in line:
                continue
            path = line.split("\t", 1)[1].strip()
            parts = path.split("/")
            if len(parts) == 2 and parts[0] == ch and parts[1] != "zips":
                raw.setdefault(parts[1], set()).add(ch)

    return {
        addon: tuple(ch for ch in CHANNEL_ORDER if ch in chs)
        for addon, chs in raw.items()
    }


def collect_extension_points(workspace_root: Path) -> dict[str, tuple[str, ...]]:
    """Validate addon.xml for every present add-on repo and return ordered extension points."""
    out: dict[str, tuple[str, ...]] = {}
    for spec in ECOSYSTEM_REPOS:
        if not spec.has_addon_xml:
            continue
        repo_dir = workspace_root / spec.name
        xml_path = repo_dir / spec.addon_xml_rel
        if not xml_path.is_file():
            continue
        meta = read_addon_xml_meta(repo_dir, spec.addon_xml_rel)
        if meta.addon_id != spec.name:
            raise ValueError(
                f"{spec.name}/{spec.addon_xml_rel}: id={meta.addon_id!r} != expected {spec.name!r}"
            )
        out[spec.name] = meta.extension_points
    return out


def _channels_for(spec: RepoSpec, live_channels: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    if spec.name in live_channels:
        return live_channels[spec.name]
    return spec.channels


def _format_channels(channels: tuple[str, ...], sep: str, empty: str) -> str:
    if not channels:
        return empty
    return sep.join(f"`{ch}`" for ch in channels)


def _format_extensions(ext_points: tuple[str, ...]) -> str:
    if not ext_points:
        return ""
    return ", ".join(f"`{pt}`" for pt in ext_points)


def render_dev_readme_catalog(
    live_channels: dict[str, tuple[str, ...]],
    ext_map: dict[str, tuple[str, ...]],
) -> str:
    lines = [
        CATALOG_START,
        "<!-- Generated by scripts/render_ecosystem_docs.py. Do not edit inside these markers by hand. -->",
        "",
        "| Tier | Repository | Channel(s) | Role / Extension Points |",
        "| :--- | :--- | :---: | :--- |",
    ]
    for name in _DEV_README_ORDER:
        spec = ECOSYSTEM_REPO_MAP[name]
        chs = _channels_for(spec, live_channels)
        ch_str = "Releases" if spec.kind in ("data", "webext") else _format_channels(chs, " · ", "—")
        exts = _format_extensions(ext_map.get(name, ()))
        role = f"{spec.summary} ({exts})" if exts else spec.summary
        url = f"https://github.com/{GH_ORG}/{name}"
        lines.append(f"| **{spec.tier}** | [`{name}`]({url}) | {ch_str} | {role} |")
    lines.append(CATALOG_END)
    return "\n".join(lines)


def render_workspace_agents_matrix(live_channels: dict[str, tuple[str, ...]]) -> str:
    lines = [
        MATRIX_START,
        "<!-- Generated by scripts/render_ecosystem_docs.py. Do not edit inside these markers by hand. -->",
        "",
        "| Repository | Channel(s) | Local Paths & Canonical GitHub Links |",
        "| :--- | :--- | :--- |",
    ]
    for name in _WORKSPACE_AGENTS_ORDER:
        spec = ECOSYSTEM_REPO_MAP[name]
        chs = _channels_for(spec, live_channels)
        if spec.channel_label:
            ch_str = spec.channel_label
        else:
            ch_str = _format_channels(chs, ", ", "—")

        gh_base = f"https://github.com/{GH_ORG}/{name}"
        if spec.is_pages_cdn:
            links = f"Auto-deployed by `repository.kanso` ([GitHub]({gh_base})) — read-only"
        elif name == ".github":
            links = f"`.github/profile/README.md` ([GitHub]({gh_base}/blob/main/profile/README.md))"
        else:
            doc_rel = spec.doc_rel or "README.md"
            links = (
                f"`{name}/AGENTS.md` ([GitHub]({gh_base}/blob/main/AGENTS.md)) · "
                f"`{name}/{doc_rel}` ([GitHub]({gh_base}/blob/main/{doc_rel}))"
            )
        lines.append(f"| `{name}` | {ch_str} | {links} |")
    lines.append(MATRIX_END)
    return "\n".join(lines)


def render_org_profile_matrix(live_channels: dict[str, tuple[str, ...]]) -> str:
    lines = [
        MATRIX_START,
        "<!-- Generated by development.kanso/scripts/render_ecosystem_docs.py. Do not edit inside these markers by hand. -->",
        "",
        "| Repository | Channel(s) | Type | Description |",
        "| :--- | :---: | :--- | :--- |",
    ]
    for name in _ORG_PROFILE_ORDER:
        spec = ECOSYSTEM_REPO_MAP[name]
        chs = _channels_for(spec, live_channels)
        if spec.kind in ("data", "webext"):
            ch_str = "Releases"
        elif spec.kind == "governance":
            ch_str = "Governance"
        else:
            ch_str = _format_channels(chs, " · ", "—")
        url = f"https://github.com/{GH_ORG}/{name}"
        desc = spec.profile_summary or spec.summary
        lines.append(f"| **[{name}]({url})** | {ch_str} | {spec.profile_type} | {desc} |")
    lines.append(MATRIX_END)
    return "\n".join(lines)


def inject_marker_block(text: str, start_marker: str, end_marker: str, new_block: str, label: str = "") -> str:
    """Replace the unique START..END marker block, rejecting missing, duplicate, or inverted markers."""
    start_count = text.count(start_marker)
    end_count = text.count(end_marker)
    prefix = f"{label}: " if label else ""

    if start_count == 0 or end_count == 0:
        raise ValueError(f"{prefix}missing marker pair ({start_marker} / {end_marker})")
    if start_count > 1 or end_count > 1:
        raise ValueError(
            f"{prefix}duplicate marker found (start={start_count}, end={end_count} for {start_marker})"
        )

    start_idx = text.index(start_marker)
    end_idx = text.index(end_marker)
    if end_idx < start_idx:
        raise ValueError(f"{prefix}inverted markers ({end_marker} appears before {start_marker})")

    end_after = end_idx + len(end_marker)
    return text[:start_idx] + new_block + text[end_after:]


def render_targets(workspace_root: Path) -> list[tuple[Path, str, str, str]]:
    """Compute (path, start_marker, end_marker, rendered_block) for all present target docs."""
    rk_dir = workspace_root / "repository.kanso"
    live_channels = derive_live_channels(rk_dir) if rk_dir.is_dir() else {}
    ext_map = collect_extension_points(workspace_root)

    targets: list[tuple[Path, str, str, str]] = [
        (
            workspace_root / "development.kanso" / "README.md",
            CATALOG_START,
            CATALOG_END,
            render_dev_readme_catalog(live_channels, ext_map),
        ),
        (
            workspace_root / "development.kanso" / "WORKSPACE_AGENTS.md",
            MATRIX_START,
            MATRIX_END,
            render_workspace_agents_matrix(live_channels),
        ),
    ]
    org_profile = workspace_root / ".github" / "profile" / "README.md"
    if org_profile.is_file():
        targets.append(
            (
                org_profile,
                MATRIX_START,
                MATRIX_END,
                render_org_profile_matrix(live_channels),
            )
        )
    return targets


def sync_workspace_docs(workspace_root: Path, *, check_only: bool = False) -> tuple[bool, list[str]]:
    """Render or check all marker-managed workspace docs.

    Returns ``(ok, messages)``. In ``check_only`` mode, returns ``ok=False`` if any
    block is stale, printing concise unified diffs without mutating files.
    """
    messages: list[str] = []
    stale = False

    try:
        targets = render_targets(workspace_root)
    except (ET.ParseError, ValueError, OSError) as exc:
        return False, [f"[FAIL] {exc}"]

    for path, start_m, end_m, block in targets:
        rel = path.relative_to(workspace_root).as_posix()
        if not path.is_file():
            return False, [f"[FAIL] Target file missing: {rel}"]
        original = path.read_text(encoding="utf-8")
        try:
            updated = inject_marker_block(original, start_m, end_m, block, label=rel)
        except ValueError as exc:
            return False, [f"[FAIL] {exc}"]

        # Strip trailing whitespace per line and enforce single trailing LF
        normalized = "\n".join(ln.rstrip() for ln in updated.splitlines()) + "\n"
        if normalized == original:
            messages.append(f"[OK] {rel} up to date")
            continue

        if check_only:
            stale = True
            diff = "".join(
                difflib.unified_diff(
                    original.splitlines(keepends=True),
                    normalized.splitlines(keepends=True),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                    n=2,
                )
            )
            messages.append(f"[DRIFT] {rel} is out of date (run render_ecosystem_docs.py --write):\n{diff}")
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(normalized)
            os.chmod(path, 0o644)
            messages.append(f"[UPDATED] {rel}")

    return (not stale), messages


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render or verify marker-managed Kanso-Project catalog & channel tables.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Regenerate marker blocks in place (default).")
    mode.add_argument("--check", action="store_true", help="Verify blocks are up to date without writing (exit 1 on drift).")
    parser.add_argument("--workspace-dir", default=None, help="Explicit workspace root containing development.kanso/.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        workspace_root = resolve_workspace_root(args.workspace_dir)
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    ok, messages = sync_workspace_docs(workspace_root, check_only=args.check)
    for msg in messages:
        stream = sys.stderr if msg.startswith(("[FAIL]", "[DRIFT]")) else sys.stdout
        print(msg, file=stream)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

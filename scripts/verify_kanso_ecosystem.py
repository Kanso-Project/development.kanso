#!/usr/bin/env python3
"""Master bottom-up verification, portability, and anti-drift gate for Kanso-Project.

Runs:
  1. Static portability & anti-drift gates across all present editable repositories:
     - Local-path, workstation, and RFC 1918 private-host leak scan (tracked files only)
     - AGENTS.md & WORKSPACE_AGENTS.md byte budget (WARN > 19,500 B, FAIL > 22,000 B)
     - Relative Markdown link integrity (fenced/inline code stripped, directory links supported)
     - Multi-channel matrix parity across repository.kanso (.gitmodules/ls-tree),
       WORKSPACE_AGENTS.md, development.kanso/AGENTS.md, and .github/profile/README.md
     - addon.xml version vs. top changelog header (changelog.txt & CHANGELOG.md)
     - Per-repo LICENSE / LICENSE.txt parity
     - .agents/skills/*/SKILL.md YAML frontmatter validation (name + description)
     - Stateless text-file hygiene (LF, no UTF-8 BOM, mode 0644) on all tracked
       changelog.txt, CHANGELOG.md, LICENSE, and LICENSE.txt files
     - Advisories: root AGENTS.md router wiring, release ZIP exclusion parity,
       strings.po slot utilization, and kodi-addon-checker (when installed)
  2. Per-repository test/lint/compileall verification gates (unless --checks-only).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _workspace import (  # noqa: E402
    AGENTS_DIR_REL_PATH,
    ECOSYSTEM_REPO_MAP,
    ECOSYSTEM_REPOS,
    GH_ORG,
    ROUTER_REL_PATH,
    RepoSpec,
    read_addon_xml_meta,
    resolve_workspace_root,
)
from render_ecosystem_docs import sync_workspace_docs  # noqa: E402
from sync_project_cms import load_schema as load_project_cms_schema  # noqa: E402
from sync_project_cms import validate_schema as validate_project_cms_schema  # noqa: E402

AGENTS_SOFT_BYTES = 19_500
AGENTS_HARD_BYTES = 22_000
ALLOW_PRAGMA = "# portability-lint: " + "allow"

# Build leak patterns from split fragments so this linter never self-flags.
_OCT = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("mnt_sharedroot", re.compile("/mnt/" + "sharedroot")),
    ("home_user", re.compile("/ho" + r"me/[A-Za-z0-9._-]+/")),
    ("macos_users", re.compile("/Us" + r"ers/[A-Za-z0-9._-]+/")),
    ("win_users", re.compile("C:\\\\" + "Us" + "ers\\\\")),
    ("workstation_user", re.compile(r"\b" + "llm" + r"user\b")),
    (
        "rfc1918_ip",
        re.compile(
            rf"(?<![\d.])(?:10\.{_OCT}\.{_OCT}\.{_OCT}"
            rf"|192\.168\.{_OCT}\.{_OCT}"
            rf"|172\.(?:1[6-9]|2\d|3[01])\.{_OCT}\.{_OCT})(?![\d.])"
        ),
    ),
    ("legacy_archive_path", re.compile("RPDevs-" + "Builds/")),
    ("private_dev_repo", re.compile("pri" + r"vate[^\n]{0,40}development\.kanso", re.IGNORECASE)),
)

_FENCE_RE = re.compile(r"(^|\n)([`~]{3,})[^\n]*\n.*?\n\2[ \t]*(?=\n|$)", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_CHANNEL_SUFFIX_RE = re.compile(r"\.(?:omega|piers)\.\d+$")
_ZIP_REQUIRED_EXCLUDES = ("AGENTS.md", "WORKSPACE_AGENTS.md", "AGENTS.local.md", ".agents", ".gemini")
_HYGIENE_BASENAMES = frozenset({"changelog.txt", "CHANGELOG.md", "LICENSE", "LICENSE.txt"})
_MSGCTXT_ID_RE = re.compile(r'^msgctxt\s+"#(\d+)"\s*$')
_RUN_KEY_RE = re.compile(r"^(\s*(?:-\s*)?)run:\s*(.*)$")
_ACTION_USES_RE = re.compile(
    r"uses:\s*(actions/(checkout|setup-python|setup-node|upload-artifact|download-artifact|cache|github-script)@v(\d+))\b"
)
_MIN_NODE24_ACTION_MAJOR: dict[str, int] = {
    "checkout": 6,
    "setup-python": 6,
    "setup-node": 6,
    "upload-artifact": 6,
    "download-artifact": 6,
    "cache": 5,
    "github-script": 8,
}

_CL_PATTERNS = (
    re.compile(r"^\s*##\s*\[\s*v?(\d+\.\d+\.\d+(?:\.(?:omega|piers)\.\d+)?)\s*\]"),
    re.compile(r"^\s*\[B\]\s*v?(\d+\.\d+\.\d+(?:\.(?:omega|piers)\.\d+)?)\s*\[/B\]", re.IGNORECASE),
    re.compile(r"^\s*Changelog\s+v?(\d+\.\d+\.\d+(?:\.(?:omega|piers)\.\d+)?)\b", re.IGNORECASE),
    re.compile(r"^\s*v(\d+\.\d+\.\d+(?:\.(?:omega|piers)\.\d+)?)\b"),
)


@dataclass
class GateReport:
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)
    pragma_count: int = 0

    def ok(self) -> bool:
        return not self.failures


def _git_output(repo_dir: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        text=True,
        capture_output=True,
        check=False,
    )
    return proc.returncode, proc.stdout


def git_tracked_files(repo_dir: Path) -> list[str]:
    rc, out = _git_output(repo_dir, "ls-files")
    if rc != 0:
        return []
    return [line for line in out.splitlines() if line]


def git_tracked_modes(repo_dir: Path) -> list[tuple[str, str]]:
    rc, out = _git_output(repo_dir, "ls-files", "-s")
    if rc != 0:
        return []
    rows: list[tuple[str, str]] = []
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4:
            rows.append((parts[0], parts[3]))
    return rows


def _is_leak_scan_target(rel_path: str) -> bool:
    if rel_path in ("AGENTS.md", "WORKSPACE_AGENTS.md", "README.md", "changelog.txt", "CHANGELOG.md"):
        return True
    if rel_path.startswith("docs/") and rel_path.endswith(".md"):
        return True
    if rel_path.startswith("plans/") and rel_path.endswith(".md"):
        return True
    if rel_path.startswith(".agents/skills/") and rel_path.endswith(".md"):
        return True
    if rel_path.startswith(".agents/hooks/") and rel_path.endswith(".py"):
        return True
    if rel_path == ".agents/hooks.json":
        return True
    if rel_path.startswith("profile/") and rel_path.endswith(".md"):
        return True
    if rel_path.startswith(".github/") and rel_path.endswith((".md", ".yml", ".yaml")):
        return True
    if rel_path.startswith("scripts/") and rel_path.endswith(".py"):
        return True
    if rel_path.startswith("repo/") and rel_path.endswith(("/changelog.txt", "/CHANGELOG.md")):
        return True
    return False


def _is_link_scan_target(rel_path: str) -> bool:
    if rel_path in ("AGENTS.md", "WORKSPACE_AGENTS.md", "README.md"):
        return True
    if rel_path.startswith(("docs/", "profile/")) and rel_path.endswith(".md"):
        return True
    return False


def _iter_active_specs(
    tracked_map: dict[str, set[str]],
    active_repos: set[str] | None = None,
) -> list[RepoSpec]:
    return [
        spec
        for spec in ECOSYSTEM_REPOS
        if not spec.is_pages_cdn
        and spec.name in tracked_map
        and (active_repos is None or spec.name in active_repos)
    ]


def check_portability_leaks(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        for rel in sorted(tracked_map[spec.name]):
            if not _is_leak_scan_target(rel):
                continue
            fpath = repo_dir / rel
            if not fpath.is_file():
                continue
            text = fpath.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines(), 1):
                if ALLOW_PRAGMA in line:
                    report.pragma_count += 1
                    continue
                for label, rx in LEAK_PATTERNS:
                    if rx.search(line):
                        report.failures.append(
                            f"[LEAK:{label}] {spec.name}/{rel}:{lineno}"
                        )


def check_agents_budget(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        for fname in ("AGENTS.md", "WORKSPACE_AGENTS.md"):
            if fname not in tracked_map[spec.name]:
                continue
            fpath = repo_dir / fname
            if not fpath.is_file():
                continue
            size = fpath.stat().st_size
            if size > AGENTS_HARD_BYTES:
                report.failures.append(
                    f"[SIZE] {spec.name}/{fname} is {size:,} B (hard cap {AGENTS_HARD_BYTES:,} B)"
                )
            elif size > AGENTS_SOFT_BYTES:
                report.warnings.append(
                    f"[SIZE] {spec.name}/{fname} is {size:,} B (soft cap {AGENTS_SOFT_BYTES:,} B)"
                )


def _strip_code_from_markdown(text: str) -> str:
    no_fences = _FENCE_RE.sub("\n", text)
    return _INLINE_CODE_RE.sub("", no_fences)


def _target_exists_in_tracked(cand: str, tracked: set[str]) -> bool:
    if not cand:
        return True
    cleaned = cand.rstrip("/")
    if cleaned in tracked:
        return True
    prefix = cleaned + "/"
    return any(item.startswith(prefix) for item in tracked)


def check_relative_links(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        for rel in sorted(tracked_map[spec.name]):
            if not _is_link_scan_target(rel):
                continue
            fpath = repo_dir / rel
            if not fpath.is_file():
                continue
            cleaned = _strip_code_from_markdown(fpath.read_text(encoding="utf-8", errors="replace"))
            base_dir = PurePosixPath(rel).parent
            for raw_target in _MD_LINK_RE.findall(cleaned):
                t = raw_target.strip()
                if not t or t.startswith(("http://", "https://", "mailto:", "#", "file://", "plugin://")):
                    continue
                if t.startswith("<") and ">" in t:
                    t = t[1 : t.index(">")].strip()
                else:
                    t = re.split(r'\s+["\']', t, maxsplit=1)[0].strip()
                t = t.split("#", 1)[0].split("?", 1)[0].strip()
                if not t:
                    continue

                parts = list(base_dir.parts) + list(PurePosixPath(t).parts)
                norm: list[str] = []
                up = 0
                for part in parts:
                    if part in ("", "."):
                        continue
                    if part == "..":
                        if norm:
                            norm.pop()
                        else:
                            up += 1
                    else:
                        norm.append(part)

                if up == 0:
                    cand = "/".join(norm)
                    if not _target_exists_in_tracked(cand, tracked_map[spec.name]):
                        report.failures.append(f"[LINK] {spec.name}/{rel} -> broken relative link {raw_target!r}")
                elif up == 1 and norm and norm[0] in tracked_map:
                    sib = norm[0]
                    cand = "/".join(norm[1:])
                    if not _target_exists_in_tracked(cand, tracked_map[sib]):
                        report.failures.append(f"[LINK] {spec.name}/{rel} -> broken cross-repo link {raw_target!r}")
                else:
                    report.failures.append(f"[LINK] {spec.name}/{rel} -> unresolved link {raw_target!r}")


def derive_live_channels(repo_kanso_dir: Path) -> dict[str, set[str]]:
    """Derive live repo/omega/piers channel map from .gitmodules + git ls-tree (no submodule checkout needed)."""
    channels: dict[str, set[str]] = {}
    gitmodules = repo_kanso_dir / ".gitmodules"
    if gitmodules.is_file():
        for line in gitmodules.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\s*path\s*=\s*(repo|omega|piers)/([A-Za-z0-9._-]+)\s*$", line)
            if m:
                ch, addon_id = m.group(1), m.group(2)
                channels.setdefault(addon_id, set()).add(ch)

    for ch in ("repo", "omega", "piers"):
        rc, out = _git_output(repo_kanso_dir, "ls-tree", "HEAD", f"{ch}/")
        if rc != 0:
            continue
        for line in out.splitlines():
            # Format: "<mode> <type> <sha>\t<path>"
            if "\t" not in line:
                continue
            path = line.split("\t", 1)[1].strip()
            parts = path.split("/")
            if len(parts) == 2 and parts[0] == ch and parts[1] != "zips":
                channels.setdefault(parts[1], set()).add(ch)
    return channels


def _extract_doc_channel_table(md_text: str, known_addons: set[str]) -> dict[str, set[str]]:
    """Extract repo -> {repo, omega, piers} channel mapping from Markdown table rows."""
    found: dict[str, set[str]] = {}
    for line in md_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cols = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cols) < 2:
            continue
        repo_col, ch_col = cols[0], cols[1]
        matched_repo = None
        for addon in known_addons:
            if re.search(rf"(?<![A-Za-z0-9._-]){re.escape(addon)}(?![A-Za-z0-9._-])", repo_col):
                matched_repo = addon
                break
        if not matched_repo:
            continue
        ch_tokens = set(re.findall(r"\b(repo|omega|piers)\b", ch_col))
        if ch_tokens:
            found[matched_repo] = ch_tokens
    return found


def check_channel_matrix(workspace_root: Path, tracked_map: dict[str, set[str]], report: GateReport) -> None:
    rk_dir = workspace_root / "repository.kanso"
    if "repository.kanso" not in tracked_map or not rk_dir.is_dir():
        return
    live = derive_live_channels(rk_dir)
    if not live:
        report.warnings.append("[CHANNEL] Could not derive live channels from repository.kanso")
        return

    known_addons = set(live.keys())

    # 1. Compare against ECOSYSTEM_REPOS registry
    for addon, live_chs in sorted(live.items()):
        spec = ECOSYSTEM_REPO_MAP.get(addon)
        if spec is None:
            report.failures.append(f"[CHANNEL] {addon} present in repository.kanso but missing from ECOSYSTEM_REPOS")
        elif set(spec.channels) != live_chs:
            report.failures.append(
                f"[CHANNEL] ECOSYSTEM_REPOS[{addon}]={sorted(spec.channels)} != live {sorted(live_chs)}"
            )

    # 2. Compare against governance docs
    doc_targets = [
        ("development.kanso", "WORKSPACE_AGENTS.md"),
        ("development.kanso", "AGENTS.md"),
        (".github", "profile/README.md"),
    ]
    for repo_name, rel in doc_targets:
        if repo_name not in tracked_map or rel not in tracked_map[repo_name]:
            continue
        fpath = workspace_root / repo_name / rel
        if not fpath.is_file():
            continue
        parsed = _extract_doc_channel_table(fpath.read_text(encoding="utf-8", errors="replace"), known_addons)
        if not parsed:
            # File does not embed a channel table (e.g., prose catalog); skip unless WORKSPACE_AGENTS or profile/README
            if rel in ("WORKSPACE_AGENTS.md", "profile/README.md"):
                report.failures.append(f"[CHANNEL] {repo_name}/{rel} missing channel table")
            continue
        for addon, live_chs in sorted(live.items()):
            doc_chs = parsed.get(addon)
            if doc_chs is None:
                report.failures.append(f"[CHANNEL] {repo_name}/{rel} missing channeled repo {addon}")
            elif doc_chs != live_chs:
                report.failures.append(
                    f"[CHANNEL] {repo_name}/{rel} {addon}={sorted(doc_chs)} != live {sorted(live_chs)}"
                )


def extract_top_changelog_version(text: str) -> str | None:
    """Return the first released version from changelog.txt or CHANGELOG.md (skipping [Unreleased])."""
    for line in text.splitlines():
        if re.search(r"\[\s*unreleased\s*\]", line, re.IGNORECASE):
            continue
        for rx in _CL_PATTERNS:
            m = rx.match(line)
            if m:
                return _CHANNEL_SUFFIX_RE.sub("", m.group(1))
    return None


def check_addon_version_vs_changelog(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        xml_path = repo_dir / spec.addon_xml_rel
        if not xml_path.is_file():
            if spec.has_addon_xml:
                report.failures.append(f"[XML] Missing {spec.name}/{spec.addon_xml_rel}")
            continue
        try:
            meta = read_addon_xml_meta(repo_dir, spec.addon_xml_rel)
        except ET.ParseError as exc:
            report.failures.append(f"[XML] Malformed {spec.name}/{spec.addon_xml_rel}: {exc}")
            continue

        addon_id = meta.addon_id
        if addon_id != spec.name:
            report.failures.append(
                f"[XML] {spec.name}/{spec.addon_xml_rel} id={addon_id!r} != {spec.name!r}"
            )

        raw_ver = meta.version
        if not raw_ver:
            report.failures.append(f"[XML] {spec.name}/{spec.addon_xml_rel} missing version attribute")
            continue
        base_ver = _CHANNEL_SUFFIX_RE.sub("", raw_ver)

        cl_candidates = (
            ["repo/repository.kanso/changelog.txt", "changelog.txt", "CHANGELOG.md"]
            if spec.name == "repository.kanso"
            else ["changelog.txt", "CHANGELOG.md"]
        )
        found_cls = [repo_dir / rel for rel in cl_candidates if (repo_dir / rel).is_file()]
        if not found_cls:
            report.failures.append(f"[CHANGELOG] {spec.name} has addon.xml ({raw_ver}) but is missing changelog.txt/CHANGELOG.md")
            continue

        for cl_path in found_cls:
            top_ver = extract_top_changelog_version(cl_path.read_text(encoding="utf-8", errors="replace"))
            rel_cl = cl_path.relative_to(repo_dir).as_posix()
            if top_ver is None:
                report.failures.append(f"[CHANGELOG] {spec.name}/{rel_cl}: could not parse top release version")
            elif top_ver != base_ver:
                report.failures.append(
                    f"[CHANGELOG] {spec.name}/{rel_cl} top={top_ver} != addon.xml version={base_ver}"
                )


def check_licenses(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    for spec in _iter_active_specs(tracked_map, active_repos):
        tracked = tracked_map[spec.name]
        if "LICENSE" not in tracked and "LICENSE.txt" not in tracked:
            expected = "LICENSE.txt" if spec.has_addon_xml else "LICENSE"
            report.failures.append(f"[LICENSE] {spec.name} missing tracked license file (expected {expected})")


def parse_skill_frontmatter(text: str) -> dict[str, str] | None:
    """Pure-stdlib YAML frontmatter extractor for SKILL.md (supports single-line and block scalars)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None

    data: dict[str, str] = {}
    i = 1
    while i < end_idx:
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in ("|", ">", "|-", ">-", "|+", ">+"):
            block: list[str] = []
            i += 1
            while i < end_idx and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            data[key] = " ".join(part for part in block if part).strip()
        else:
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1].strip()
            data[key] = val
            i += 1
    return data


def check_skill_frontmatter(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        for rel in sorted(tracked_map[spec.name]):
            if not (rel.startswith(".agents/skills/") and rel.endswith("/SKILL.md")):
                continue
            fpath = repo_dir / rel
            if not fpath.is_file():
                continue
            fm = parse_skill_frontmatter(fpath.read_text(encoding="utf-8", errors="replace"))
            if fm is None:
                report.failures.append(f"[SKILL] {spec.name}/{rel}: missing or unclosed YAML frontmatter")
                continue
            if not fm.get("name"):
                report.failures.append(f"[SKILL] {spec.name}/{rel}: frontmatter missing non-empty 'name'")
            if not fm.get("description"):
                report.failures.append(f"[SKILL] {spec.name}/{rel}: frontmatter missing non-empty 'description'")


def check_text_file_hygiene(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    """Stateless check on ALL tracked changelog.txt, CHANGELOG.md, LICENSE, LICENSE.txt."""
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        for mode, rel in git_tracked_modes(repo_dir):
            if os.path.basename(rel) not in _HYGIENE_BASENAMES:
                continue
            fpath = repo_dir / rel
            if not fpath.is_file():
                continue
            raw = fpath.read_bytes()
            problems: list[str] = []
            if raw.startswith(b"\xef\xbb\xbf"):
                problems.append("UTF-8 BOM")
            if b"\r\n" in raw:
                problems.append("CRLF line endings")
            if mode != "100644":
                problems.append(f"git mode {mode} != 100644")
            if problems:
                report.failures.append(f"[HYGIENE] {spec.name}/{rel}: {', '.join(problems)}")


def check_zip_exclusion_parity(workspace_root: Path, tracked_map: dict[str, set[str]], report: GateReport) -> None:
    wf_rel = ".github/workflows/reusable-kodi-release.yml"
    if ".github" not in tracked_map or wf_rel not in tracked_map[".github"]:
        return
    wf_path = workspace_root / ".github" / wf_rel
    if not wf_path.is_file():
        return
    txt = wf_path.read_text(encoding="utf-8", errors="replace")
    missing = [token for token in _ZIP_REQUIRED_EXCLUDES if token not in txt]
    if missing:
        report.warnings.append(
            f"[ZIP-EXCL] .github/{wf_rel} missing explicit exclusions for: {', '.join(missing)}"
        )


def lint_workflow_text(rel_path: str, text: str) -> list[str]:
    """Check a GitHub Actions workflow YAML for inline ${{ }} in shell run: blocks and Node 20 action majors."""
    issues: list[str] = []
    in_run = False
    run_indent = 0
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if in_run:
            if stripped and indent <= run_indent:
                in_run = False
            elif "${{" in line:
                issues.append(
                    f"[WORKFLOW:run-expr] {rel_path}:{lineno}: inline ${{{{ ... }}}} inside shell run: block (pass via step env:)"
                )
        m = _RUN_KEY_RE.match(line)
        if m:
            rest = m.group(2).strip()
            if rest in ("|", "|-", "|+", ">", ">-", ">+"):
                in_run = True
                run_indent = indent
            elif "${{" in rest:
                issues.append(
                    f"[WORKFLOW:run-expr] {rel_path}:{lineno}: inline ${{{{ ... }}}} inside shell run: command (pass via step env:)"
                )
        u = _ACTION_USES_RE.search(line)
        if u:
            full_ref, action_name, major_str = u.group(1), u.group(2), u.group(3)
            min_maj = _MIN_NODE24_ACTION_MAJOR[action_name]
            if int(major_str) < min_maj:
                issues.append(
                    f"[WORKFLOW:node20] {rel_path}:{lineno}: outdated {full_ref} (upgrade to >= @v{min_maj} for Node 24)"
                )
    return issues


def check_workflow_hygiene(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    """Advisory audit of GitHub Actions workflows for shell run: expression injection and Node 20 action majors."""
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        for rel in sorted(tracked_map[spec.name]):
            if not (rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml"))):
                continue
            fpath = repo_dir / rel
            if not fpath.is_file():
                continue
            text = fpath.read_text(encoding="utf-8", errors="replace")
            for issue in lint_workflow_text(f"{spec.name}/{rel}", text):
                report.warnings.append(issue)


def check_unregistered_kanso_repos(workspace_root: Path, report: GateReport) -> None:
    """Fail if a sibling Git clone pointing at Kanso-Project is missing from _workspace.ECOSYSTEM_REPOS."""
    org_rx = re.compile(rf"github\.com[:/]{re.escape(GH_ORG)}/", re.IGNORECASE)
    try:
        entries = sorted(workspace_root.iterdir(), key=lambda p: p.name)
    except OSError:
        return
    for child in entries:
        if not child.is_dir() or child.is_symlink():
            continue
        if child.name in ECOSYSTEM_REPO_MAP:
            continue
        if not (child / ".git").exists():
            continue
        rc, remote_url = _git_output(child, "remote", "get-url", "origin")
        if rc == 0 and org_rx.search(remote_url.strip()):
            report.failures.append(
                f"[REGISTRY] Unregistered {GH_ORG} sibling repo '{child.name}' "
                "is missing from development.kanso/scripts/_workspace.py (ECOSYSTEM_REPOS)"
            )


def _dirs_match_files(src: Path, dst: Path) -> bool:
    if not (src.is_dir() and dst.is_dir()):
        return False
    src_files = {
        p.relative_to(src).as_posix(): p.read_bytes()
        for p in sorted(src.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }
    dst_files = {
        p.relative_to(dst).as_posix(): p.read_bytes()
        for p in sorted(dst.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }
    return src_files == dst_files


def check_root_router_wiring(workspace_root: Path, report: GateReport) -> None:
    src = workspace_root / ROUTER_REL_PATH
    dst = workspace_root / "AGENTS.md"
    if not src.is_file():
        report.warnings.append(f"[ROUTER] {ROUTER_REL_PATH} does not exist yet")
    elif dst.is_symlink():
        target = PurePosixPath(os.readlink(dst).replace("\\", "/"))
        if target == PurePosixPath(ROUTER_REL_PATH) and dst.exists():
            report.infos.append(f"[ROUTER] {dst.name} -> {ROUTER_REL_PATH} (symlink ok)")
        else:
            report.warnings.append(
                f"[ROUTER] <workspace-root>/AGENTS.md symlink points to {target!s} (expected {ROUTER_REL_PATH})"
            )
    elif dst.is_file():
        if dst.read_bytes() == src.read_bytes():
            report.infos.append(f"[ROUTER] {dst.name} matches {ROUTER_REL_PATH} (copy ok)")
        else:
            report.warnings.append(
                "[ROUTER] <workspace-root>/AGENTS.md differs from development.kanso/WORKSPACE_AGENTS.md "
                "(run setup_workspace.py --force-router)"
            )
    else:
        report.warnings.append(
            "[ROUTER] <workspace-root>/AGENTS.md missing (run python3 development.kanso/scripts/setup_workspace.py)"
        )

    agents_src = workspace_root / AGENTS_DIR_REL_PATH
    agents_dst = workspace_root / ".agents"
    if not agents_src.is_dir():
        return
    if agents_dst.is_symlink():
        target = PurePosixPath(os.readlink(agents_dst).replace("\\", "/"))
        if target == PurePosixPath(AGENTS_DIR_REL_PATH) and agents_dst.is_dir():
            report.infos.append(f"[AGENTS] {agents_dst.name} -> {AGENTS_DIR_REL_PATH} (symlink ok)")
        else:
            report.warnings.append(
                f"[AGENTS] <workspace-root>/.agents symlink points to {target!s} (expected {AGENTS_DIR_REL_PATH})"
            )
    elif agents_dst.is_dir():
        if _dirs_match_files(agents_src, agents_dst):
            report.infos.append(f"[AGENTS] {agents_dst.name} matches {AGENTS_DIR_REL_PATH} (copy ok)")
        else:
            report.warnings.append(
                "[AGENTS] <workspace-root>/.agents differs from development.kanso/.agents "
                "(run setup_workspace.py --force-router)"
            )
    else:
        report.warnings.append(
            "[AGENTS] <workspace-root>/.agents missing — shared Kanso skills & hooks inactive "
            "(run python3 development.kanso/scripts/setup_workspace.py)"
        )


def audit_strings_po(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> dict[str, dict]:
    """Count active msgctxt '#NNNNN' entries per repo (ignoring msgid '' headers and #~ obsoletes)."""
    summary: dict[str, dict] = {}
    for spec in _iter_active_specs(tracked_map, active_repos):
        repo_dir = workspace_root / spec.name
        po_files = [
            rel
            for rel in sorted(tracked_map[spec.name])
            if rel.endswith("/strings.po") and not rel.startswith(("omega/", "piers/", "repo/"))
        ]
        if not po_files:
            continue
        # Prefer en_gb canonical strings.po for slot utilization summary
        en_po = next((r for r in po_files if "en_gb" in r.lower()), po_files[0])
        counts_30k = 0
        counts_32k = 0
        other = 0
        seen: set[int] = set()
        dups: list[int] = []
        for line in (repo_dir / en_po).read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("#~"):
                continue
            m = _MSGCTXT_ID_RE.match(line.strip())
            if not m:
                continue
            sid = int(m.group(1))
            if sid in seen:
                dups.append(sid)
            else:
                seen.add(sid)
            if 30000 <= sid <= 30999:
                counts_30k += 1
            elif 32000 <= sid <= 32999:
                counts_32k += 1
            else:
                other += 1
        summary[spec.name] = {
            "file": en_po,
            "total": len(seen),
            "30k": counts_30k,
            "32k": counts_32k,
            "other": other,
            "duplicates": dups,
        }
        if dups:
            report.warnings.append(f"[STRINGS] {spec.name}/{en_po} duplicate IDs: {dups}")
        else:
            report.infos.append(
                f"[STRINGS] {spec.name}: {len(seen)} IDs (30k={counts_30k}, 32k={counts_32k})"
            )
    return summary


_KODI_CHECKER_EXCLUDE = frozenset({
    ".git",
    ".github",
    ".agents",
    ".gemini",
    "AGENTS.md",
    "WORKSPACE_AGENTS.md",
    "AGENTS.local.md",
    "tests",
    "docs",
    "teamwork",
    "scratch",
    "__pycache__",
})

_PRIMARY_ADDON_EXTENSIONS = frozenset({
    "xbmc.service",
    "xbmc.python.pluginsource",
    "xbmc.python.script",
    "xbmc.subtitle.module",
    "kodi.context.item",
    "xbmc.metadata.scraper.tvshows",
    "xbmc.metadata.scraper.movies",
})


def check_addon_xml_extension_order(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    """Enforce Kodi CAddonInfo::MainType() invariant: never place xbmc.python.module first."""
    for spec in _iter_active_specs(tracked_map, active_repos):
        if not spec.has_addon_xml:
            continue
        xml_path = workspace_root / spec.name / spec.addon_xml_rel
        if not xml_path.is_file():
            continue
        try:
            root = ET.parse(xml_path).getroot()
        except ET.ParseError:
            continue  # Already reported by check_addon_version_vs_changelog
        points = [
            (ext.attrib.get("point") or "").strip()
            for ext in root.findall("extension")
            if (ext.attrib.get("point") or "").strip() != "xbmc.addon.metadata"
        ]
        if (
            len(points) > 1
            and points[0] == "xbmc.python.module"
            and any(pt in _PRIMARY_ADDON_EXTENSIONS for pt in points[1:])
        ):
            report.failures.append(
                f"[ADDON-XML] {spec.name}/{spec.addon_xml_rel} declares 'xbmc.python.module' "
                f"before primary extension point(s) {points[1:]} (breaks Kodi MainType visibility)"
            )


def run_kodi_addon_checker(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
    *,
    branch: str = "omega",
    timeout_s: int = 180,
) -> None:
    """Run opt-in batched kodi-addon-checker against cleanly staged runtime copies."""
    checker = shutil.which("kodi-addon-checker")
    if not checker:
        report.infos.append("[CHECKER] kodi-addon-checker not installed (advisory skipped)")
        return

    specs = [spec for spec in _iter_active_specs(tracked_map, active_repos) if spec.has_addon_xml]
    if not specs:
        return

    def _ignore(_dir: str, names: list[str]) -> list[str]:
        return [n for n in names if n in _KODI_CHECKER_EXCLUDE]

    with tempfile.TemporaryDirectory(prefix="kanso_kodi_checker_") as tmp_dir:
        staged_targets: list[tuple[str, str]] = []
        for spec in specs:
            src = (
                workspace_root / spec.name / "repo" / "repository.kanso"
                if spec.name == "repository.kanso"
                else workspace_root / spec.name
            )
            if not src.is_dir():
                continue
            dst = Path(tmp_dir) / spec.name
            shutil.copytree(src, dst, ignore=_ignore)
            staged_targets.append((spec.name, str(dst)))

        if not staged_targets:
            return

        cmd = [
            checker,
            "--branch",
            branch,
            "--skip-dependency-checks",
            *(path for _, path in staged_targets),
        ]
        try:
            proc = subprocess.run(cmd, text=True, capture_output=True, check=False, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            report.warnings.append(
                f"[CHECKER] kodi-addon-checker (--branch {branch}) timed out after {timeout_s}s"
            )
            return

        if proc.returncode != 0:
            report.warnings.append(
                f"[CHECKER] kodi-addon-checker (--branch {branch}) reported issues across "
                f"{len(staged_targets)} staged add-on(s)"
            )
        else:
            report.infos.append(
                f"[CHECKER] kodi-addon-checker (--branch {branch}): pass ({len(staged_targets)} add-on(s))"
            )


def check_rendered_ecosystem_docs(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
) -> None:
    """Verify marker-generated catalog & channel tables match live metadata."""
    dev_readme = workspace_root / "development.kanso" / "README.md"
    dev_router = workspace_root / "development.kanso" / "WORKSPACE_AGENTS.md"
    if not (dev_readme.is_file() and dev_router.is_file()):
        report.infos.append("[SKIP] check_rendered_ecosystem_docs (development.kanso target docs absent)")
        return
    if "<!-- ECOSYSTEM-CATALOG:START -->" not in dev_readme.read_text(encoding="utf-8", errors="replace"):
        report.infos.append("[SKIP] check_rendered_ecosystem_docs (target docs have no generated marker blocks)")
        return
    ok, messages = sync_workspace_docs(workspace_root, check_only=True)
    if not ok:
        for msg in messages:
            if msg.startswith(("[FAIL]", "[DRIFT]")):
                first_line = msg.splitlines()[0]
                report.failures.append(f"[DOC-SYNC] {first_line}")
    else:
        report.infos.append("[DOC-SYNC] All marker-generated ecosystem doc blocks are in sync.")


def check_project_cms_schema(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    """Validate development.kanso/scripts/project_cms_schema.json offline against _workspace.py."""
    if active_repos is not None and "development.kanso" not in active_repos:
        return
    if "development.kanso" not in tracked_map:
        return
    schema_path = workspace_root / "development.kanso" / "scripts" / "project_cms_schema.json"
    if not schema_path.is_file():
        return
    try:
        schema = load_project_cms_schema(schema_path)
    except Exception as exc:
        report.failures.append(f"[CMS-SCHEMA] development.kanso/scripts/project_cms_schema.json: {exc}")
        return
    errors = validate_project_cms_schema(schema)
    if errors:
        for err in errors:
            report.failures.append(f"[CMS-SCHEMA] {err}")
    else:
        report.infos.append(
            f"[CMS-SCHEMA] project_cms_schema.json valid "
            f"(types={len(schema.get('issue_types', []))}, fields={len(schema.get('issue_fields', []))}, "
            f"views={len(schema.get('views', []))})"
        )


def check_plans_index_parity(
    workspace_root: Path,
    tracked_map: dict[str, set[str]],
    report: GateReport,
    active_repos: set[str] | None = None,
) -> None:
    """Fail if any archived plan/walkthrough under development.kanso/plans/ is missing from plans/INDEX.md."""
    if active_repos is not None and "development.kanso" not in active_repos:
        return
    if "development.kanso" not in tracked_map:
        return
    dev_dir = workspace_root / "development.kanso"
    index_path = dev_dir / "plans" / "INDEX.md"
    if not index_path.is_file():
        return
    index_text = index_path.read_text(encoding="utf-8", errors="replace")
    for rel in sorted(tracked_map["development.kanso"]):
        if not (rel.startswith("plans/") and rel.endswith(".md")):
            continue
        if rel == "plans/INDEX.md":
            continue
        plan_rel = rel[len("plans/") :]
        if plan_rel not in index_text:
            report.failures.append(
                f"[PLANS] development.kanso/{rel} is missing from development.kanso/plans/INDEX.md"
            )


def run_static_gates(
    workspace_root: Path,
    repo_filter: set[str] | None = None,
    *,
    run_kodi_checker: bool = False,
    kodi_branch: str = "omega",
) -> GateReport:
    report = GateReport()
    tracked_map: dict[str, set[str]] = {}
    for spec in ECOSYSTEM_REPOS:
        if spec.is_pages_cdn:
            continue
        repo_dir = workspace_root / spec.name
        if (repo_dir / ".git").exists():
            tracked_map[spec.name] = set(git_tracked_files(repo_dir))

    active_repos: set[str] | None = None
    if repo_filter is not None:
        active_repos = set(repo_filter)
        for missing in sorted(active_repos - set(tracked_map.keys())):
            report.failures.append(f"[REPO] Requested --repo {missing!r} is not a Git checkout under workspace root")

    check_portability_leaks(workspace_root, tracked_map, report, active_repos=active_repos)
    check_agents_budget(workspace_root, tracked_map, report, active_repos=active_repos)
    check_relative_links(workspace_root, tracked_map, report, active_repos=active_repos)
    check_addon_version_vs_changelog(workspace_root, tracked_map, report, active_repos=active_repos)
    check_addon_xml_extension_order(workspace_root, tracked_map, report, active_repos=active_repos)
    check_licenses(workspace_root, tracked_map, report, active_repos=active_repos)
    check_skill_frontmatter(workspace_root, tracked_map, report, active_repos=active_repos)
    check_text_file_hygiene(workspace_root, tracked_map, report, active_repos=active_repos)
    check_project_cms_schema(workspace_root, tracked_map, report, active_repos=active_repos)
    check_plans_index_parity(workspace_root, tracked_map, report, active_repos=active_repos)
    check_workflow_hygiene(workspace_root, tracked_map, report, active_repos=active_repos)

    gov_repos = {"development.kanso", ".github", "repository.kanso"}
    addon_repos = {s.name for s in ECOSYSTEM_REPOS if s.has_addon_xml}

    if active_repos is None:
        check_unregistered_kanso_repos(workspace_root, report)
        check_channel_matrix(workspace_root, tracked_map, report)
        check_rendered_ecosystem_docs(workspace_root, tracked_map, report)
        check_zip_exclusion_parity(workspace_root, tracked_map, report)
        check_root_router_wiring(workspace_root, report)
    else:
        if (active_repos & gov_repos) and "repository.kanso" in tracked_map:
            check_channel_matrix(workspace_root, tracked_map, report)
        else:
            report.infos.append("[SKIP] check_channel_matrix (cross-repo check skipped in --repo scope)")

        if (active_repos & gov_repos) and "development.kanso" in tracked_map and addon_repos.issubset(tracked_map):
            check_rendered_ecosystem_docs(workspace_root, tracked_map, report)
        else:
            report.infos.append("[SKIP] check_rendered_ecosystem_docs (cross-repo check skipped in --repo scope)")

        if ".github" in active_repos and ".github" in tracked_map:
            check_zip_exclusion_parity(workspace_root, tracked_map, report)
        else:
            report.infos.append("[SKIP] check_zip_exclusion_parity (cross-repo check skipped in --repo scope)")

        if "development.kanso" in active_repos and (workspace_root / ROUTER_REL_PATH).is_file():
            check_root_router_wiring(workspace_root, report)
        else:
            report.infos.append("[SKIP] check_root_router_wiring (workspace-root check skipped in --repo scope)")

    audit_strings_po(workspace_root, tracked_map, report, active_repos=active_repos)
    if run_kodi_checker:
        run_kodi_addon_checker(
            workspace_root,
            tracked_map,
            report,
            active_repos=active_repos,
            branch=kodi_branch,
        )
    return report


def _run_step(cmd: list[str], cwd: Path) -> bool:
    res = subprocess.run(cmd, cwd=str(cwd), check=False)
    return res.returncode == 0


def verify_repository_tests(workspace_root: Path, spec: RepoSpec) -> bool:
    repo_path = workspace_root / spec.name
    if not repo_path.is_dir():
        sys.stdout.write(f"[SKIP] {spec.name} (not yet staged)\n")
        return True
    if spec.is_pages_cdn or spec.kind == "org":
        return True

    verify_script = repo_path / "scripts" / "verify_all.py"
    if verify_script.is_file():
        return _run_step([sys.executable, str(verify_script), "--fail-below", "95"], cwd=repo_path)

    ruff_bin = shutil.which("ruff")
    if ruff_bin and any(repo_path.rglob("*.py")):
        if not _run_step([ruff_bin, "check", "--select", "E9,F63,F7,F82,F811,F405,F541", "."], cwd=repo_path):
            return False

    tests_dir = repo_path / "tests"
    if tests_dir.is_dir():
        if shutil.which("pytest"):
            cmd = [sys.executable, "-W", "default", "-m", "pytest", "tests"]
        else:
            cmd = [sys.executable, "-W", "default", "-m", "unittest", "discover", "tests"]
        if not _run_step(cmd, cwd=repo_path):
            return False

    if any(repo_path.rglob("*.py")):
        if not _run_step([sys.executable, "-m", "compileall", "-q", "-x", r"py2_raise\.py", "."], cwd=repo_path):
            return False
    return True


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Kanso-Project ecosystem verification & portability gate.")
    parser.add_argument("--workspace-dir", default=None, help="Explicit workspace root containing development.kanso/.")
    parser.add_argument(
        "--repo",
        action="append",
        default=[],
        help="Scope static and test gates to one or more specific Kanso-Project repositories (repeatable).",
    )
    parser.add_argument(
        "--checks-only",
        action="store_true",
        help="Run static portability, link, channel, changelog, license, skill, and hygiene gates without per-repo test suites.",
    )
    parser.add_argument(
        "--tests-only",
        action="store_true",
        help="Run per-repo lint/test/compileall suites without static portability gates.",
    )
    parser.add_argument(
        "--kodi-checker",
        action="store_true",
        help="Also run opt-in networked kodi-addon-checker (--branch omega --skip-dependency-checks) on cleanly staged add-on copies.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        workspace_root = resolve_workspace_root(args.workspace_dir)
    except RuntimeError as exc:
        sys.stderr.write(f"[FAIL] {exc}\n")
        return 1

    repo_filter: set[str] | None = None
    if args.repo:
        invalid = [
            name
            for name in args.repo
            if name not in ECOSYSTEM_REPO_MAP or ECOSYSTEM_REPO_MAP[name].is_pages_cdn
        ]
        if invalid:
            sys.stderr.write(f"[FAIL] Unknown or non-editable --repo value(s): {', '.join(invalid)}\n")
            return 1
        repo_filter = set(args.repo)

    failed = False

    if not args.tests_only:
        report = run_static_gates(
            workspace_root,
            repo_filter=repo_filter,
            run_kodi_checker=args.kodi_checker,
        )
        for info in report.infos:
            sys.stdout.write(f"{info}\n")
        sys.stdout.write(f"[INFO] Inline portability-lint pragmas used: {report.pragma_count}\n")
        for warn in report.warnings:
            sys.stdout.write(f"[WARN] {warn}\n")
        for fail in report.failures:
            sys.stderr.write(f"[FAIL] {fail}\n")
        if not report.ok():
            failed = True
        else:
            sys.stdout.write("[PASS] All static portability, link, channel, changelog, license, skill & hygiene gates passed.\n")

    if not args.checks_only:
        ordered = sorted(ECOSYSTEM_REPOS, key=lambda s: s.verify_order)
        if repo_filter is not None:
            ordered = [s for s in ordered if s.name in repo_filter]
        failed_repos: list[str] = []
        for spec in ordered:
            if not verify_repository_tests(workspace_root, spec):
                sys.stderr.write(f"[FAIL] Test/lint verification failed on {spec.name}\n")
                failed_repos.append(spec.name)
            elif (workspace_root / spec.name).is_dir() and not spec.is_pages_cdn and spec.kind != "org":
                sys.stdout.write(f"[PASS] {spec.name}\n")
        if failed_repos:
            sys.stderr.write(f"\nEcosystem test verification failed in: {', '.join(failed_repos)}\n")
            failed = True

    if failed:
        return 1
    sys.stdout.write("\n[OK] Kanso-Project ecosystem verification complete.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

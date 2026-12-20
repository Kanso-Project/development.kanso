#!/usr/bin/env python3
"""Portable Kanso-Project workspace lifecycle guard hook (PreToolUse + Stop).

Tracked inside ``development.kanso/.agents/hooks/guard.py`` and wired to
``<workspace-root>/.agents`` via ``development.kanso/scripts/setup_workspace.py``.
Requires zero machine-local user-profile configuration.

Enforces deterministically:
  1. PreToolUse (run_command):
     - Blocks live-device mutation commands (adb push/install, UpdateAddonRepos,
       Addons33.db mutations).
     - Blocks manual release tagging/pushing on Kodi add-on repos (requires
       ``development.kanso/scripts/kanso_release.py``).
     - Blocks ``git commit`` / ``git push`` on Kanso repos when modified workflows
       have inline ``${{ ... }}`` in ``run:`` or Node 20 action majors, when strict
       doc triggers are untouched, when generated ecosystem tables are stale, or
       when static portability/hygiene checks fail.
  2. Stop:
     - Blocks turn completion (``decision: "continue"``) once when any dirty Kanso
       repo has doc-trigger, generated-table, workflow-security, unregistered-repo,
       or portability/hygiene drift.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

_SHELL_SPLIT_RE = re.compile(r"(?:&&|\|\||[;|\n])")
_ENV_PREFIX_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:\"[^\"]*\"|'[^']*'|\S+)\s+)*")

_LIVE_DEVICE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "adb device mutation",
        re.compile(
            r"^\s*adb\s+(?:(?:-s\s+\S+\s+)?(?:push|install|uninstall|sideload)\b"
            r"|(?:-s\s+\S+\s+)?shell\b[^\n]*(?:\brm\b|\bmv\b|\bcp\b|\bsqlite3\b|\bam\s+force-stop\b|\bmonkey\b))",
            re.IGNORECASE,
        ),
    ),
    ("Kodi UpdateAddonRepos mutation", re.compile(r"\bUpdateAddonRepos\b")),
    (
        "Addons33.db mutation",
        re.compile(
            r"Addons33\.db[^\n]*(?:DELETE|UPDATE|INSERT|DROP|ALTER|rm\b|mv\b|cp\b|>)"
            r"|(?:sqlite3|rm|mv|cp)\b[^\n]*Addons33\.db",
            re.IGNORECASE,
        ),
    ),
)

_GIT_TAG_RELEASE_RE = re.compile(
    r"^\s*git\b(?:\s+-C\s+(?:\"[^\"]+\"|'[^']+'|\S+))*\s+tag\b[^\n]*(?:^|\s)v\d+\.\d+",
    re.IGNORECASE,
)
_GIT_PUSH_TAG_RE = re.compile(
    r"^\s*git\b(?:\s+-C\s+(?:\"[^\"]+\"|'[^']+'|\S+))*\s+push\b[^\n]*(?:--tags\b|(?:refs/tags/)?v\d+\.\d+)",
    re.IGNORECASE,
)
_GIT_COMMIT_OR_PUSH_RE = re.compile(
    r"^\s*git\b(?:\s+-C\s+(?:\"[^\"]+\"|'[^']+'|\S+))*\s+(?:commit|push)\b(?!-tree)",
)
_GIT_DASH_C_RE = re.compile(r"\bgit\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)")
_CD_RE = re.compile(r"(?:^|[;&|]\s*)cd\s+(\"[^\"]+\"|'[^']+'|\S+)")


def resolve_kanso_workspace(payload: dict) -> Path | None:
    """Locate the Kanso-Project workspace root containing development.kanso/scripts/_workspace.py."""
    candidates: list[Path] = []
    for raw in payload.get("workspacePaths") or []:
        if isinstance(raw, str) and raw.strip():
            candidates.append(Path(raw))
    cwd_raw = payload.get("cwd")
    if isinstance(cwd_raw, str) and cwd_raw.strip():
        cwd_p = Path(cwd_raw)
        candidates.extend([cwd_p, *cwd_p.parents])

    here = Path(__file__).resolve()
    candidates.extend(here.parents)

    seen: set[Path] = set()
    for cand in candidates:
        try:
            resolved = cand.expanduser().resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if (resolved / "development.kanso" / "scripts" / "_workspace.py").is_file():
            return resolved
    return None


def _load_kanso_modules(workspace_root: Path):
    scripts_dir = str(workspace_root / "development.kanso" / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import _workspace  # noqa: PLC0415
    import check_doc_triggers  # noqa: PLC0415
    import render_ecosystem_docs  # noqa: PLC0415
    import verify_kanso_ecosystem  # noqa: PLC0415

    return _workspace, verify_kanso_ecosystem, check_doc_triggers, render_ecosystem_docs


def _strip_quotes(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    return token


def _path_to_repo_name(path: Path, workspace_root: Path, known_repos: set[str]) -> str | None:
    try:
        rel = path.resolve().relative_to(workspace_root.resolve())
    except (OSError, ValueError):
        return None
    if not rel.parts:
        return None
    top = rel.parts[0]
    return top if top in known_repos else None


def extract_target_repos(cmd: str, cwd: str | None, workspace_root: Path, known_repos: set[str]) -> list[str]:
    """Identify registered Kanso repo(s) targeted by a shell command via -C, cd, or cwd."""
    base_dir = Path(cwd).expanduser() if cwd else workspace_root
    found: list[str] = []

    def _add(p: Path) -> None:
        name = _path_to_repo_name(p, workspace_root, known_repos)
        if name and name not in found:
            found.append(name)

    for m in _GIT_DASH_C_RE.finditer(cmd):
        raw = _strip_quotes(m.group(1))
        cand = Path(raw) if os.path.isabs(raw) else (base_dir / raw)
        _add(cand)

    for m in _CD_RE.finditer(cmd):
        raw = _strip_quotes(m.group(1))
        cand = Path(raw) if os.path.isabs(raw) else (base_dir / raw)
        _add(cand)

    if not found:
        _add(base_dir)

    return found


def _git_status_files(repo_dir: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "status", "--porcelain"],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    files: list[str] = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        rel = line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip()
        rel = _strip_quotes(rel)
        if rel:
            files.append(rel)
    return files


def audit_repo(
    workspace_root: Path,
    repo_name: str,
    *,
    allow_no_doc_impact: bool = False,
    check_unregistered: bool = False,
) -> list[str]:
    """Run fast, deterministic workflow, doc-trigger, marker-sync, and static hygiene checks."""
    _workspace, vke, cdt, red = _load_kanso_modules(workspace_root)
    spec = _workspace.ECOSYSTEM_REPO_MAP.get(repo_name)
    if spec is None or spec.is_pages_cdn:
        return []
    repo_dir = workspace_root / repo_name
    if not (repo_dir / ".git").exists():
        return []

    issues: list[str] = []
    dirty_files = _git_status_files(repo_dir)

    # 1. Hard-block workflow security / Node 20 regressions on any modified/added workflow file
    for rel in dirty_files:
        if rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml")):
            wf_path = repo_dir / rel
            if wf_path.is_file():
                issues.extend(
                    vke.lint_workflow_text(
                        f"{repo_name}/{rel}",
                        wf_path.read_text(encoding="utf-8", errors="replace"),
                    )
                )

    # 2. Strict doc-trigger enforcement (working tree + unpushed commits)
    config = cdt.load_trigger_config()
    bypass_token = str(config.get("bypass_token") or cdt.DEFAULT_BYPASS_TOKEN)
    base_ref, _ = cdt.resolve_diff_base(repo_dir, None)
    changed = cdt.collect_changed_files(repo_dir, base_ref, working_tree=True)
    if changed:
        bypass = allow_no_doc_impact or bool(
            cdt.detect_bypass(repo_dir, base_ref, bypass_token=bypass_token)
        )
        if not bypass:
            for hit in cdt.evaluate_triggers(repo_dir, changed, config):
                if hit["any_untouched"]:
                    untouched = [d["doc"] for d in hit["docs"] if not d["updated"]]
                    issues.append(
                        f"[DOC-TRIGGER:{hit['rule_id']}] {repo_name}: untouched doc(s) {', '.join(untouched)} "
                        f"for changed {', '.join(hit['code_files'])}"
                    )

    # 3. Fast static portability, AGENTS budget, relative links, changelog, license, skill & hygiene gates
    tracked_map: dict[str, set[str]] = {}
    for s in _workspace.ECOSYSTEM_REPOS:
        if s.is_pages_cdn:
            continue
        rdir = workspace_root / s.name
        if (rdir / ".git").exists():
            tset = set(vke.git_tracked_files(rdir))
            if s.name == repo_name:
                tset.update(dirty_files)
            tracked_map[s.name] = tset

    report = vke.GateReport()
    active = {repo_name}
    vke.check_portability_leaks(workspace_root, tracked_map, report, active_repos=active)
    vke.check_agents_budget(workspace_root, tracked_map, report, active_repos=active)
    vke.check_relative_links(workspace_root, tracked_map, report, active_repos=active)
    vke.check_addon_version_vs_changelog(workspace_root, tracked_map, report, active_repos=active)
    vke.check_licenses(workspace_root, tracked_map, report, active_repos=active)
    vke.check_skill_frontmatter(workspace_root, tracked_map, report, active_repos=active)
    vke.check_text_file_hygiene(workspace_root, tracked_map, report, active_repos=active)
    vke.check_plans_index_parity(workspace_root, tracked_map, report, active_repos=active)
    if check_unregistered:
        vke.check_unregistered_kanso_repos(workspace_root, report)
    issues.extend(report.failures)

    # 4. Rendered ecosystem doc marker parity on governance repos
    if repo_name in {"development.kanso", ".github", "repository.kanso"}:
        ok, msgs = red.sync_workspace_docs(workspace_root, check_only=True)
        if not ok:
            for msg in msgs:
                if msg.startswith(("[FAIL]", "[DRIFT]")):
                    issues.append(f"[DOC-SYNC] {msg.splitlines()[0]}")

    return issues


def _iter_shell_segments(cmd: str) -> list[str]:
    segments: list[str] = []
    for raw in _SHELL_SPLIT_RE.split(cmd):
        seg = _ENV_PREFIX_RE.sub("", raw.strip())
        if seg:
            segments.append(seg)
    return segments


def handle_pre_tool_use(payload: dict, workspace_root: Path) -> dict:
    tool_call = payload.get("toolCall") or {}
    if tool_call.get("name") != "run_command":
        return {"decision": "allow"}
    cmd = str((tool_call.get("args") or {}).get("CommandLine") or "")
    if not cmd.strip():
        return {"decision": "allow"}

    segments = _iter_shell_segments(cmd)

    # 1. Live-device non-interference hard block (skip git commit messages to avoid false positives)
    for seg in segments:
        if re.match(r"^\s*git\b[^\n]*\bcommit\b", seg):
            continue
        for label, rx in _LIVE_DEVICE_PATTERNS:
            if rx.search(seg):
                return {
                    "decision": "deny",
                    "reason": (
                        f"Blocked {label}: live Kodi test devices are strictly read-only "
                        "(use development.kanso/scripts/audit_onn_logs.py)."
                    ),
                }

    # Allow sanctioned kanso_release.py invocations directly
    if "kanso_release.py" in cmd:
        return {"decision": "allow"}

    _workspace, _, _, _ = _load_kanso_modules(workspace_root)
    known = {s.name for s in _workspace.ECOSYSTEM_REPOS if not s.is_pages_cdn}
    targets = extract_target_repos(cmd, payload.get("cwd"), workspace_root, known)

    # 2. Block manual release tag / tag-push bypass on Kodi add-on repos
    if any(_GIT_TAG_RELEASE_RE.search(seg) or _GIT_PUSH_TAG_RE.search(seg) for seg in segments):
        addon_targets = [
            name for name in targets if _workspace.ECOSYSTEM_REPO_MAP[name].has_addon_xml
        ]
        if addon_targets:
            joined = ", ".join(addon_targets)
            return {
                "decision": "deny",
                "reason": (
                    f"Blocked manual release tag/push on Kodi add-on(s): {joined}. "
                    "Use python3 development.kanso/scripts/kanso_release.py instead "
                    "(development.kanso/AGENTS.md Section 4)."
                ),
            }

    # 3. Pre-commit / pre-push drift, workflow, and hygiene gate
    if any(_GIT_COMMIT_OR_PUSH_RE.search(seg) and "--help" not in seg for seg in segments):
        allow_bypass = "[no-doc-impact]" in cmd.lower()
        all_issues: list[str] = []
        for repo_name in targets:
            all_issues.extend(
                audit_repo(
                    workspace_root,
                    repo_name,
                    allow_no_doc_impact=allow_bypass,
                    check_unregistered=(repo_name == "development.kanso"),
                )
            )
        if all_issues:
            preview = "\n".join(f"  - {item}" for item in all_issues[:12])
            return {
                "decision": "deny",
                "reason": (
                    "Blocked git commit/push due to Kanso workspace governance violations:\n"
                    f"{preview}\n"
                    "Fix the reported doc/workflow/hygiene issues (or run "
                    "render_ecosystem_docs.py --write / verify_kanso_ecosystem.py) first."
                ),
            }

    return {"decision": "allow"}


def check_unarchived_walkthroughs(payload: dict, workspace_root: Path) -> list[str]:
    """Flag walkthrough artifacts newer than development.kanso/plans/INDEX.md.

    Pending ``implementation_plan*.md`` files awaiting user approval are intentionally
    ignored on their own so ``/plan`` turns can end cleanly.
    """
    art_raw = payload.get("artifactDirectoryPath")
    if not isinstance(art_raw, str) or not art_raw.strip():
        return []
    art_dir = Path(art_raw)
    if not art_dir.is_dir():
        return []

    index_path = workspace_root / "development.kanso" / "plans" / "INDEX.md"
    if not index_path.is_file():
        return []
    try:
        index_mtime = index_path.stat().st_mtime
    except OSError:
        return []

    stale: list[str] = []
    for cand in sorted(art_dir.glob("walkthrough*.md")):
        if not cand.is_file():
            continue
        try:
            wt_mtime = cand.stat().st_mtime
        except OSError:
            continue
        if wt_mtime > index_mtime + 2.0:
            stale.append(
                f"[PLAN-ARCHIVE] Artifact '{cand.name}' is newer than development.kanso/plans/INDEX.md. "
                "Archive the sprint's sanitized implementation_plan*.md AND walkthrough*.md under "
                "development.kanso/plans/YYYY-MM-DD/<subproject>/, strip file:/// links & private paths/IPs, "
                "and index them in development.kanso/plans/INDEX.md."
            )
    return stale


def handle_stop(payload: dict, workspace_root: Path) -> dict:
    if payload.get("continuationActive"):
        return {"decision": "stop"}
    if payload.get("terminationReason") not in (None, "", "NO_TOOL_CALL"):
        return {"decision": "stop"}

    _workspace, vke, _, _ = _load_kanso_modules(workspace_root)
    all_issues: list[str] = []

    reg_report = vke.GateReport()
    vke.check_unregistered_kanso_repos(workspace_root, reg_report)
    all_issues.extend(reg_report.failures)
    all_issues.extend(check_unarchived_walkthroughs(payload, workspace_root))

    for spec in _workspace.ECOSYSTEM_REPOS:
        if spec.is_pages_cdn:
            continue
        repo_dir = workspace_root / spec.name
        if not (repo_dir / ".git").exists():
            continue
        if _git_status_files(repo_dir):
            all_issues.extend(audit_repo(workspace_root, spec.name, allow_no_doc_impact=False))

    if all_issues:
        preview = "\n".join(f"  - {item}" for item in all_issues[:12])
        return {
            "decision": "continue",
            "reason": (
                "Cannot end turn yet — Kanso workspace drift/hygiene violations detected:\n"
                f"{preview}\n"
                "Update the affected supporting docs / fix violations and re-verify with "
                "development.kanso/scripts/ before finishing."
            ),
        }
    return {"decision": "stop"}


def dispatch(payload: dict) -> dict:
    workspace_root = resolve_kanso_workspace(payload)
    if workspace_root is None:
        return {"decision": "stop"} if payload.get("hookEventName") == "Stop" else {"decision": "allow"}

    event = payload.get("hookEventName") or ""
    if event == "PreToolUse":
        return handle_pre_tool_use(payload, workspace_root)
    if event == "Stop":
        return handle_stop(payload, workspace_root)
    return {}


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        sys.stdout.write("{}\n")
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        sys.stdout.write("{}\n")
        return 0
    result = dispatch(payload)
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

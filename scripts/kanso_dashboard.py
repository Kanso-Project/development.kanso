#!/usr/bin/env python3
"""Centralized Kanso-Project monitoring, unreleased-commit detector, and dashboard renderer.

Reuses ``_workspace.py``, ``kanso_status.py``, and ``verify_kanso_ecosystem.py`` so local
CLI runs and ``development.kanso/.github/workflows/ecosystem-dashboard.yml`` share a single
source of truth.

Usage:
  python3 development.kanso/scripts/kanso_dashboard.py --cdn --hygiene
  python3 development.kanso/scripts/kanso_dashboard.py --cdn --ci --issues --hygiene \
      --markdown "$RUNNER_TEMP/dashboard.md" --json "$RUNNER_TEMP/dashboard.json"
  python3 development.kanso/scripts/kanso_dashboard.py --unreleased-targets
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _workspace import ECOSYSTEM_REPO_MAP, ECOSYSTEM_REPOS, GH_ORG, resolve_workspace_root  # noqa: E402
from kanso_status import collect_status  # noqa: E402
import verify_kanso_ecosystem  # noqa: E402

# Repos eligible for versioned release rolls via manual-release.yml
RELEASABLE_WEBEXT_REPOS = frozenset({"gatecrasher-webext"})
DOCS_OR_CI_TOP_DIRS = frozenset({"docs", "plans", ".github", ".agents", ".gemini"})
DOCS_OR_CI_BASENAMES = frozenset({
    "AGENTS.md",
    "WORKSPACE_AGENTS.md",
    "AGENTS.local.md",
    "README.md",
    "LICENSE",
    "LICENSE.txt",
    "CHANGELOG.md",
    "changelog.txt",
    "news.txt",
    "updates.json",
    "updates.xml",
    ".gitignore",
})


def _git(repo_dir: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        text=True,
        capture_output=True,
        check=False,
    )
    return proc.returncode, (proc.stdout or "").strip()


def is_docs_or_ci_path(rel_path: str) -> bool:
    """Return True if *rel_path* is strictly documentation, governance, license, or CI metadata."""
    norm = rel_path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    norm = norm.lstrip("/")
    if not norm:
        return True
    parts = norm.split("/")
    if parts[0] in DOCS_OR_CI_TOP_DIRS:
        return True
    base = parts[-1]
    if base in DOCS_OR_CI_BASENAMES:
        return True
    if norm.lower().endswith(".md"):
        return True
    return False


def is_releasable_repo(repo_name: str) -> bool:
    """Return True if *repo_name* supports versioned manual releases."""
    spec = ECOSYSTEM_REPO_MAP.get(repo_name)
    if spec is None or spec.is_pages_cdn:
        return False
    if spec.name == "repository.kanso":
        return False
    return bool(spec.has_addon_xml) or spec.name in RELEASABLE_WEBEXT_REPOS


_SEMVER_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:\.(omega|piers)\.(\d+))?$")
_CHANNEL_VER_SUFFIX_RE = re.compile(r'(\bversion="[^"]+?)\.(?:omega|piers)\.\d+(")')


def _parse_semver_tag(tag: str) -> tuple[int, int, int, str, int] | None:
    m = _SEMVER_TAG_RE.match((tag or "").strip())
    if not m:
        return None
    return (
        int(m.group(1)),
        int(m.group(2)),
        int(m.group(3)),
        m.group(4) or "",
        int(m.group(5)) if m.group(5) else 0,
    )


def _normalize_channel_addon_xml(raw: str) -> str:
    return _CHANNEL_VER_SUFFIX_RE.sub(r"\1\2", raw)


def _addon_xml_differs_only_in_channel_suffix(repo_dir: Path, ref: str, rel_path: str) -> bool:
    rc_old, old_raw = _git(repo_dir, "show", f"{ref}:{rel_path}")
    rc_new, new_raw = _git(repo_dir, "show", f"HEAD:{rel_path}")
    if rc_old != 0 or rc_new != 0:
        return False
    return _normalize_channel_addon_xml(old_raw) == _normalize_channel_addon_xml(new_raw)


def _latest_channel_tags(repo_dir: Path) -> dict[str, tuple[str, tuple[int, int, int, str, int]]]:
    """Return the highest-SemVer ``v*.omega.*`` / ``v*.piers.*`` tag per channel."""
    rc, out = _git(repo_dir, "tag", "-l", "v*.omega.*", "v*.piers.*")
    if rc != 0 or not out:
        return {}
    best: dict[str, tuple[str, tuple[int, int, int, str, int]]] = {}
    for raw in out.splitlines():
        tag = raw.strip()
        parsed = _parse_semver_tag(tag)
        if not parsed or not parsed[3]:
            continue
        ch = parsed[3]
        key = (parsed[0], parsed[1], parsed[2], parsed[4])
        prev = best.get(ch)
        if prev is None or key > (prev[1][0], prev[1][1], prev[1][2], prev[1][4]):
            best[ch] = (tag, parsed)
    return best


def classify_unreleased_commits(repo_dir: Path, *, include_docs_only: bool = False) -> dict:
    """Inspect commits on HEAD since the latest reachable ``v*`` tag.

    Also reconciles channel-branch releases (``vX.Y.Z.{omega,piers}.N``) when no
    matching bare ``vX.Y.Z`` tag exists on ``main``: if every active channel's latest
    release tag already ships identical runtime code (differing only in docs/CI files
    or ``.omega.N``/``.piers.N`` version suffixes in ``addon.xml``), the repository is
    not falsely flagged as having unreleased code commits.
    """
    rc_head, head_sha = _git(repo_dir, "rev-parse", "--short=7", "HEAD")
    if rc_head != 0:
        head_sha = "-"

    rc_tag, latest_tag = _git(repo_dir, "describe", "--tags", "--abbrev=0", "--match", "v*")
    if rc_tag != 0 or not latest_tag:
        return {
            "latest_tag": None,
            "unreleased_total": 0,
            "code_commits": 0,
            "docs_only_commits": 0,
            "changed_code_files": [],
            "changed_docs_files": [],
            "subjects": [],
            "head_sha": head_sha,
            "release_candidate": False,
        }

    # Gather commit list from latest_tag..HEAD
    rc_log, log_out = _git(repo_dir, "log", f"{latest_tag}..HEAD", "--no-merges", "--pretty=format:%H\t%s")
    if rc_log != 0 or not log_out:
        return {
            "latest_tag": latest_tag,
            "unreleased_total": 0,
            "code_commits": 0,
            "docs_only_commits": 0,
            "changed_code_files": [],
            "changed_docs_files": [],
            "subjects": [],
            "head_sha": head_sha,
            "release_candidate": False,
        }

    code_commits = 0
    docs_only_commits = 0
    subjects: list[str] = []
    code_files: set[str] = set()
    docs_files: set[str] = set()

    for line in log_out.splitlines():
        if "\t" not in line:
            continue
        sha, subj = line.split("\t", 1)
        subjects.append(subj.strip())
        rc_files, files_out = _git(repo_dir, "diff-tree", "--no-commit-id", "--name-only", "-r", sha)
        files = [f.strip() for f in files_out.splitlines() if f.strip()] if rc_files == 0 else []
        commit_has_code = False
        is_release_chore = subj.strip().lower().startswith("chore(release):")
        for f in files:
            if is_docs_or_ci_path(f) or (is_release_chore and f == "addon.xml"):
                docs_files.add(f)
            else:
                code_files.add(f)
                commit_has_code = True
        if commit_has_code:
            code_commits += 1
        else:
            docs_only_commits += 1

    # Reconcile channel-branch releases (vX.Y.Z.{omega,piers}.N) when main lacks a matching bare tag
    base_parsed = _parse_semver_tag(latest_tag)
    if code_commits > 0 and base_parsed is not None and not base_parsed[3]:
        ch_tags = _latest_channel_tags(repo_dir)
        base_tuple = (base_parsed[0], base_parsed[1], base_parsed[2], 0)
        has_newer_channel_tag = any(
            (p[0], p[1], p[2], p[4]) > base_tuple for _, p in ch_tags.values()
        )
        if ch_tags and has_newer_channel_tag:
            unshipped_code: set[str] = set()
            diff_docs: set[str] = set()
            diff_ok = True
            for _ch, (ch_tag, _p) in ch_tags.items():
                rc_diff, diff_out = _git(repo_dir, "diff", "--name-only", f"{ch_tag}..HEAD")
                if rc_diff != 0:
                    diff_ok = False
                    break
                for f in (ln.strip() for ln in diff_out.splitlines() if ln.strip()):
                    if is_docs_or_ci_path(f):
                        diff_docs.add(f)
                    elif f.endswith("addon.xml") and _addon_xml_differs_only_in_channel_suffix(
                        repo_dir, ch_tag, f
                    ):
                        continue
                    else:
                        unshipped_code.add(f)

            if diff_ok and not unshipped_code:
                # Prefer omega tie-break deterministically when omega/piers share version
                eff_tag = max(
                    ch_tags.values(),
                    key=lambda item: (item[1][0], item[1][1], item[1][2], item[1][4], item[1][3] == "omega"),
                )[0]
                rc_ch_log, ch_log_out = _git(
                    repo_dir, "log", f"{eff_tag}..HEAD", "--no-merges", "--pretty=format:%H\t%s"
                )
                reconciled_docs_commits = 0
                reconciled_subjects: list[str] = []
                if rc_ch_log == 0 and ch_log_out:
                    for ln in ch_log_out.splitlines():
                        if "\t" not in ln:
                            continue
                        sha, subj = ln.split("\t", 1)
                        rc_f, f_out = _git(repo_dir, "diff-tree", "--no-commit-id", "--name-only", "-r", sha)
                        c_files = [f.strip() for f in f_out.splitlines() if f.strip()] if rc_f == 0 else []
                        if c_files and all(is_docs_or_ci_path(f) for f in c_files):
                            reconciled_docs_commits += 1
                            reconciled_subjects.append(subj.strip())
                latest_tag = eff_tag
                code_commits = 0
                docs_only_commits = reconciled_docs_commits
                code_files = set()
                docs_files = diff_docs
                subjects = reconciled_subjects

    total = code_commits + docs_only_commits
    candidate = (total > 0) if include_docs_only else (code_commits > 0)
    return {
        "latest_tag": latest_tag,
        "unreleased_total": total,
        "code_commits": code_commits,
        "docs_only_commits": docs_only_commits,
        "changed_code_files": sorted(code_files),
        "changed_docs_files": sorted(docs_files),
        "subjects": subjects,
        "head_sha": head_sha,
        "release_candidate": candidate,
    }


def _gh_api_json(endpoint: str) -> tuple[bool, object]:
    if not shutil.which("gh"):
        return False, None
    proc = subprocess.run(
        ["gh", "api", endpoint],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return False, None
    try:
        return True, json.loads(proc.stdout)
    except json.JSONDecodeError:
        return False, None


def _summarize_workflow_run(r: dict, failed_workflows: list[str] | None = None) -> dict:
    out = {
        "name": r.get("name", ""),
        "event": r.get("event", ""),
        "status": r.get("status", ""),
        "conclusion": r.get("conclusion") or r.get("status", ""),
        "url": r.get("html_url", ""),
        "created_at": r.get("created_at", ""),
    }
    if failed_workflows:
        out["failed_workflows"] = failed_workflows
    return out


def fetch_latest_ci_run(repo_name: str) -> dict | None:
    """Return latest per-workflow GitHub Actions health summary for *repo_name*.

    Inspects the newest completed run per distinct workflow (falling back to an active
    run only when a workflow has no completed run yet) so an unrelated scheduled workflow
    passing (or a self-monitoring run currently ``in_progress``) never masks a failing
    workflow such as ``ecosystem-drift.yml``. Ignores obsolete direct-push runs of
    ``reusable-*.yml`` on ``.github``.
    """
    ok, data = _gh_api_json(f"repos/{GH_ORG}/{repo_name}/actions/runs?per_page=30")
    if not ok or not isinstance(data, dict):
        return None
    runs = data.get("workflow_runs") or []
    if not runs:
        return None

    # Partition newest-first runs by workflow while skipping obsolete .github reusable direct runs
    by_wf: dict[object, list[dict]] = {}
    wf_order: list[object] = []
    for idx, run in enumerate(runs):
        if not isinstance(run, dict):
            continue
        wf_path = str(run.get("path") or "")
        if repo_name == ".github" and Path(wf_path).name.startswith("reusable-"):
            continue
        wf_key = run.get("workflow_id") or wf_path or run.get("name") or idx
        if wf_key not in by_wf:
            by_wf[wf_key] = []
            wf_order.append(wf_key)
        by_wf[wf_key].append(run)

    if not wf_order:
        return None

    latest_per_wf: list[dict] = []
    for wf_key in wf_order:
        wf_runs = by_wf[wf_key]
        chosen = next(
            (
                r
                for r in wf_runs
                if r.get("status") == "completed"
                and r.get("conclusion") not in (None, "", "cancelled", "skipped")
            ),
            wf_runs[0],
        )
        latest_per_wf.append(chosen)

    failed = [
        r for r in latest_per_wf if (r.get("conclusion") or r.get("status")) == "failure"
    ]
    if failed:
        return _summarize_workflow_run(
            failed[0],
            failed_workflows=[str(r.get("name") or r.get("path") or "unknown") for r in failed],
        )
    return _summarize_workflow_run(latest_per_wf[0])


def fetch_open_issue_count(repo_name: str) -> int | None:
    """Return count of open non-PR issues for *repo_name*, or None if unavailable."""
    ok, data = _gh_api_json(f"repos/{GH_ORG}/{repo_name}/issues?state=open&per_page=100")
    if not ok or not isinstance(data, list):
        return None
    return sum(1 for item in data if isinstance(item, dict) and "pull_request" not in item)


def build_dashboard(
    workspace_root: Path,
    *,
    include_cdn: bool = False,
    include_ci: bool = False,
    include_issues: bool = False,
    include_hygiene: bool = False,
    include_docs_only: bool = False,
) -> dict:
    """Collect a unified ecosystem monitoring snapshot across all registered repos."""
    status_rows = collect_status(str(workspace_root), include_cdn=include_cdn)
    status_map = {row["repo"]: row for row in status_rows}
    repos_out: list[dict] = []

    for spec in ECOSYSTEM_REPOS:
        row = status_map.get(spec.name, {"repo": spec.name, "present": False})
        repo_dir = workspace_root / spec.name
        entry: dict = {
            "repo": spec.name,
            "kind": spec.kind,
            "releasable": is_releasable_repo(spec.name),
            "present": bool(row.get("present")),
            "branch": row.get("branch", "-"),
            "dirty": int(row.get("dirty", 0)),
            "main_ver": row.get("main_ver", "-"),
            "channels": row.get("channels", {}),
            "drift": list(row.get("drift", [])),
            "unreleased": None,
            "latest_ci": None,
            "open_issues": None,
        }
        if entry["present"] and (repo_dir / ".git").exists() and not spec.is_pages_cdn:
            entry["unreleased"] = classify_unreleased_commits(
                repo_dir, include_docs_only=include_docs_only
            )
        if include_ci:
            entry["latest_ci"] = fetch_latest_ci_run(spec.name)
        if include_issues and not spec.is_pages_cdn:
            entry["open_issues"] = fetch_open_issue_count(spec.name)
        repos_out.append(entry)

    hygiene = None
    if include_hygiene:
        rep = verify_kanso_ecosystem.run_static_gates(workspace_root)
        wf_warns = sum(1 for w in rep.warnings if w.startswith("[WORKFLOW:"))
        hygiene = {
            "failures": len(rep.failures),
            "warnings": len(rep.warnings),
            "workflow_warnings": wf_warns,
            "pragmas": rep.pragma_count,
            "failure_details": rep.failures[:20],
        }

    candidates = [
        r["repo"]
        for r in repos_out
        if r["releasable"] and r["unreleased"] and r["unreleased"]["release_candidate"]
    ]
    ci_failures = [
        r["repo"]
        for r in repos_out
        if r["latest_ci"] and r["latest_ci"]["conclusion"] == "failure"
    ]
    cdn_drift = [r["repo"] for r in repos_out if r["drift"]]
    total_issues = sum(r["open_issues"] or 0 for r in repos_out if r["open_issues"] is not None)

    has_attention = bool(
        ci_failures
        or cdn_drift
        or candidates
        or (hygiene and hygiene["failures"] > 0)
    )
    return {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repos": repos_out,
        "hygiene": hygiene,
        "summary": {
            "total_repos": len(repos_out),
            "present_repos": sum(1 for r in repos_out if r["present"]),
            "release_candidates": candidates,
            "ci_failures": ci_failures,
            "cdn_drift": cdn_drift,
            "open_issues": total_issues if include_issues else None,
            "has_attention": has_attention,
        },
    }


def _ci_badge(ci: dict | None) -> str:
    if not ci:
        return "—"
    conc = ci.get("conclusion", "")
    url = ci.get("url", "")
    icon = {
        "success": "✅",
        "failure": "❌",
        "cancelled": "⚪",
        "skipped": "⚪",
        "in_progress": "🔄",
        "queued": "⏳",
    }.get(conc, "ℹ️")
    label = f"{icon} {conc}"
    return f"[{label}]({url})" if url else label


def _unreleased_cell(unrel: dict | None, releasable: bool) -> str:
    if not unrel:
        return "—"
    if not unrel.get("latest_tag"):
        return "no tag"
    total = unrel.get("unreleased_total", 0)
    code = unrel.get("code_commits", 0)
    docs = unrel.get("docs_only_commits", 0)
    if total == 0:
        return f"clean (`{unrel['latest_tag']}`)"
    marker = "🚀 " if (releasable and unrel.get("release_candidate")) else ""
    return f"{marker}{code} code / {docs} doc (`>{unrel['latest_tag']}`)"


def render_markdown(snapshot: dict) -> str:
    """Render a clean GitHub-Flavored Markdown dashboard for step summaries and the pinned issue."""
    s = snapshot["summary"]
    h = snapshot.get("hygiene")
    lines = [
        "## Kanso-Project Ecosystem Status Dashboard",
        "",
        f"_Updated: `{snapshot['generated_at']}`_",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| Repositories Present | `{s['present_repos']} / {s['total_repos']}` |",
        f"| Release Candidates (unreleased code) | `{len(s['release_candidates'])}` |",
        f"| CI Failures (latest run) | `{len(s['ci_failures'])}` |",
        f"| CDN / Pin Drift | `{len(s['cdn_drift'])}` |",
    ]
    if s.get("open_issues") is not None:
        lines.append(f"| Open Issues (non-PR) | `{s['open_issues']}` |")
    if h is not None:
        lines.append(
            f"| Hygiene Gate | `failures={h['failures']}` · `warnings={h['warnings']}` "
            f"(`workflow={h['workflow_warnings']}`) · `pragmas={h['pragmas']}` |"
        )

    lines.extend([
        "",
        "| Repository | Version | Channel Pins / CDN | Unreleased | Latest CI | Issues | Flags |",
        "| :--- | :---: | :--- | :--- | :---: | :---: | :--- |",
    ])
    for r in snapshot["repos"]:
        url = f"https://github.com/{GH_ORG}/{r['repo']}"
        if not r["present"]:
            lines.append(f"| [`{r['repo']}`]({url}) | — | — | missing | {_ci_badge(r['latest_ci'])} | — | missing |")
            continue
        pins = []
        for ch, info in (r.get("channels") or {}).items():
            ver = info.get("repo_pin", "-")
            if ver == "-":
                ver = info.get("branch", "-")
            cdn = info.get("cdn")
            if cdn and cdn != ver:
                pins.append(f"`{ch}:{ver}` (cdn:`{cdn}`)")
            else:
                pins.append(f"`{ch}:{ver}`")
        pin_str = " ".join(pins) or "—"
        unrel_str = _unreleased_cell(r.get("unreleased"), r.get("releasable", False))
        issues_str = str(r["open_issues"]) if r.get("open_issues") is not None else "—"
        flags = ", ".join(r["drift"]) if r["drift"] else ("dirty" if r["dirty"] else "ok")
        lines.append(
            f"| [`{r['repo']}`]({url}) | `{r['main_ver']}` | {pin_str} | {unrel_str} | "
            f"{_ci_badge(r['latest_ci'])} | {issues_str} | `{flags}` |"
        )

    if s["release_candidates"]:
        joined = ",".join(s["release_candidates"])
        lines.extend([
            "",
            "### Ready to Release",
            "",
            f"Candidate repo(s): `{joined}`",
            "",
            "- Trigger **Manual Release & Version Roll** (`manual-release.yml`) with "
            "`targets: auto-unreleased` and `dry_run: true` to preview bumps first.",
            "- Local CLI equivalent: "
            f"`python3 development.kanso/scripts/kanso_release.py {' '.join(r for r in s['release_candidates'] if r != 'gatecrasher-webext')} --bump patch --dry-run`",
        ])

    if h and h.get("failure_details"):
        lines.extend(["", "### Static Gate Failures", ""])
        for detail in h["failure_details"]:
            lines.append(f"- `{detail}`")

    return "\n".join(lines) + "\n"


def render_table(snapshot: dict) -> str:
    header = f"{'Repository':<38} {'Ver':<8} {'Unreleased':<28} {'CI':<12} {'Flags'}"
    lines = [header, "-" * len(header)]
    for r in snapshot["repos"]:
        ci = r["latest_ci"]["conclusion"] if r.get("latest_ci") else "-"
        unrel = r.get("unreleased")
        if not unrel:
            unrel_s = "-"
        elif not unrel.get("latest_tag"):
            unrel_s = "no-tag"
        elif unrel["unreleased_total"] == 0:
            unrel_s = f"clean ({unrel['latest_tag']})"
        else:
            unrel_s = f"{unrel['code_commits']}c/{unrel['docs_only_commits']}d >{unrel['latest_tag']}"
        flags = ", ".join(r["drift"]) if r["drift"] else ("dirty" if r["dirty"] else "ok")
        lines.append(f"{r['repo']:<38} {r['main_ver']:<8} {unrel_s:<28} {ci:<12} {flags}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Kanso-Project ecosystem monitoring & unreleased-commit dashboard.")
    parser.add_argument("--workspace-dir", default=None, help="Explicit workspace root containing development.kanso/.")
    parser.add_argument("--cdn", action="store_true", help="Compare local pins against live GitHub Pages CDN.")
    parser.add_argument("--ci", action="store_true", help="Query latest GitHub Actions run conclusion per repo via gh.")
    parser.add_argument("--issues", action="store_true", help="Query open non-PR issue counts per repo via gh.")
    parser.add_argument("--hygiene", action="store_true", help="Run static portability & workflow hygiene checks.")
    parser.add_argument(
        "--include-docs-only",
        action="store_true",
        help="Count docs/CI-only commits as release candidates.",
    )
    parser.add_argument("--markdown", default=None, help="Write GitHub-Flavored Markdown dashboard to this file.")
    parser.add_argument("--json", dest="json_path", default=None, help="Write structured JSON snapshot to this file.")
    parser.add_argument(
        "--unreleased-targets",
        action="store_true",
        help="Print comma-separated releasable repos with unreleased commits and exit.",
    )
    parser.add_argument(
        "--fail-on-drift",
        action="store_true",
        help="Exit 1 when CI failures, CDN drift, or static hygiene failures are detected.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    workspace_root = resolve_workspace_root(args.workspace_dir)
    snapshot = build_dashboard(
        workspace_root,
        include_cdn=args.cdn,
        include_ci=args.ci,
        include_issues=args.issues,
        include_hygiene=args.hygiene,
        include_docs_only=args.include_docs_only,
    )

    if args.unreleased_targets:
        print(",".join(snapshot["summary"]["release_candidates"]))
        return 0

    if args.markdown:
        md_path = Path(args.markdown)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(render_markdown(snapshot), encoding="utf-8", newline="\n")

    if args.json_path:
        js_path = Path(args.json_path)
        js_path.parent.mkdir(parents=True, exist_ok=True)
        js_path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(render_table(snapshot))
    h = snapshot.get("hygiene")
    if h is not None:
        print(
            f"\nHygiene: failures={h['failures']} warnings={h['warnings']} "
            f"(workflow={h['workflow_warnings']}) pragmas={h['pragmas']}"
        )
    cands = snapshot["summary"]["release_candidates"]
    if cands:
        print(f"Release candidates: {', '.join(cands)}")

    if args.fail_on_drift:
        s = snapshot["summary"]
        if s["ci_failures"] or s["cdn_drift"] or (h and h["failures"] > 0):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

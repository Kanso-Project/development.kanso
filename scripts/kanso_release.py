#!/usr/bin/env python3
"""Unified multi-addon, multi-channel release orchestrator for Kanso-Project.

Automates the entire tag-based release lifecycle across one or more add-ons in
dependency order:
  1. Pre-flight verification gate per add-on (verify_all.py or ruff+compileall+pytest).
  2. Version bump & metadata sync across addon.xml, news.txt (<=32-char dividers),
     and changelog.txt on `main`.
  3. Clean merge of `main` into each channel branch (`omega`, `piers`) while
     preserving channel-suffixed <import> pins in addon.xml, enforcing zero
     code/test drift vs `main`, and prepending channel-versioned news/changelog headers.
  4. Non-interactive commits (`--no-gpg-sign`) and annotated tags (`--no-sign`),
     embedding `[skip-repo-dispatch]` when releasing multiple tags/addons in one batch.
  5. Single push + GitHub Actions Release watch + ONE batched `batch_update` dispatch
     to `repository.kanso` (eliminating cascading/cancelled Pages deploys!).
  6. GitHub Pages monitor (with automatic retry once if Pages stalls) + live CDN
     verification (addons.xml.gz, .sha256, .md5, ZIP download & internal addon.xml
     version check) + local `repository.kanso` fast-forward sync.

Examples:
  # Dry-run check across two add-ons:
  python3 development.kanso/scripts/kanso_release.py plugin.autowidget.kanso plugin.video.kanso --bump patch --dry-run

  # Full release across omega + piers with batched repository.kanso publish:
  python3 development.kanso/scripts/kanso_release.py plugin.autowidget.kanso plugin.video.kanso \\
      --bump patch --title "Release Summary" -m "Highlight 1;Highlight 2"
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _workspace import CDN_BASE, GH_ORG, resolve_workspace_root  # noqa: E402

KANSO_ROOT = str(resolve_workspace_root())
MAX_DIVIDER_LEN = 32

# Dependency-ordered add-on catalog
ADDON_SPECS: dict[str, dict] = {
    "resource.images.studios.kanso.coloured": {
        "order": 10,
        "channels": ("repo",),
        "branch_per_channel": False,
        "news_style": "plain",
    },
    "resource.images.studios.kanso.white": {
        "order": 11,
        "channels": ("repo",),
        "branch_per_channel": False,
        "news_style": "plain",
    },
    "plugin.autowidget.kanso": {
        "order": 20,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "autowidget",
        "code_paths": ("resources/", "tests/", "service.py", "main.py"),
    },
    "service.kanso.gatecrasher": {
        "order": 25,
        "channels": ("omega", "piers"),
        "branch_per_channel": False,
        "news_style": "plain",
    },
    "metadata.anime.kanso": {
        "order": 26,
        "channels": ("omega", "piers"),
        "branch_per_channel": False,
        "news_style": "plain",
    },
    "service.kanso": {
        "order": 30,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "plain",
        "code_paths": ("resources/", "tests/", "service.py"),
    },
    "service.kanso.megacloud": {
        "order": 35,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "plain",
        "code_paths": ("resources/", "tests/"),
    },
    "service.scraper.kanso": {
        "order": 40,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "plain",
        "code_paths": ("lib/", "resources/", "tests/"),
    },
    "context.kanso": {
        "order": 45,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "plain",
        "code_paths": ("resources/", "tests/", "default.py"),
    },
    "service.subtitles.kanso": {
        "order": 46,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "plain",
        "code_paths": ("resources/", "tests/", "service.py"),
    },
    "plugin.video.kanso": {
        "order": 50,
        "channels": ("omega", "piers"),
        "branch_per_channel": True,
        "news_style": "kanso",
        "code_paths": ("default.py", "resources/", "tests/"),
    },
}


def run_cmd(cmd: list[str], cwd: str | None = None, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout or ''}\nSTDERR:\n{proc.stderr or ''}"
        )
    return proc


def calculate_next_version(current_ver: str, bump: str = "patch", explicit: str | None = None) -> str:
    if explicit:
        return explicit.lstrip("v").strip()
    base = re.split(r"[-+]", current_ver.strip())[0]
    nums = [int(p) for p in re.findall(r"\d+", base)[:3]]
    while len(nums) < 3:
        nums.append(0)
    if bump == "major":
        return f"{nums[0] + 1}.0.0"
    if bump == "minor":
        return f"{nums[0]}.{nums[1] + 1}.0"
    return f"{nums[0]}.{nums[1]}.{nums[2] + 1}"


def replace_addon_xml_version(xml_text: str, addon_id: str, new_ver: str) -> str:
    """Safely update ONLY the <addon ... version="..."> attribute (never <?xml version="1.0"?>)."""
    pattern = rf'(<addon\b[^>]*\bid="{re.escape(addon_id)}"[^>]*\bversion=")([^"]+)(")'
    updated, n = re.subn(pattern, rf"\g<1>{new_ver}\g<3>", xml_text, count=1, flags=re.DOTALL)
    if n == 0:
        pattern_alt = rf'(<addon\b[^>]*\bversion=")([^"]+)("[^>]*\bid="{re.escape(addon_id)}")'
        updated, n = re.subn(pattern_alt, rf"\g<1>{new_ver}\g<3>", xml_text, count=1, flags=re.DOTALL)
    if n == 0:
        raise RuntimeError(f"Could not locate version attribute for addon id={addon_id!r}")
    root = ET.fromstring(updated)
    if root.attrib.get("id") != addon_id or root.attrib.get("version") != new_ver:
        raise RuntimeError(f"Post-edit addon.xml verification failed for {addon_id}")
    return updated


def sync_dependency_imports(xml_text: str, dep_versions: dict[str, str]) -> str:
    """Update <import addon="<dep>" version="..."/> pins for dependencies released in the same batch."""
    if not dep_versions:
        return xml_text
    updated = xml_text
    for dep_id, dep_ver in dep_versions.items():
        if not dep_ver:
            continue
        pat_a = rf'(<import\b[^>]*\baddon="{re.escape(dep_id)}"[^>]*\bversion=")([^"]+)(")'
        updated, n = re.subn(pat_a, rf"\g<1>{dep_ver}\g<3>", updated, flags=re.DOTALL)
        if n == 0:
            pat_b = rf'(<import\b[^>]*\bversion=")([^"]+)("[^>]*\baddon="{re.escape(dep_id)}")'
            updated, _ = re.subn(pat_b, rf"\g<1>{dep_ver}\g<3>", updated, flags=re.DOTALL)
    ET.fromstring(updated)
    return updated


def preserve_channel_imports(
    main_xml: str,
    channel_xml: str,
    addon_id: str,
    channel_ver: str,
    dep_versions: dict[str, str] | None = None,
) -> str:
    """Merge channel version while preserving channel-pinned <import> versions from channel_xml."""
    base = replace_addon_xml_version(channel_xml, addon_id, channel_ver)
    if dep_versions:
        base = sync_dependency_imports(base, dep_versions)
    # Also copy updated <news> block from main_xml if present in both (e.g., plugin.autowidget.kanso)
    m_news = re.search(r"<news>.*?</news>", main_xml, flags=re.DOTALL)
    if m_news and "<news>" in base:
        base = re.sub(r"<news>.*?</news>", lambda _: m_news.group(0), base, count=1, flags=re.DOTALL)
    ET.fromstring(base)
    return base


def format_kanso_news_block(ver: str, title: str, bullets: list[str]) -> str:
    banner = (title or f"Release v{ver}").strip()
    wrapped = [
        textwrap.fill(b.lstrip("-*• ").strip(), width=72, initial_indent="  * ", subsequent_indent="    ")
        for b in bullets
        if b.strip()
    ]
    return (
        f"========================\n"
        f"[B]KANSO v{ver}[/B]\n"
        f"{banner}\n"
        f"========================\n\n"
        f"v{ver} Highlights:\n"
        + "\n".join(wrapped)
        + "\n\n"
    )


def format_kanso_changelog_block(ver: str, title: str, bullets: list[str], today: str | None = None) -> str:
    date_str = today or datetime.date.today().strftime("%Y-%m-%d")
    heading = (title or f"Release v{ver}").strip()
    lines = [f"Changelog v{ver} ({date_str}):", f"- {heading}:"]
    for b in bullets:
        clean = b.lstrip("-*• ").strip()
        if clean:
            lines.append(f"  - {clean}")
    return "\n".join(lines) + "\n\n"


def format_autowidget_changelog_block(ver: str, bullets: list[str]) -> str:
    lines = [f"[B]{ver}[/B]"]
    for b in bullets:
        clean = b.lstrip("-*• ").strip()
        if clean:
            lines.append(f"- {clean}")
    return "\n".join(lines) + "\n\n"


def trim_addon_news(news_text: str, max_chars: int = 1400) -> str:
    """Keep the newest version blocks in addon.xml <news> strictly under Kodi's 1,500-char limit."""
    text = (news_text or "").strip()
    if len(text) <= max_chars:
        return text
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if not blocks:
        return text[:max_chars]
    kept: list[str] = []
    for block in blocks:
        candidate = "\n\n".join(kept + [block])
        if len(candidate) <= max_chars:
            kept.append(block)
        else:
            break
    if kept:
        return "\n\n".join(kept)
    # Single newest block alone exceeds max_chars: trim cleanly at line boundary
    head = blocks[0]
    if len(head) <= max_chars:
        return head
    lines = head.splitlines()
    out_lines: list[str] = []
    for ln in lines:
        cand = "\n".join(out_lines + [ln])
        if len(cand) <= max_chars - 3:
            out_lines.append(ln)
        else:
            break
    if out_lines:
        return "\n".join(out_lines) + "..."
    return head[: max(0, max_chars - 3)].rstrip() + "..."


def update_addon_metadata_files(
    repo_dir: str,
    addon_id: str,
    new_ver: str,
    title: str,
    bullets: list[str],
    news_style: str,
    dep_versions: dict[str, str] | None = None,
) -> None:
    xml_path = os.path.join(repo_dir, "addon.xml")
    with open(xml_path, "r", encoding="utf-8") as fh:
        raw_xml = fh.read()
    new_xml = replace_addon_xml_version(raw_xml, addon_id, new_ver)
    if dep_versions:
        new_xml = sync_dependency_imports(new_xml, dep_versions)
    if news_style == "autowidget" and bullets and "<news>" in new_xml:
        news_items = "\n".join(f"- {b.lstrip('-*• ').strip()}" for b in bullets if b.strip())
        m_news = re.search(r"<news>(.*?)</news>", new_xml, flags=re.DOTALL)
        if m_news:
            existing_body = m_news.group(1).strip()
            combined = f"v{new_ver}\n{news_items}" + (f"\n\n{existing_body}" if existing_body else "")
            trimmed = trim_addon_news(combined, max_chars=1400)
            new_xml = re.sub(
                r"<news>.*?</news>",
                lambda _: f"<news>{trimmed}</news>",
                new_xml,
                count=1,
                flags=re.DOTALL,
            )
            ET.fromstring(new_xml)
    with open(xml_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_xml)

    news_path = os.path.join(repo_dir, "news.txt")
    if os.path.isfile(news_path) and bullets:
        with open(news_path, "r", encoding="utf-8") as fh:
            old_news = fh.read()
        if news_style == "kanso":
            block = format_kanso_news_block(new_ver, title, bullets)
            with open(news_path, "w", encoding="utf-8") as fh:
                fh.write(block + old_news.lstrip())
        elif news_style == "autowidget":
            lines = [f"Kanso AutoWidget v{new_ver}", "=" * 32]
            lines.extend(f"- {b.lstrip('-*• ').strip()}" for b in bullets if b.strip())
            with open(news_path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")

    chg_path = os.path.join(repo_dir, "changelog.txt")
    if os.path.isfile(chg_path) and bullets:
        with open(chg_path, "r", encoding="utf-8") as fh:
            old_chg = fh.read()
        if news_style == "kanso":
            block = format_kanso_changelog_block(new_ver, title, bullets)
        elif news_style == "autowidget":
            block = format_autowidget_changelog_block(new_ver, bullets)
        else:
            block = format_kanso_changelog_block(new_ver, title, bullets)
        with open(chg_path, "w", encoding="utf-8") as fh:
            fh.write(block + old_chg.lstrip())


def run_preflight(repo_dir: str, addon_id: str) -> None:
    print(f"  [Pre-flight] {addon_id}...")
    verify_script = os.path.join(repo_dir, "scripts", "verify_all.py")
    if os.path.isfile(verify_script):
        run_cmd([sys.executable, verify_script, "--fail-below", "95", "--workers", "auto"], cwd=repo_dir, capture=False)
        return
    if shutil.which("ruff"):
        run_cmd(["ruff", "check", "--select", "E9,F63,F7,F82,F811,F405,F541", "."], cwd=repo_dir, capture=False)
    run_cmd([sys.executable, "-m", "compileall", "-q", "-x", r"py2_raise\.py", "."], cwd=repo_dir, capture=False)
    tests_dir = os.path.join(repo_dir, "tests")
    if os.path.isdir(tests_dir):
        run_cmd([sys.executable, "-W", "default", "-m", "pytest", "-q", "tests"], cwd=repo_dir, capture=False)


def run_doc_preflight(
    addon_ids: list[str],
    workspace_root: str = KANSO_ROOT,
    skip_doc_check: bool = False,
    runner=None,
) -> None:
    """Validate target repos' docs/portability and rendered ecosystem blocks before cutting tags."""
    if skip_doc_check:
        print(
            "  [WARN] --skip-doc-check specified; bypassing pre-tag documentation, portability, "
            "and rendered ecosystem catalog gates!"
        )
        return

    exec_fn = runner or run_cmd
    verify_script = os.path.join(_SCRIPTS_DIR, "verify_kanso_ecosystem.py")
    render_script = os.path.join(_SCRIPTS_DIR, "render_ecosystem_docs.py")

    verify_cmd = [sys.executable, verify_script, "--workspace-dir", str(workspace_root), "--checks-only"]
    for aid in addon_ids:
        verify_cmd.extend(["--repo", aid])
    print(f"  [Doc Pre-flight] Verifying portability & doc gates for {', '.join(addon_ids)}...")
    exec_fn(verify_cmd, cwd=str(workspace_root), capture=False)

    render_cmd = [sys.executable, render_script, "--workspace-dir", str(workspace_root), "--check"]
    print("  [Doc Pre-flight] Checking marker-generated ecosystem catalog & channel tables...")
    exec_fn(render_cmd, cwd=str(workspace_root), capture=False)


def build_batch_updates_payload(released: list[dict]) -> list[dict]:
    """Build repository.kanso `batch_update` client_payload.updates array."""
    updates: list[dict] = []
    for item in released:
        for ch, tag in item["channel_tags"].items():
            updates.append({
                "addon_id": item["addon_id"],
                "channel": ch,
                "tag": tag,
            })
    return updates


def merge_and_tag_channels(
    repo_dir: str,
    addon_id: str,
    base_ver: str,
    spec: dict,
    title: str,
    bullets: list[str],
    skip_repo_dispatch: bool,
    channel_dep_versions: dict[str, dict[str, str]] | None = None,
) -> dict[str, str]:
    """Merge main -> omega/piers, preserve channel <import> pins, assert 0 code drift, tag."""
    channel_tags: dict[str, str] = {}
    if not spec.get("branch_per_channel"):
        for ch in spec["channels"]:
            channel_tags[ch] = f"v{base_ver}"
        return channel_tags

    main_xml = run_cmd(["git", "show", "main:addon.xml"], cwd=repo_dir).stdout
    main_news_head = ""
    main_chg_head = ""
    if spec.get("news_style") == "kanso":
        full_news = run_cmd(["git", "show", "main:news.txt"], cwd=repo_dir).stdout
        parts_n = re.split(r"(?m)^={16,}\n\[B\]KANSO v", full_news)
        if len(parts_n) >= 2:
            main_news_head = f"========================\n[B]KANSO v{parts_n[1]}"
    if os.path.isfile(os.path.join(repo_dir, "changelog.txt")):
        full_chg = run_cmd(["git", "show", "main:changelog.txt"], cwd=repo_dir).stdout
        parts_c = re.split(r"(?m)^Changelog v", full_chg)
        if len(parts_c) >= 2:
            main_chg_head = f"Changelog v{parts_c[1]}"

    try:
        for ch in spec["channels"]:
            ch_ver = f"{base_ver}.{ch}.1"
            tag = f"v{ch_ver}"
            run_cmd(["git", "checkout", ch], cwd=repo_dir)
            old_xml = open(os.path.join(repo_dir, "addon.xml"), "r", encoding="utf-8").read()
            old_news = open(os.path.join(repo_dir, "news.txt"), "r", encoding="utf-8").read() if os.path.isfile(os.path.join(repo_dir, "news.txt")) else ""
            old_chg = open(os.path.join(repo_dir, "changelog.txt"), "r", encoding="utf-8").read() if os.path.isfile(os.path.join(repo_dir, "changelog.txt")) else ""

            run_cmd(["git", "merge", "--no-commit", "--no-ff", "main"], cwd=repo_dir, check=False)
            unmerged = [
                ln.strip()
                for ln in run_cmd(["git", "diff", "--name-only", "--diff-filter=U"], cwd=repo_dir).stdout.splitlines()
                if ln.strip()
            ]
            unexpected = set(unmerged) - {"addon.xml", "news.txt", "changelog.txt"}
            if unexpected:
                run_cmd(["git", "merge", "--abort"], cwd=repo_dir, check=False)
                raise RuntimeError(f"Unexpected merge conflicts on {addon_id}/{ch}: {sorted(unexpected)}")

            ch_deps = (channel_dep_versions or {}).get(ch)
            merged_xml = preserve_channel_imports(main_xml, old_xml, addon_id, ch_ver, dep_versions=ch_deps)
            with open(os.path.join(repo_dir, "addon.xml"), "w", encoding="utf-8") as fh:
                fh.write(merged_xml)

            if spec.get("news_style") == "kanso":
                if main_news_head and os.path.isfile(os.path.join(repo_dir, "news.txt")):
                    ch_news = main_news_head.replace(f"[B]KANSO v{base_ver}[/B]", f"[B]KANSO v{ch_ver}[/B]", 1)
                    with open(os.path.join(repo_dir, "news.txt"), "w", encoding="utf-8") as fh:
                        fh.write(ch_news + old_news)
                if main_chg_head and os.path.isfile(os.path.join(repo_dir, "changelog.txt")):
                    ch_chg = main_chg_head.replace(f"Changelog v{base_ver} ", f"Changelog v{ch_ver} ", 1)
                    with open(os.path.join(repo_dir, "changelog.txt"), "w", encoding="utf-8") as fh:
                        fh.write(ch_chg + old_chg)
            else:
                if "news.txt" in unmerged:
                    run_cmd(["git", "checkout", "--theirs", "news.txt"], cwd=repo_dir)
                if main_chg_head and os.path.isfile(os.path.join(repo_dir, "changelog.txt")):
                    ch_chg = main_chg_head.replace(f"Changelog v{base_ver} ", f"Changelog v{ch_ver} ", 1)
                    with open(os.path.join(repo_dir, "changelog.txt"), "w", encoding="utf-8") as fh:
                        fh.write(ch_chg + old_chg)
                elif "changelog.txt" in unmerged:
                    run_cmd(["git", "checkout", "--theirs", "changelog.txt"], cwd=repo_dir)

            # Verify zero code/test drift vs main
            existing_code_paths = [p for p in spec.get("code_paths", ()) if os.path.exists(os.path.join(repo_dir, p))]
            if existing_code_paths:
                diff_out = run_cmd(["git", "diff", "main", "--", *existing_code_paths], cwd=repo_dir).stdout.strip()
                if diff_out:
                    raise RuntimeError(f"Code/test drift detected between main and {ch} on {addon_id}")

            to_stage = ["addon.xml"] + [f for f in ("news.txt", "changelog.txt") if os.path.isfile(os.path.join(repo_dir, f))]
            run_cmd(["git", "add", *to_stage], cwd=repo_dir)
            commit_msg = f"release({ch}): merge v{base_ver} -> {tag}"
            run_cmd(["git", "commit", "--no-gpg-sign", "-m", commit_msg], cwd=repo_dir)

            tag_msg = f"Release {tag}" + (f": {title}" if title else "")
            if skip_repo_dispatch:
                tag_msg += "\n\n[skip-repo-dispatch]"
            run_cmd(["git", "tag", "-a", tag, "-m", tag_msg, "--no-sign"], cwd=repo_dir)
            channel_tags[ch] = tag
    finally:
        run_cmd(["git", "checkout", "main"], cwd=repo_dir, check=False)

    return channel_tags


def wait_for_addon_releases(released: list[dict], timeout_s: int = 600) -> None:
    """Wait for all pushed tag Release workflows to complete successfully."""
    pending = {
        (item["addon_id"], tag)
        for item in released
        for tag in ([f"v{item['version']}"] + list(item["channel_tags"].values()))
    }
    deadline = time.time() + timeout_s
    print(f"\n⏳ Waiting for {len(pending)} GitHub Release workflow(s) to succeed...")
    while pending and time.time() < deadline:
        for addon_id, tag in list(pending):
            res = run_cmd(
                [
                    "gh", "run", "list",
                    "-R", f"{GH_ORG}/{addon_id}",
                    "--limit", "10",
                    "--json", "databaseId,headBranch,status,conclusion,workflowName",
                ],
                check=False,
            )
            if res.returncode != 0 or not res.stdout.strip():
                continue
            for run in json.loads(res.stdout):
                if run.get("headBranch") == tag and "Release" in (run.get("workflowName") or ""):
                    if run.get("status") == "completed":
                        if run.get("conclusion") != "success":
                            raise RuntimeError(
                                f"Release workflow failed for {addon_id} {tag} "
                                f"(run #{run.get('databaseId')}: {run.get('conclusion')})"
                            )
                        print(f"  ✓ {addon_id} {tag} Release succeeded (#{run.get('databaseId')})")
                        pending.discard((addon_id, tag))
                    break
        if pending:
            time.sleep(10)
    if pending:
        raise TimeoutError(f"Timed out waiting for releases: {sorted(pending)}")


def trigger_batch_repository_publish(updates: list[dict]) -> None:
    print(f"\n📦 Dispatching ONE batched update to {GH_ORG}/repository.kanso ({len(updates)} target(s))...")
    payload = json.dumps({"event_type": "batch_update", "client_payload": {"updates": updates}})
    proc = subprocess.run(
        ["gh", "api", f"repos/{GH_ORG}/repository.kanso/dispatches", "-X", "POST", "--input", "-"],
        input=payload,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to dispatch batch_update to repository.kanso:\n{proc.stderr}")
    print("  ✓ batch_update dispatched.")


def should_retry_pages_build(
    latest_build: dict | None,
    latest_run: dict | None,
    now_utc: datetime.datetime | None = None,
    stall_secs: int = 180,
) -> bool:
    """Return True when GitHub Pages has failed or stalled in 'building' without an active run."""
    if isinstance(latest_run, dict):
        if latest_run.get("status") in ("in_progress", "queued"):
            return False
        if latest_run.get("status") == "completed" and latest_run.get("conclusion") == "failure":
            return True
    if not isinstance(latest_build, dict):
        return False
    status = str(latest_build.get("status") or "").lower()
    if status == "errored":
        return True
    if status == "building":
        created = str(latest_build.get("created_at") or "").strip()
        if created:
            try:
                created_dt = datetime.datetime.fromisoformat(created.replace("Z", "+00:00"))
                now_dt = now_utc or datetime.datetime.now(datetime.timezone.utc)
                if (now_dt - created_dt).total_seconds() >= stall_secs:
                    return True
            except ValueError:
                return False
    return False


def sync_local_repository_kanso(repo_kanso_dir: str, runner=None) -> None:
    """Fast-forward local repository.kanso and sync submodule checkouts post-release."""
    if not os.path.isdir(repo_kanso_dir):
        return
    exec_fn = runner or run_cmd
    exec_fn(["git", "pull", "--ff-only"], cwd=repo_kanso_dir, check=False)
    exec_fn(["git", "submodule", "update", "--init"], cwd=repo_kanso_dir, check=False)


def verify_live_cdn_batch(updates: list[dict], timeout_s: int = 480) -> None:
    """Poll live CDN until all released (channel, addon_id, version) ZIPs & checksums verify."""
    print(f"\n🌐 Verifying {len(updates)} target(s) live on {CDN_BASE}...")
    by_channel: dict[str, list[tuple[str, str]]] = {}
    for u in updates:
        by_channel.setdefault(u["channel"], []).append((u["addon_id"], u["tag"].lstrip("v")))

    deadline = time.time() + timeout_s
    retried_pages = False
    while time.time() < deadline:
        all_ok = True
        for ch, items in by_channel.items():
            base = f"{CDN_BASE}/{ch}/zips"
            try:
                xml_bytes = urllib.request.urlopen(f"{base}/addons.xml", timeout=15).read()
                md5_live = urllib.request.urlopen(f"{base}/addons.xml.md5", timeout=15).read().decode().strip()
                if hashlib.md5(xml_bytes).hexdigest() != md5_live:
                    all_ok = False
                    continue
                root = ET.fromstring(xml_bytes)
                for aid, expected_ver in items:
                    node = root.find(f"./addon[@id='{aid}']")
                    if node is None or node.attrib.get("version") != expected_ver:
                        all_ok = False
                        break
                    zbytes = urllib.request.urlopen(f"{base}/{aid}/{aid}-{expected_ver}.zip", timeout=30).read()
                    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
                        inner = ET.fromstring(zf.read(f"{aid}/addon.xml"))
                        if inner.attrib.get("version") != expected_ver:
                            all_ok = False
                            break
            except Exception:
                all_ok = False
                break
        if all_ok:
            print("  ✓ All channels, addons.xml MD5s, and ZIPs verified live on CDN!")
            return

        # If the latest Pages build failed or stalled in 'building' without a runner, trigger one clean retry
        if not retried_pages:
            latest_run = None
            res = run_cmd(
                ["gh", "run", "list", "-R", f"{GH_ORG}/kanso-project.github.io", "-L", "1", "--json", "status,conclusion"],
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                runs = json.loads(res.stdout)
                if runs:
                    latest_run = runs[0]
            latest_build = None
            res_b = run_cmd(
                ["gh", "api", f"repos/{GH_ORG}/kanso-project.github.io/pages/builds/latest"],
                check=False,
            )
            if res_b.returncode == 0 and res_b.stdout.strip():
                try:
                    latest_build = json.loads(res_b.stdout)
                except ValueError:
                    latest_build = None
            if should_retry_pages_build(latest_build, latest_run):
                print("  ⚠️  GitHub Pages deploy failed/stalled; triggering automatic retry...")
                run_cmd(["gh", "api", "-X", "POST", f"repos/{GH_ORG}/kanso-project.github.io/pages/builds"], check=False)
                retried_pages = True
        time.sleep(15)

    raise TimeoutError(f"Timed out waiting for live CDN propagation across {by_channel}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Unified multi-addon, multi-channel Kanso-Project release orchestrator.")
    parser.add_argument("addons", nargs="+", choices=sorted(ADDON_SPECS.keys()), help="One or more add-on repositories to release.")
    parser.add_argument("--bump", choices=("patch", "minor", "major"), default="patch", help="Semantic version bump (default: patch).")
    parser.add_argument("--version", dest="explicit_version", default="", help="Explicit base version (only when releasing a single add-on).")
    parser.add_argument("--title", default="", help="Short release title banner (<=32 chars recommended).")
    parser.add_argument("-m", "--message", default="", help="Semicolon- or newline-separated changelog/news highlights.")
    parser.add_argument("--skip-tests", action="store_true", help="Skip local pre-flight test suites.")
    parser.add_argument(
        "--skip-doc-check",
        action="store_true",
        help="Emergency bypass for pre-tag verify_kanso_ecosystem.py & render_ecosystem_docs.py --check gates (prints loud warning).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate plan, versions, and pre-flight gates without mutating git or pushing.")
    parser.add_argument("--no-push", action="store_true", help="Commit and tag locally without pushing to origin.")
    parser.add_argument(
        "--include-published",
        action="append",
        default=[],
        help="Include an already-released addon:channel:tag target in the batched repository.kanso dispatch and CDN verification.",
    )
    args = parser.parse_args()

    ordered = sorted(dict.fromkeys(args.addons), key=lambda a: ADDON_SPECS[a]["order"])
    if args.explicit_version and len(ordered) > 1:
        raise SystemExit("--version can only be used when releasing a single add-on.")

    bullets = [b.strip() for b in re.split(r"\\n|\n|;", args.message) if b.strip()]
    plan_items: list[dict] = []

    print("═══════════════════════════════════════════════════════════════════════")
    print(f" 🚀 Kanso-Project Multi-Addon Release Orchestrator ({', '.join(ordered)})")
    print("═══════════════════════════════════════════════════════════════════════")

    for aid in ordered:
        repo_dir = os.path.join(KANSO_ROOT, aid)
        xml_path = os.path.join(repo_dir, "addon.xml")
        cur_ver = ET.parse(xml_path).getroot().attrib["version"]
        existing_tags = set(run_cmd(["git", "tag", "-l", "v*"], cwd=repo_dir).stdout.split())
        if args.explicit_version:
            target_ver = calculate_next_version(cur_ver, args.bump, args.explicit_version)
        elif f"v{cur_ver}" not in existing_tags and not args.bump:
            target_ver = cur_ver
        else:
            target_ver = calculate_next_version(cur_ver, args.bump)
        plan_items.append({
            "addon_id": aid,
            "repo_dir": repo_dir,
            "spec": ADDON_SPECS[aid],
            "current_version": cur_ver,
            "version": target_ver,
            "channel_tags": {},
        })
        ch_list = ", ".join(ADDON_SPECS[aid]["channels"])
        print(f"  • {aid}: v{cur_ver} -> v{target_ver} (channels: {ch_list})")

    if not args.skip_tests:
        for item in plan_items:
            run_preflight(item["repo_dir"], item["addon_id"])

    run_doc_preflight(ordered, workspace_root=KANSO_ROOT, skip_doc_check=args.skip_doc_check)

    if args.dry_run:
        print("\n✅ [DRY RUN] All pre-flight gates passed; no commits, tags, or pushes made.")
        return 0

    extra_updates: list[dict] = []
    for raw_inc in args.include_published:
        parts = [p.strip() for p in raw_inc.split(":")]
        if len(parts) != 3 or not all(parts):
            raise SystemExit(f"Invalid --include-published value {raw_inc!r}; expected addon_id:channel:tag")
        extra_updates.append({"addon_id": parts[0], "channel": parts[1], "tag": parts[2]})

    total_channel_targets = sum(len(item["spec"]["channels"]) for item in plan_items) + len(extra_updates)
    use_batch_dispatch = total_channel_targets > 1

    released_main_versions: dict[str, str] = {}
    released_channel_versions: dict[str, dict[str, str]] = {}

    for item in plan_items:
        aid = item["addon_id"]
        repo_dir = item["repo_dir"]
        ver = item["version"]
        spec = item["spec"]
        run_cmd(["git", "checkout", "main"], cwd=repo_dir)
        update_addon_metadata_files(
            repo_dir, aid, ver, args.title, bullets, spec["news_style"], dep_versions=released_main_versions
        )
        run_cmd(["git", "add", "-A"], cwd=repo_dir)
        commit_title = args.title.strip() or f"release v{ver}"
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo_dir).returncode != 0:
            run_cmd(["git", "commit", "--no-gpg-sign", "-m", f"chore(release): {commit_title} (v{ver})"], cwd=repo_dir)
        tag_msg = f"Release v{ver}" + (f": {args.title.strip()}" if args.title.strip() else "")
        if use_batch_dispatch and not spec["branch_per_channel"]:
            tag_msg += "\n\n[skip-repo-dispatch]"
        run_cmd(["git", "tag", "-a", f"v{ver}", "-m", tag_msg, "--no-sign"], cwd=repo_dir)
        item["channel_tags"] = merge_and_tag_channels(
            repo_dir,
            aid,
            ver,
            spec,
            args.title,
            bullets,
            skip_repo_dispatch=use_batch_dispatch,
            channel_dep_versions=released_channel_versions,
        )
        released_main_versions[aid] = ver
        for ch, ch_tag in item["channel_tags"].items():
            released_channel_versions.setdefault(ch, {})[aid] = ch_tag.lstrip("v")
        print(f"  ✓ Committed & tagged {aid}: v{ver} + {list(item['channel_tags'].values())}")

    if args.no_push:
        print("\n✅ [--no-push] Local commits and tags created; push skipped.")
        return 0

    for item in plan_items:
        repo_dir = item["repo_dir"]
        spec = item["spec"]
        refs = ["main", f"v{item['version']}"]
        if spec["branch_per_channel"]:
            refs.extend(spec["channels"])
        refs.extend(t for t in item["channel_tags"].values() if t not in refs)
        run_cmd(["git", "push", "origin", *refs], cwd=repo_dir, capture=False)

    wait_for_addon_releases(plan_items)
    updates = extra_updates + build_batch_updates_payload(plan_items)
    if use_batch_dispatch and updates:
        trigger_batch_repository_publish(updates)
    if updates:
        verify_live_cdn_batch(updates)
        repo_kanso_dir = os.path.join(KANSO_ROOT, "repository.kanso")
        sync_local_repository_kanso(repo_kanso_dir)

    print("\n🎉 ALL RELEASES PUBLISHED AND VERIFIED LIVE ON CDN!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

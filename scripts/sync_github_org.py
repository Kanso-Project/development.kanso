#!/usr/bin/env python3
"""Synchronize GitHub repository metadata, labels, and secret scanning for Kanso-Project.

Usage:
  python3 development.kanso/scripts/sync_github_org.py [--dry-run] [--skip-labels]
  python3 development.kanso/scripts/sync_github_org.py --sync-security [--only-security] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _workspace import CDN_BASE, ECOSYSTEM_REPOS, GH_ORG  # noqa: E402

ORG = GH_ORG
PAGES_URL = f"{CDN_BASE}/"

REPO_METADATA: dict[str, tuple[str, str, list[str]]] = {
    ".github": (
        "Organization profile, reusable Kodi CI/CD workflows, and community health templates for Kanso-Project.",
        PAGES_URL,
        ["kanso", "kodi", "github-actions", "ci-cd"],
    ),
    "development.kanso": (
        "Public Kanso-Project workspace governance, cross-repo docs, automation scripts, source artwork, and shared agent skills.",
        PAGES_URL,
        ["kanso", "kodi", "development", "tooling", "governance"],
    ),
    "kanso-project.github.io": (
        "GitHub Pages CDN hosting the Kanso-Project multi-channel (repo/omega/piers) Kodi repository.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-repository", "github-pages"],
    ),
    "repository.kanso": (
        "Official Kanso-Project multi-channel Kodi repository aggregator (Kodi 21 Omega & Kodi 22 Piers, SHA-256).",
        PAGES_URL,
        ["kanso", "kodi", "kodi-repository", "kodi-omega", "kodi-piers"],
    ),
    "plugin.video.kanso": (
        "Hardened, high-performance Kodi anime streaming add-on with SmartPlay, multi-debrid failover, and watchlist sync.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "anime", "python", "kodi-omega", "kodi-piers"],
    ),
    "service.kanso": (
        "Kanso background sync/OAuth daemon and shared zero-plugin kanso_service Python runtime module for Kodi.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "python", "kodi-omega", "kodi-piers"],
    ),
    "context.kanso": (
        "Widget-aware global Kodi context menu add-on for Kanso anime actions across Home widgets and MyVideoNav.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "kodi-context-item", "kodi-omega", "kodi-piers"],
    ),
    "service.subtitles.kanso": (
        "Native Kodi VideoOSD subtitle service bridge for Kanso multi-provider anime subtitles.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "subtitles", "kodi-omega", "kodi-piers"],
    ),
    "metadata.anime.kanso": (
        "Kodi TV/Movie anime library metadata scraper backed by database.anime.kanso and multi-provider anime APIs.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "anime", "metadata-scraper", "kodi-omega", "kodi-piers"],
    ),
    "service.kanso.gatecrasher": (
        "100% pure-Python Gatecrasher HTTP/2 proxy, stdlib DoH resolver, WAL Session Vault & local QR Web UI for Kodi 21/22 (zero external software).",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "gatecrasher", "http2", "python", "kodi-omega", "kodi-piers"],
    ),
    "gatecrasher-webext": (
        "Manifest V3 Firefox (Desktop & Android) and Chrome companion extension for 1-click session sync to Kanso Gatecrasher.",
        PAGES_URL,
        ["kanso", "kodi", "gatecrasher", "webextension", "firefox-extension", "chrome-extension", "manifest-v3"],
    ),
    "service.kanso.megacloud": (
        "Dual-mode MegaCloud/Rabbitstream decryptor (kanso_megacloud Python module + optional :4000 HTTP solver).",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "python", "kodi-omega", "kodi-piers"],
    ),
    "service.scraper.kanso": (
        "Standalone Kanso anime Torrent & Embed scraper module (CocoScrapers/Umbrella-compatible, CLI & optional local HTTP API).",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "anime", "scrapers", "kodi-omega", "kodi-piers"],
    ),
    "plugin.autowidget.kanso": (
        "Kanso AutoWidget — Dynamic Kodi 21 (Omega) & Kodi 22 (Piers) widget rotator, merger, and shortcut manager (adopted from drinfernoo/plugin.program.autowidget).",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "kodi-omega", "kodi-piers", "widgets", "autowidget"],
    ),
    "resource.images.studios.kanso.coloured": (
        "Coloured anime production studio icon pack (kodi.resource.images) for Kodi skins and Kanso.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "kodi-resource", "anime"],
    ),
    "resource.images.studios.kanso.white": (
        "Monochrome white anime production studio icon pack (kodi.resource.images) for Kodi skins and Kanso.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "kodi-resource", "anime"],
    ),
    "database.anime.kanso": (
        "Automated multi-source anime ID mapping and correlated metadata SQLite database pipeline for Kanso-Project.",
        PAGES_URL,
        ["kanso", "anime", "sqlite", "metadata", "kodi"],
    ),
}

STANDARD_LABELS: list[tuple[str, str, str]] = [
    ("channel:repo", "0e8a16", "Universal (all Kodi versions) channel"),
    ("channel:omega", "1d76db", "Kodi 21 (Omega) channel"),
    ("channel:piers", "5319e7", "Kodi 22 (Piers) channel"),
    ("type:idea", "a2eeef", "Brainstorming idea or roadmap proposal"),
    ("type:scraper", "fbca04", "Provider scraper or embed extractor issue"),
    ("type:kodi22", "c5def5", "Kodi 22 (Piers) API or skin compatibility"),
    ("priority:high", "d93f0b", "High-priority defect or blocker"),
]

ORG_SECURITY_PAYLOAD = {
    "secret_scanning_enabled_for_new_repositories": True,
    "secret_scanning_push_protection_enabled_for_new_repositories": True,
}

REPO_SECURITY_PAYLOAD = {
    "security_and_analysis": {
        "secret_scanning": {"status": "enabled"},
        "secret_scanning_push_protection": {"status": "enabled"},
    }
}


def _run(
    cmd: list[str],
    *,
    input_data: str | None = None,
    dry_run: bool = False,
    runner=None,
) -> tuple[bool, str, str]:
    if dry_run:
        suffix = f" <<< {input_data}" if input_data else ""
        print(f"[DRY-RUN] {' '.join(cmd)}{suffix}")
        return True, "", ""
    exec_fn = runner or subprocess.run
    kwargs: dict = {"capture_output": True, "text": True, "check": False}
    if input_data is not None:
        kwargs["input"] = input_data
    res = exec_fn(cmd, **kwargs)
    if res.returncode != 0:
        return False, res.stdout or "", (res.stderr or "").strip()
    return True, res.stdout or "", (res.stderr or "").strip()


def sync_org_metadata(
    *,
    dry_run: bool = False,
    skip_labels: bool = False,
    runner=None,
) -> bool:
    """Sync descriptions, homepages, topics, and standardized labels across all ECOSYSTEM_REPOS."""
    all_ok = True
    for spec in ECOSYSTEM_REPOS:
        repo = spec.name
        desc, homepage, topics = REPO_METADATA[repo]
        full = f"{ORG}/{repo}"
        edit_cmd = ["gh", "repo", "edit", full, "--description", desc]
        if homepage:
            edit_cmd += ["--homepage", homepage]
        for topic in topics:
            edit_cmd += ["--add-topic", topic]
        ok, _, err = _run(edit_cmd, dry_run=dry_run, runner=runner)
        if ok:
            if not dry_run:
                print(f"[OK] metadata synced: {full}")
        else:
            sys.stderr.write(f"  [FAIL] metadata sync failed on {full}: {err}\n")
            all_ok = False

        if not skip_labels:
            for name, color, ldesc in STANDARD_LABELS:
                l_ok, _, l_err = _run(
                    [
                        "gh", "label", "create", name,
                        "--repo", full,
                        "--color", color,
                        "--description", ldesc,
                        "--force",
                    ],
                    dry_run=dry_run,
                    runner=runner,
                )
                if not l_ok:
                    sys.stderr.write(f"  [WARN] label {name!r} on {full}: {l_err}\n")
    return all_ok


def sync_secret_scanning(*, dry_run: bool = False, runner=None) -> bool:
    """Enable Secret Scanning + Push Protection org-wide and on all public ECOSYSTEM_REPOS."""
    # 1. Org-level new-repo defaults (gracefully tolerated if GitHub directs to Code Security Configurations)
    org_cmd = ["gh", "api", "-X", "PATCH", f"orgs/{ORG}", "--input", "-"]
    org_payload = json.dumps(ORG_SECURITY_PAYLOAD)
    org_ok, _, org_err = _run(org_cmd, input_data=org_payload, dry_run=dry_run, runner=runner)
    if org_ok:
        if not dry_run:
            print(f"[OK] org new-repo secret scanning & push protection defaults enabled: {ORG}")
    else:
        print(
            f"[INFO] org-level PATCH orgs/{ORG} did not update new-repo defaults "
            f"(may be governed by Code Security Configurations): {org_err}"
        )

    # 2. Per-repo enforcement across all registered public repositories
    all_ok = True
    repo_payload = json.dumps(REPO_SECURITY_PAYLOAD)
    for spec in ECOSYSTEM_REPOS:
        full = f"{ORG}/{spec.name}"
        repo_cmd = ["gh", "api", "-X", "PATCH", f"repos/{full}", "--input", "-"]
        ok, out, err = _run(repo_cmd, input_data=repo_payload, dry_run=dry_run, runner=runner)
        if not ok:
            sys.stderr.write(f"  [FAIL] secret scanning update failed on {full}: {err}\n")
            all_ok = False
            continue
        if dry_run:
            continue
        try:
            body = json.loads(out) if out.strip() else {}
        except json.JSONDecodeError:
            body = {}
        sec = body.get("security_and_analysis") or {}
        ss_status = (sec.get("secret_scanning") or {}).get("status")
        pp_status = (sec.get("secret_scanning_push_protection") or {}).get("status")
        if ss_status == "enabled" and pp_status == "enabled":
            print(f"[OK] secret scanning + push protection enabled: {full}")
        else:
            sys.stderr.write(
                f"  [FAIL] {full} unexpected security_and_analysis state: "
                f"secret_scanning={ss_status!r}, push_protection={pp_status!r}\n"
            )
            all_ok = False
    return all_ok


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Synchronize Kanso-Project GitHub repository metadata, labels, and secret scanning."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned gh CLI / REST API mutations without modifying remote GitHub state.",
    )
    parser.add_argument(
        "--sync-security",
        action="store_true",
        help="Enable GitHub Secret Scanning and Push Protection org-wide and on all registered public repositories.",
    )
    parser.add_argument(
        "--only-security",
        action="store_true",
        help="Run only --sync-security (skip repository descriptions, homepages, topics, and labels).",
    )
    parser.add_argument(
        "--skip-labels",
        action="store_true",
        help="Skip creating/updating the 7 standardized repository labels.",
    )
    return parser


def main(argv: list[str] | None = None, *, runner=None) -> int:
    args = build_parser().parse_args(argv)
    expected = {spec.name for spec in ECOSYSTEM_REPOS}
    missing = sorted(expected - set(REPO_METADATA))
    if missing:
        sys.stderr.write(f"[ERROR] REPO_METADATA missing registered repos: {', '.join(missing)}\n")
        return 1

    ok = True
    if not args.only_security:
        if not sync_org_metadata(dry_run=args.dry_run, skip_labels=args.skip_labels, runner=runner):
            ok = False

    if args.sync_security or args.only_security:
        if not sync_secret_scanning(dry_run=args.dry_run, runner=runner):
            ok = False

    if not ok:
        return 1
    print("[DONE] Kanso-Project GitHub synchronization complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

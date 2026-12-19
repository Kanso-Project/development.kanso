#!/usr/bin/env python3
"""Synchronize GitHub repository descriptions, homepages, topics, and labels for Kanso-Project."""

import os
import subprocess
import sys

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _workspace import CDN_BASE, ECOSYSTEM_REPOS, GH_ORG  # noqa: E402

ORG = GH_ORG
PAGES_URL = f"{CDN_BASE}/"

REPO_METADATA = {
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
    "service.kanso.flaresolverr": (
        "Local headless FlareSolverr Kodi service for resolving Cloudflare challenges on-device.",
        PAGES_URL,
        ["kanso", "kodi", "kodi-addon", "flaresolverr", "kodi-omega"],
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

STANDARD_LABELS = [
    ("channel:repo", "0e8a16", "Universal (all Kodi versions) channel"),
    ("channel:omega", "1d76db", "Kodi 21 (Omega) channel"),
    ("channel:piers", "5319e7", "Kodi 22 (Piers) channel"),
    ("type:idea", "a2eeef", "Brainstorming idea or roadmap proposal"),
    ("type:scraper", "fbca04", "Provider scraper or embed extractor issue"),
    ("type:kodi22", "c5def5", "Kodi 22 (Piers) API or skin compatibility"),
    ("priority:high", "d93f0b", "High-priority defect or blocker"),
]


def _run(cmd: list[str]) -> bool:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        sys.stderr.write(f"  [WARN] {' '.join(cmd)}: {res.stderr.strip()}\n")
        return False
    return True


def main() -> int:
    expected = {spec.name for spec in ECOSYSTEM_REPOS}
    missing = sorted(expected - set(REPO_METADATA))
    if missing:
        sys.stderr.write(f"[ERROR] REPO_METADATA missing registered repos: {', '.join(missing)}\n")
        return 1
    for spec in ECOSYSTEM_REPOS:
        repo = spec.name
        desc, homepage, topics = REPO_METADATA[repo]
        full = f"{ORG}/{repo}"
        edit_cmd = ["gh", "repo", "edit", full, "--description", desc]
        if homepage:
            edit_cmd += ["--homepage", homepage]
        for t in topics:
            edit_cmd += ["--add-topic", t]
        if _run(edit_cmd):
            print(f"[OK] metadata synced: {full}")

        for name, color, ldesc in STANDARD_LABELS:
            _run([
                "gh", "label", "create", name,
                "--repo", full,
                "--color", color,
                "--description", ldesc,
                "--force",
            ])
    print("[DONE] Kanso-Project GitHub metadata & labels synchronized.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

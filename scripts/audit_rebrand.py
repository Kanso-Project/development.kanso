#!/usr/bin/env python3
"""Audit Kanso-Project repositories for rebrand regressions, broken links, and manifest drift."""

import os
import re
import sys
import xml.etree.ElementTree as ET

DEV_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
KANSO_ROOT = os.path.abspath(os.path.join(DEV_ROOT, ".."))

ADDON_XML_PATHS = (
    "repository.kanso/repo/repository.kanso/addon.xml",
    "resource.images.studios.kanso.coloured/addon.xml",
    "resource.images.studios.kanso.white/addon.xml",
    "service.kanso.flaresolverr/addon.xml",
    "service.kanso.megacloud/addon.xml",
    "metadata.anime.kanso/addon.xml",
    "service.kanso/addon.xml",
    "context.kanso/addon.xml",
    "service.subtitles.kanso/addon.xml",
    "service.scraper.kanso/addon.xml",
    "plugin.video.kanso/addon.xml",
)

SCAN_REPOS = (
    "database.anime.kanso",
    "resource.images.studios.kanso.coloured",
    "resource.images.studios.kanso.white",
    "service.kanso.flaresolverr",
    "service.kanso.megacloud",
    "metadata.anime.kanso",
    "service.kanso",
    "context.kanso",
    "service.subtitles.kanso",
    "service.scraper.kanso",
    "plugin.video.kanso",
    "repository.kanso",
)

SKIP_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".ruff_cache", "dist_pages", "omega", "piers", "repo"})
FORBIDDEN_PATTERNS = (
    (re.compile(r"trans-goku", re.I), "Legacy trans-goku reference"),
    (re.compile(r"RPDevs-Builds/(?:plugin\.video\.kanso|script\.service\.megacloud)", re.I), "Broken legacy RPDevs-Builds link"),
    (re.compile(r"iamrp\.dev", re.I), "Legacy iamrp.dev reference"),
)


def main() -> int:
    issues: list[str] = []

    for rel_xml in ADDON_XML_PATHS:
        full_xml = os.path.join(KANSO_ROOT, rel_xml)
        root = ET.parse(full_xml).getroot()
        prov = root.get("provider-name", "")
        if prov != "Kanso Project":
            issues.append(f"{rel_xml}: provider-name={prov!r} (expected 'Kanso Project')")
        meta = root.find("./extension[@point='xbmc.addon.metadata']")
        ws = meta.find("website") if meta is not None else None
        if ws is None or (ws.text or "").strip() != "https://kanso-project.github.io/":
            issues.append(f"{rel_xml}: missing or mismatched <website>https://kanso-project.github.io/</website>")

    for repo in SCAN_REPOS:
        rdir = os.path.join(KANSO_ROOT, repo)
        for dp, dn, fns in os.walk(rdir):
            dn[:] = [d for d in dn if d not in SKIP_DIRS]
            for fn in fns:
                if "trans-goku" in fn.lower():
                    issues.append(f"Legacy filename: {os.path.relpath(os.path.join(dp, fn), KANSO_ROOT)}")
                if fn.endswith((".png", ".jpg", ".jpeg", ".gif", ".pyc", ".db", ".zip", ".svg", ".ico")):
                    continue
                fp = os.path.join(dp, fn)
                rel = os.path.relpath(fp, KANSO_ROOT)
                if rel.endswith(("changelog.txt", "CHANGEREPORT.md", "news.txt")):
                    continue
                try:
                    txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
                except OSError:
                    continue
                for rx, label in FORBIDDEN_PATTERNS:
                    if rx.search(txt):
                        issues.append(f"{rel}: {label}")

    if issues:
        for item in issues:
            print(f"[FAIL] {item}")
        return 1
    print("[OK] Rebrand, asset filename, and addon.xml manifest audit passed with 0 issues.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

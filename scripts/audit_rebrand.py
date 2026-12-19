#!/usr/bin/env python3
"""Audit Kanso-Project repositories for rebrand regressions, broken links, and manifest drift."""

import os
import re
import sys
import xml.etree.ElementTree as ET

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _workspace import ECOSYSTEM_REPOS, resolve_workspace_root  # noqa: E402

KANSO_ROOT = str(resolve_workspace_root())
DEV_ROOT = os.path.join(KANSO_ROOT, "development.kanso")

ADDON_XML_PATHS = tuple(
    f"{spec.name}/{spec.addon_xml_rel}"
    for spec in ECOSYSTEM_REPOS
    if spec.has_addon_xml and spec.name != "plugin.autowidget.kanso"
)

SCAN_REPOS = tuple(
    spec.name
    for spec in ECOSYSTEM_REPOS
    if spec.kind in ("data", "resource", "addon", "repository") and spec.name != "plugin.autowidget.kanso"
)

SKIP_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".ruff_cache", "dist_pages", "omega", "piers", "repo"})
_LEGACY_ORG_PREFIX = "RPDevs-" + "Builds/"
FORBIDDEN_PATTERNS = (
    (re.compile(r"trans-goku", re.I), "Legacy trans-goku reference"),
    (re.compile(_LEGACY_ORG_PREFIX + r"(?:plugin\.video\.kanso|script\.service\.megacloud)", re.I), "Broken legacy upstream path link"),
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

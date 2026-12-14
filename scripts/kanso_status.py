#!/usr/bin/env python3
"""Fast workspace health, branch parity, submodule pin, and live CDN status dashboard.

Usage:
  python3 development.kanso/scripts/kanso_status.py
  python3 development.kanso/scripts/kanso_status.py --cdn
  python3 development.kanso/scripts/kanso_status.py --json
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET

KANSO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CDN_BASE = "https://kanso-project.github.io"

REPOS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("plugin.video.kanso", ("omega", "piers")),
    ("plugin.autowidget.kanso", ("omega", "piers")),
    ("service.kanso", ("omega", "piers")),
    ("service.scraper.kanso", ("omega", "piers")),
    ("service.kanso.megacloud", ("omega", "piers")),
    ("context.kanso", ("omega", "piers")),
    ("service.subtitles.kanso", ("omega", "piers")),
    ("metadata.anime.kanso", ("omega", "piers")),
    ("service.kanso.flaresolverr", ("omega",)),
    ("resource.images.studios.kanso.coloured", ("repo",)),
    ("resource.images.studios.kanso.white", ("repo",)),
    ("repository.kanso", ("repo",)),
    ("database.anime.kanso", ()),
    ("development.kanso", ()),
    (".github", ()),
    ("kanso-project.github.io", ()),
)


def _git(repo_dir: str, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", repo_dir, *args],
        text=True,
        capture_output=True,
        check=False,
    )
    return proc.returncode, (proc.stdout or "").strip()


def _xml_version_from_ref(repo_dir: str, ref: str, xml_rel: str = "addon.xml") -> str:
    rc, raw = _git(repo_dir, "show", f"{ref}:{xml_rel}")
    if rc != 0 or not raw:
        return "-"
    try:
        return ET.fromstring(raw).attrib.get("version", "-")
    except ET.ParseError:
        return "ERR"


def _xml_version_from_file(path: str) -> str:
    if not os.path.isfile(path):
        return "-"
    try:
        return ET.parse(path).getroot().attrib.get("version", "-")
    except ET.ParseError:
        return "ERR"


def fetch_cdn_versions(channels: tuple[str, ...] = ("repo", "omega", "piers")) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for ch in channels:
        url = f"{CDN_BASE}/{ch}/zips/addons.xml.gz"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Kanso-Status/1.0", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw_xml = gzip.decompress(resp.read())
            root = ET.fromstring(raw_xml)
            out[ch] = {
                el.attrib.get("id", ""): el.attrib.get("version", "")
                for el in root.findall("addon")
                if el.attrib.get("id")
            }
        except Exception:
            out[ch] = {}
    return out


def collect_status(kanso_root: str = KANSO_ROOT, include_cdn: bool = False) -> list[dict]:
    repo_kanso_dir = os.path.join(kanso_root, "repository.kanso")
    cdn = fetch_cdn_versions() if include_cdn else {}
    rows: list[dict] = []

    for name, channels in REPOS:
        repo_dir = os.path.join(kanso_root, name)
        if not os.path.isdir(repo_dir):
            rows.append({"repo": name, "present": False})
            continue

        _, branch = _git(repo_dir, "branch", "--show-current")
        _, status_porcelain = _git(repo_dir, "status", "--porcelain")
        dirty_count = len([ln for ln in status_porcelain.splitlines() if ln.strip()])

        ahead, behind = 0, 0
        rc_ab, ab_out = _git(repo_dir, "rev-list", "--left-right", "--count", f"HEAD...origin/{branch or 'main'}")
        if rc_ab == 0 and ab_out:
            parts = ab_out.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                ahead, behind = int(parts[0]), int(parts[1])

        xml_rel = "repo/repository.kanso/addon.xml" if name == "repository.kanso" else "addon.xml"
        main_ver = _xml_version_from_file(os.path.join(repo_dir, xml_rel))

        ch_info: dict[str, dict[str, str]] = {}
        drift_flags: list[str] = []
        for ch in channels:
            branch_ver = (
                _xml_version_from_ref(repo_dir, ch, xml_rel)
                if ch in ("omega", "piers") and name not in ("metadata.anime.kanso", "service.kanso.flaresolverr")
                else main_ver
            )
            pin_path = os.path.join(repo_kanso_dir, ch, name, "addon.xml")
            pin_ver = _xml_version_from_file(pin_path)
            entry = {"branch": branch_ver, "repo_pin": pin_ver}
            if include_cdn:
                cdn_ver = cdn.get(ch, {}).get(name, "-")
                entry["cdn"] = cdn_ver
                if branch_ver != "-" and cdn_ver != "-" and branch_ver != cdn_ver:
                    drift_flags.append(f"{ch}:cdn({cdn_ver}!={branch_ver})")
            if branch_ver != "-" and pin_ver != "-" and branch_ver != pin_ver:
                drift_flags.append(f"{ch}:pin({pin_ver}!={branch_ver})")
            ch_info[ch] = entry

        rows.append({
            "repo": name,
            "present": True,
            "branch": branch or "DETACHED",
            "dirty": dirty_count,
            "ahead": ahead,
            "behind": behind,
            "main_ver": main_ver,
            "channels": ch_info,
            "drift": drift_flags,
        })
    return rows


def render_table(rows: list[dict], include_cdn: bool = False) -> str:
    header = f"{'Repository':<38} {'Branch':<8} {'Dirty':>5} {'A/B':>5} {'Main':<10} {'Omega/Piers/Repo Pins':<32} {'Flags'}"
    sep = "-" * len(header)
    lines = [header, sep]
    for r in rows:
        if not r.get("present"):
            lines.append(f"{r['repo']:<38} MISSING")
            continue
        ab = f"+{r['ahead']}/-{r['behind']}"
        pins = []
        for ch, info in r["channels"].items():
            ver = info["repo_pin"] if info["repo_pin"] != "-" else info["branch"]
            if include_cdn and info.get("cdn") and info["cdn"] != ver:
                pins.append(f"{ch}:{ver}(cdn:{info['cdn']})")
            else:
                pins.append(f"{ch}:{ver}")
        pin_str = " ".join(pins) or "-"
        flags = ", ".join(r["drift"]) if r["drift"] else ("dirty" if r["dirty"] else "ok")
        lines.append(
            f"{r['repo']:<38} {r['branch']:<8} {r['dirty']:>5} {ab:>5} {r['main_ver']:<10} {pin_str:<32} {flags}"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Kanso-Project workspace status & channel parity dashboard.")
    parser.add_argument("--cdn", action="store_true", help="Also query live https://kanso-project.github.io/ channel versions.")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    rows = collect_status(KANSO_ROOT, include_cdn=args.cdn)
    if args.as_json:
        print(json.dumps(rows, indent=2))
    else:
        print(render_table(rows, include_cdn=args.cdn))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Shared workspace root, canonical repo registry, XML metadata, and telemetry host helpers.

Pure Python standard library with zero subprocess/network imports so strictly
read-only scripts (such as audit_onn_logs.py) can import this module safely.
"""

from __future__ import annotations

import os
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

GH_ORG = "Kanso-Project"
CDN_BASE = "https://kanso-project.github.io"
ROUTER_REL_PATH = "development.kanso/WORKSPACE_AGENTS.md"
AGENTS_DIR_REL_PATH = "development.kanso/.agents"


@dataclass(frozen=True)
class RepoSpec:
    """Canonical structural metadata for a single Kanso-Project repository."""

    name: str
    channels: tuple[str, ...] = ()
    kind: str = "addon"
    is_pages_cdn: bool = False
    has_addon_xml: bool = False
    addon_xml_rel: str = "addon.xml"
    verify_order: int = 100
    branch_per_channel: bool = False
    tier: str = "Tier 1"
    profile_type: str = "Add-on"
    summary: str = ""
    profile_summary: str = ""
    doc_rel: str = "docs/README.md"
    channel_label: str = ""


ECOSYSTEM_REPOS: tuple[RepoSpec, ...] = (
    RepoSpec(
        name="development.kanso",
        channels=(),
        kind="governance",
        verify_order=5,
        tier="Governance",
        profile_type="Dev &amp; Tooling",
        summary="Public workspace governance, cross-repo docs, scripts, source artwork, plans, shared skills",
        profile_summary="Public workspace standards, cross-repo docs, bootstrap/verification scripts, plans &amp; shared skills",
        doc_rel="docs/README.md",
        channel_label="Governance & Tooling",
    ),
    RepoSpec(
        name=".github",
        channels=(),
        kind="org",
        verify_order=6,
        tier="Org CI",
        profile_type="Org CI",
        summary="Organization profile, reusable Kodi CI/release workflows, community health templates",
        profile_summary="Organization profile, reusable Kodi CI/release workflows &amp; community health templates",
        doc_rel="profile/README.md",
        channel_label="Org Profile & Reusable CI",
    ),
    RepoSpec(
        name="database.anime.kanso",
        channels=(),
        kind="data",
        verify_order=10,
        tier="Data",
        profile_type="Data Pipeline",
        summary="Automated 15-source SQLite anime ID mapping & slim `v2.9` metadata DB pipeline",
        profile_summary="Automated 15-source anime ID mapping &amp; slim `v2.9` metadata SQLite DB releases",
        doc_rel="docs/README.md",
        channel_label="Data Releases",
    ),
    RepoSpec(
        name="resource.images.studios.kanso.coloured",
        channels=("repo",),
        kind="resource",
        has_addon_xml=True,
        verify_order=15,
        tier="Resource",
        profile_type="Resource Pack",
        summary="Coloured anime production studio logo pack",
        profile_summary="Coloured anime production studio logos",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="resource.images.studios.kanso.white",
        channels=("repo",),
        kind="resource",
        has_addon_xml=True,
        verify_order=16,
        tier="Resource",
        profile_type="Resource Pack",
        summary="Monochrome white anime production studio logo pack",
        profile_summary="Monochrome white anime production studio logos",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="plugin.autowidget.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=20,
        branch_per_channel=True,
        tier="Tier 1",
        profile_type="Widget Engine",
        summary="Dynamic Kodi 21/22 widget rotator, merger & shortcut manager (LGPL-3.0-or-later)",
        profile_summary="Auto-refreshing dynamic widget helper for Kodi skins and Kanso hubs",
        doc_rel="README.md",
    ),
    RepoSpec(
        name="service.kanso.gatecrasher",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=25,
        tier="Tier 1",
        profile_type="Service + Module",
        summary="Self-contained pure-Python HTTP/2 proxy, DoH resolver, WAL Session Vault & local QR Web UI (zero external software)",
        profile_summary="100% pure-Python HTTP/2 /v1 proxy, stdlib DoH, WAL Session Vault & local QR Web UI",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="gatecrasher-webext",
        channels=(),
        kind="webext",
        verify_order=26,
        tier="Companion",
        profile_type="Browser Extension",
        summary="Manifest V3 Firefox & Chrome companion extension for 1-click session sync to `service.kanso.gatecrasher` (AMO-signed XPI & CRX3)",
        profile_summary="Manifest V3 Firefox &amp; Chrome companion extension for 1-click session sync to `service.kanso.gatecrasher`",
        doc_rel="README.md",
        channel_label="WebExt Releases",
    ),
    RepoSpec(
        name="service.kanso.megacloud",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=30,
        branch_per_channel=True,
        tier="Tier 1",
        profile_type="Service + Module",
        summary="Dual-mode MegaCloud/Rabbitstream decryptor (`kanso_megacloud` + optional `:4000` daemon)",
        profile_summary="Dual-mode MegaCloud/Rabbitstream decryptor (`kanso_megacloud` module + optional `:4000` HTTP solver)",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="metadata.anime.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=35,
        tier="Tier 1",
        profile_type="Metadata Scraper",
        summary="Kodi TV/Movie anime library metadata scraper backed by `database.anime.kanso` — Alpha Phase",
        profile_summary="Kodi library TV show, episode &amp; movie anime scraper — Alpha Phase",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="service.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=40,
        branch_per_channel=True,
        tier="Tier 1",
        profile_type="Service + Module",
        summary="Background sync/OAuth daemon + shared `kanso_service` zero-plugin runtime leaves",
        profile_summary="Background sync/OAuth daemon and shared `kanso_service` runtime primitives",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="context.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=45,
        branch_per_channel=True,
        tier="Tier 1",
        profile_type="Context Menu",
        summary="Widget-aware global Kodi context menu with RO SQLite URI lookups",
        profile_summary="Widget-aware context menu actions for skins and `MyVideoNav`",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="service.subtitles.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=46,
        branch_per_channel=True,
        tier="Tier 1",
        profile_type="Subtitle Service",
        summary="Native Kodi VideoOSD subtitle bridge across 8 anime subtitle providers",
        profile_summary="Native VideoOSD subtitle provider bridge (8 providers)",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="service.scraper.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=50,
        branch_per_channel=True,
        tier="Tier 1",
        profile_type="Scraper Service",
        summary="Standalone Torrent & Embed anime scraper module, CLI & optional `:5124` HTTP API",
        profile_summary="Standalone Torrent &amp; Embed anime scraper module &amp; optional `:5124` HTTP API",
        doc_rel="README.md",
    ),
    RepoSpec(
        name="plugin.video.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=60,
        branch_per_channel=True,
        tier="Tier 2",
        profile_type="Video Add-on",
        summary="Flagship anime streaming, Discover Hub, Zero-Wait SmartPlay & multi-tracker watchlist add-on",
        profile_summary="Flagship anime streaming, Discover Hub, SmartPlay &amp; multi-tracker watchlist add-on",
        doc_rel="docs/README.md",
    ),
    RepoSpec(
        name="repository.kanso",
        channels=("repo",),
        kind="repository",
        has_addon_xml=True,
        addon_xml_rel="repo/repository.kanso/addon.xml",
        verify_order=70,
        tier="Infra",
        profile_type="Kodi Repository",
        summary="Multi-channel Kodi repository aggregator (SHA-256 verified)",
        profile_summary="Multi-channel repository installer (`repo/`, `omega/`, `piers/`) with SHA-256 verification",
        doc_rel="docs/README.md",
        channel_label="`repo` (aggregator)",
    ),
    RepoSpec(
        name="kanso-project.github.io",
        channels=(),
        kind="pages_cdn",
        is_pages_cdn=True,
        verify_order=90,
        tier="CDN",
        profile_type="Pages CDN",
        summary="Auto-deployed GitHub Pages CDN (`repo/`, `omega/`, `piers/`) — read-only locally",
        profile_summary="Auto-deployed GitHub Pages CDN (`repo/`, `omega/`, `piers/`)",
        doc_rel="",
        channel_label="GitHub Pages CDN",
    ),
)

ECOSYSTEM_REPO_MAP: dict[str, RepoSpec] = {spec.name: spec for spec in ECOSYSTEM_REPOS}


@dataclass(frozen=True)
class AddonXmlMeta:
    """Validated metadata extracted from an add-on's addon.xml."""

    addon_id: str
    version: str
    extension_points: tuple[str, ...]


def read_addon_xml_meta(repo_dir: Path, xml_rel: str = "addon.xml") -> AddonXmlMeta:
    """Parse addon.xml via ElementTree, preserving exact <extension point='...'> declaration order.

    Excludes the trailing ``xbmc.addon.metadata`` metadata block from ``extension_points``
    while keeping every runtime extension point in exact XML declaration order (critical for
    Kodi ``CAddonInfo::MainType()``). Raises FileNotFoundError or ET.ParseError on errors.
    """
    xml_path = repo_dir / xml_rel
    root = ET.parse(xml_path).getroot()
    addon_id = root.attrib.get("id", "").strip()
    version = root.attrib.get("version", "").strip()
    ext_points: list[str] = []
    for ext in root.findall("extension"):
        point = (ext.attrib.get("point") or "").strip()
        if point and point != "xbmc.addon.metadata" and point not in ext_points:
            ext_points.append(point)
    return AddonXmlMeta(addon_id=addon_id, version=version, extension_points=tuple(ext_points))


def resolve_workspace_root(override: str | os.PathLike[str] | None = None) -> Path:
    """Resolve and validate the Kanso-Project multi-repo workspace root.

    Resolution order:
      1. Explicit *override* path argument
      2. ``KANSO_WORKSPACE_DIR`` environment variable
      3. ``Path(__file__).resolve().parents[2]`` (sibling root containing ``development.kanso``)

    Raises RuntimeError if the resolved directory does not contain ``development.kanso/``.
    """
    raw = override or os.environ.get("KANSO_WORKSPACE_DIR")
    root = Path(raw).expanduser().resolve() if raw else Path(__file__).resolve().parents[2]
    dev_dir = root / "development.kanso"
    if not dev_dir.is_dir():
        raise RuntimeError(
            f"Resolved workspace root {root} does not contain a 'development.kanso/' directory. "
            "Set KANSO_WORKSPACE_DIR=<path-to-Kanso-Project-workspace> or run from inside a workspace "
            "containing development.kanso/."
        )
    return root


def clone_url(repo_name: str, protocol: str = "https", org: str = GH_ORG) -> str:
    """Return the canonical GitHub clone URL for *repo_name*."""
    proto = (protocol or "https").strip().lower()
    if proto == "https":
        return f"https://github.com/{org}/{repo_name}.git"
    if proto == "ssh":
        return f"git@github.com:{org}/{repo_name}.git"
    raise ValueError(f"Unsupported clone protocol {protocol!r}; expected 'https' or 'ssh'.")


def resolve_log_url(
    host_arg: str | None = None,
    url_arg: str | None = None,
    default_port: int = 8081,
) -> str:
    """Build a strictly read-only HTTP tail URL from CLI flags or ``KANSO_LOG_HOST``.

    Raises ValueError with actionable usage guidance when neither --url, --host,
    nor KANSO_LOG_HOST is configured.
    """
    if url_arg:
        raw_url = url_arg.strip()
        parsed = urllib.parse.urlparse(raw_url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"Invalid --url value: {url_arg!r} (expected http:// or https:// URL)")
        if parsed.path in ("", "/"):
            parsed = parsed._replace(path="/tail")
        return urllib.parse.urlunparse(parsed)

    host = (host_arg or os.environ.get("KANSO_LOG_HOST") or "").strip()
    if not host:
        raise ValueError(
            "No live log host configured. Pass --host <device-ip>, --url http://<device-ip>:8081/tail, "
            "set KANSO_LOG_HOST=<device-ip>, or audit a local capture offline via --input <kodi.log>."
        )

    if "://" in host:
        return resolve_log_url(url_arg=host, default_port=default_port)

    if "/" in host:
        return resolve_log_url(url_arg=f"http://{host}", default_port=default_port)

    netloc = host if ":" in host else f"{host}:{int(default_port)}"
    return f"http://{netloc}/tail"

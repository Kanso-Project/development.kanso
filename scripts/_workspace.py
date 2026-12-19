#!/usr/bin/env python3
"""Shared workspace root, canonical repo registry, and telemetry host helpers.

Pure Python standard library with zero subprocess/network imports so strictly
read-only scripts (such as audit_onn_logs.py) can import this module safely.
"""

from __future__ import annotations

import os
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

GH_ORG = "Kanso-Project"
CDN_BASE = "https://kanso-project.github.io"
ROUTER_REL_PATH = "development.kanso/WORKSPACE_AGENTS.md"


@dataclass(frozen=True)
class RepoSpec:
    """Canonical metadata for a single Kanso-Project repository."""

    name: str
    channels: tuple[str, ...] = ()
    kind: str = "addon"
    is_pages_cdn: bool = False
    has_addon_xml: bool = False
    addon_xml_rel: str = "addon.xml"
    verify_order: int = 100
    branch_per_channel: bool = False


ECOSYSTEM_REPOS: tuple[RepoSpec, ...] = (
    RepoSpec(
        name="development.kanso",
        channels=(),
        kind="governance",
        verify_order=5,
    ),
    RepoSpec(
        name=".github",
        channels=(),
        kind="org",
        verify_order=6,
    ),
    RepoSpec(
        name="database.anime.kanso",
        channels=(),
        kind="data",
        verify_order=10,
    ),
    RepoSpec(
        name="resource.images.studios.kanso.coloured",
        channels=("repo",),
        kind="resource",
        has_addon_xml=True,
        verify_order=15,
    ),
    RepoSpec(
        name="resource.images.studios.kanso.white",
        channels=("repo",),
        kind="resource",
        has_addon_xml=True,
        verify_order=16,
    ),
    RepoSpec(
        name="plugin.autowidget.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=20,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="service.kanso.flaresolverr",
        channels=("omega",),
        kind="addon",
        has_addon_xml=True,
        verify_order=25,
    ),
    RepoSpec(
        name="service.kanso.megacloud",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=30,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="metadata.anime.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=35,
    ),
    RepoSpec(
        name="service.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=40,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="context.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=45,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="service.subtitles.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=46,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="service.scraper.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=50,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="plugin.video.kanso",
        channels=("omega", "piers"),
        kind="addon",
        has_addon_xml=True,
        verify_order=60,
        branch_per_channel=True,
    ),
    RepoSpec(
        name="repository.kanso",
        channels=("repo",),
        kind="repository",
        has_addon_xml=True,
        addon_xml_rel="repo/repository.kanso/addon.xml",
        verify_order=70,
    ),
    RepoSpec(
        name="kanso-project.github.io",
        channels=(),
        kind="pages_cdn",
        is_pages_cdn=True,
        verify_order=90,
    ),
)

ECOSYSTEM_REPO_MAP: dict[str, RepoSpec] = {spec.name: spec for spec in ECOSYSTEM_REPOS}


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

#!/usr/bin/env python3
"""Synchronize GitHub repository metadata, labels, security, and org planning for Kanso-Project.

Usage:
  python3 development.kanso/scripts/sync_github_org.py [--dry-run] [--skip-labels]
  python3 development.kanso/scripts/sync_github_org.py --sync-security [--only-security] [--dry-run]
  python3 development.kanso/scripts/sync_github_org.py --sync-org-planning [--only-org-planning] [--dry-run]
  python3 development.kanso/scripts/sync_github_org.py --sync-issue-types [--only-issue-types] [--dry-run]
  python3 development.kanso/scripts/sync_github_org.py --sync-issue-fields [--only-issue-fields] [--allow-option-delete] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _workspace import CDN_BASE, ECOSYSTEM_REPOS, GH_ORG  # noqa: E402

ORG = GH_ORG
PAGES_URL = f"{CDN_BASE}/"
DEFAULT_SCHEMA_PATH = Path(_SCRIPTS_DIR) / "project_cms_schema.json"
REST_API_VERSION = "2026-03-10"
GRAPHQL_FEATURES_HEADER = "GraphQL-Features: issue_types,issue_fields"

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
    ("priority:critical", "b60205", "Critical defect, crash, or release blocker"),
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

_GQL_VIS_MAP = {
    "all": "ALL",
    "organization_members_only": "RESTRICTED",
    "org_only": "RESTRICTED",
    "restricted": "RESTRICTED",
}

_REST_VIS_NORMALIZE = {
    "all": "all",
    "ALL": "all",
    "organization_members_only": "organization_members_only",
    "ORG_ONLY": "organization_members_only",
    "RESTRICTED": "organization_members_only",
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


def _run_read(
    cmd: list[str],
    *,
    input_data: str | None = None,
    runner=None,
) -> tuple[bool, str, str]:
    """Execute a strictly read-only gh CLI query even during --dry-run."""
    exec_fn = runner or subprocess.run
    kwargs: dict = {"capture_output": True, "text": True, "check": False}
    if input_data is not None:
        kwargs["input"] = input_data
    res = exec_fn(cmd, **kwargs)
    if res.returncode != 0:
        return False, res.stdout or "", (res.stderr or "").strip()
    return True, res.stdout or "", (res.stderr or "").strip()


def _gql_query(query: str, variables: dict | None = None, *, runner=None) -> tuple[bool, dict, str]:
    payload: dict = {"query": query}
    if variables:
        payload["variables"] = variables
    cmd = ["gh", "api", "graphql", "-H", GRAPHQL_FEATURES_HEADER, "--input", "-"]
    ok, out, err = _run_read(cmd, input_data=json.dumps(payload), runner=runner)
    if not ok:
        return False, {}, err
    try:
        parsed = json.loads(out) if out.strip() else {}
    except json.JSONDecodeError as exc:
        return False, {}, f"invalid JSON from GraphQL: {exc}"
    if parsed.get("errors"):
        return False, parsed, json.dumps(parsed["errors"])
    return True, parsed.get("data") or {}, ""


def _gql_mutate(
    query: str,
    variables: dict,
    *,
    dry_run: bool = False,
    runner=None,
) -> tuple[bool, dict, str]:
    payload = {"query": query, "variables": variables}
    cmd = ["gh", "api", "graphql", "-H", GRAPHQL_FEATURES_HEADER, "--input", "-"]
    ok, out, err = _run(cmd, input_data=json.dumps(payload), dry_run=dry_run, runner=runner)
    if not ok:
        return False, {}, err
    if dry_run:
        return True, {}, ""
    try:
        parsed = json.loads(out) if out.strip() else {}
    except json.JSONDecodeError as exc:
        return False, {}, f"invalid JSON from GraphQL: {exc}"
    if parsed.get("errors"):
        return False, parsed, json.dumps(parsed["errors"])
    return True, parsed.get("data") or {}, ""


def load_cms_schema(schema_path: Path | str | None = None) -> dict:
    path = Path(schema_path) if schema_path else DEFAULT_SCHEMA_PATH
    return json.loads(path.read_text(encoding="utf-8"))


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


def sync_issue_types(
    *,
    schema_path: Path | str | None = None,
    dry_run: bool = False,
    runner=None,
) -> bool:
    """Reconcile native Org Issue Types from project_cms_schema.json (local-only, requires admin:org)."""
    schema = load_cms_schema(schema_path)
    desired = schema.get("issue_types") or []
    ok, out, err = _run_read(
        ["gh", "api", f"orgs/{ORG}/issue-types", "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}"],
        runner=runner,
    )
    if not ok:
        sys.stderr.write(f"[FAIL] could not list org issue types for {ORG}: {err}\n")
        return False
    try:
        live_list = json.loads(out) if out.strip() else []
    except json.JSONDecodeError as exc:
        sys.stderr.write(f"[FAIL] malformed JSON from org issue-types: {exc}\n")
        return False

    live_by_name = {
        str(item.get("name", "")): item
        for item in live_list
        if isinstance(item, dict) and item.get("name")
    }

    all_ok = True
    for spec in desired:
        name = str(spec["name"])
        color = str(spec["color"]).lower()
        description = str(spec.get("description") or "")
        is_enabled = bool(spec.get("is_enabled", True))
        payload = {
            "name": name,
            "color": color,
            "description": description,
            "is_enabled": is_enabled,
        }
        existing = live_by_name.get(name)
        if existing:
            cur_color = str(existing.get("color") or "").lower()
            cur_desc = str(existing.get("description") or "")
            cur_enabled = bool(existing.get("is_enabled", True))
            if cur_color == color and cur_desc == description and cur_enabled == is_enabled:
                print(f"[OK] issue type unchanged: {name} (id={existing.get('id')})")
                continue
            type_id = existing["id"]
            mut_ok, _, mut_err = _run(
                [
                    "gh", "api", "-X", "PUT",
                    f"orgs/{ORG}/issue-types/{type_id}",
                    "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}",
                    "--input", "-",
                ],
                input_data=json.dumps(payload),
                dry_run=dry_run,
                runner=runner,
            )
            if mut_ok:
                if not dry_run:
                    print(f"[OK] issue type updated: {name} (id={type_id})")
            else:
                sys.stderr.write(f"  [FAIL] issue type update failed for {name}: {mut_err}\n")
                all_ok = False
        else:
            mut_ok, _, mut_err = _run(
                [
                    "gh", "api", "-X", "POST",
                    f"orgs/{ORG}/issue-types",
                    "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}",
                    "--input", "-",
                ],
                input_data=json.dumps(payload),
                dry_run=dry_run,
                runner=runner,
            )
            if mut_ok:
                if not dry_run:
                    print(f"[OK] issue type created: {name}")
            else:
                sys.stderr.write(f"  [FAIL] issue type create failed for {name}: {mut_err}\n")
                all_ok = False
    return all_ok


def _query_org_planning_state(*, runner=None) -> tuple[bool, dict, str]:
    """Fetch org node ID, live Org Issue Fields, pinnedFields per Issue Type, and live option usage counts."""
    query = """
    query($org: String!) {
      organization(login: $org) {
        id
        issueFields(first: 50) {
          nodes {
            __typename
            ... on IssueFieldSingleSelect {
              id
              fullDatabaseId
              name
              description
              dataType
              visibility
              options { id name description color priority }
            }
            ... on IssueFieldDate {
              id
              fullDatabaseId
              name
              description
              dataType
              visibility
            }
            ... on IssueFieldText {
              id
              fullDatabaseId
              name
              description
              dataType
              visibility
            }
            ... on IssueFieldNumber {
              id
              fullDatabaseId
              name
              description
              dataType
              visibility
            }
            ... on IssueFieldMultiSelect {
              id
              fullDatabaseId
              name
              description
              dataType
              visibility
              options { id name description color priority }
            }
          }
        }
        issueTypes(first: 50) {
          nodes {
            id
            name
            pinnedFields {
              ... on IssueFieldSingleSelect { id name }
              ... on IssueFieldDate { id name }
              ... on IssueFieldText { id name }
              ... on IssueFieldNumber { id name }
              ... on IssueFieldMultiSelect { id name }
            }
          }
        }
        repositories(first: 50) {
          nodes {
            name
            issues(first: 100) {
              nodes {
                number
                issueFieldValues(first: 25) {
                  nodes {
                    __typename
                    ... on IssueFieldSingleSelectValue {
                      name
                      optionId
                      field { ... on IssueFieldSingleSelect { id name } }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    return _gql_query(query, {"org": ORG}, runner=runner)


def compute_option_usage(org_data: dict) -> dict[tuple[str, str], int]:
    """Return {(field_name, option_name): in_use_count} across all fetched organization issues."""
    counts: dict[tuple[str, str], int] = {}
    repos = ((org_data.get("organization") or {}).get("repositories") or {}).get("nodes") or []
    for repo in repos:
        issues = ((repo or {}).get("issues") or {}).get("nodes") or []
        for issue in issues:
            fvals = ((issue or {}).get("issueFieldValues") or {}).get("nodes") or []
            for fv in fvals:
                if not isinstance(fv, dict):
                    continue
                if fv.get("__typename") != "IssueFieldSingleSelectValue":
                    continue
                fname = ((fv.get("field") or {}).get("name") or "").strip()
                oname = (fv.get("name") or "").strip()
                if fname and oname:
                    key = (fname, oname)
                    counts[key] = counts.get(key, 0) + 1
    return counts


def audit_pinned_fields_drift(schema: dict, org_data: dict) -> list[str]:
    """Compare desired pinned_issue_types in schema['issue_fields'] against live issueTypes.pinnedFields."""
    desired_by_type: dict[str, set[str]] = {
        str(it["name"]): set() for it in (schema.get("issue_types") or [])
    }
    for fspec in schema.get("issue_fields") or []:
        fname = str(fspec["name"])
        for it_name in fspec.get("pinned_issue_types") or []:
            desired_by_type.setdefault(str(it_name), set()).add(fname)

    live_by_type: dict[str, set[str]] = {}
    live_types = ((org_data.get("organization") or {}).get("issueTypes") or {}).get("nodes") or []
    for lt in live_types:
        if not isinstance(lt, dict) or not lt.get("name"):
            continue
        pinned = {
            str(pf.get("name"))
            for pf in (lt.get("pinnedFields") or [])
            if isinstance(pf, dict) and pf.get("name")
        }
        live_by_type[str(lt["name"])] = pinned

    lines: list[str] = []
    for it_name in sorted(desired_by_type):
        want = desired_by_type[it_name]
        got = live_by_type.get(it_name, set())
        missing = sorted(want - got)
        extra = sorted(got - want)
        if missing or extra:
            parts = []
            if missing:
                parts.append(f"pin={missing}")
            if extra:
                parts.append(f"unpin={extra}")
            lines.append(f"  - {it_name}: {'; '.join(parts)}")
    return lines


def _normalize_live_options(options: list[dict] | None) -> list[dict]:
    indexed = list(enumerate(options or []))
    indexed.sort(key=lambda pair: (pair[1].get("priority") if pair[1].get("priority") is not None else 999, pair[0]))
    out: list[dict] = []
    for idx, (_, opt) in enumerate(indexed, 1):
        out.append({
            "id": opt.get("id"),
            "name": str(opt.get("name") or ""),
            "color": str(opt.get("color") or "").lower(),
            "description": str(opt.get("description") or ""),
            "priority": int(opt.get("priority") or idx),
        })
    return out


def _desired_options_normalized(fspec: dict) -> list[dict]:
    out: list[dict] = []
    for idx, opt in enumerate(fspec.get("options") or [], 1):
        out.append({
            "name": str(opt["name"]),
            "color": str(opt["color"]).lower(),
            "description": str(opt.get("description") or ""),
            "priority": idx,
        })
    return out


def _field_matches(live_field: dict, fspec: dict) -> bool:
    live_vis = _REST_VIS_NORMALIZE.get(str(live_field.get("visibility") or ""), str(live_field.get("visibility") or ""))
    want_vis = _REST_VIS_NORMALIZE.get(str(fspec.get("visibility") or "all"), "all")
    if live_vis != want_vis:
        return False
    if str(live_field.get("description") or "") != str(fspec.get("description") or ""):
        return False
    if str(fspec.get("data_type") or "").lower() == "single_select":
        live_opts = [
            (o["name"], o["color"], o["description"], o["priority"])
            for o in _normalize_live_options(live_field.get("options"))
        ]
        want_opts = [
            (o["name"], o["color"], o["description"], o["priority"])
            for o in _desired_options_normalized(fspec)
        ]
        if live_opts != want_opts:
            return False
    return True


def sync_issue_fields(
    *,
    schema_path: Path | str | None = None,
    allow_option_delete: bool = False,
    dry_run: bool = False,
    runner=None,
) -> bool:
    """Reconcile native Org Issue Fields from project_cms_schema.json (local-only, requires admin:org).

    - Checks actual live option usage (in_use_count > 0) before refusing dropped options.
    - Preserves existing option IDs when updating via REST PATCH, falling back to GraphQL
      createIssueField/updateIssueField when REST write endpoints are unavailable.
    - Prints a read-only pinnedFields drift audit comparing schema['issue_fields'][*]['pinned_issue_types']
      against live organization.issueTypes[*].pinnedFields.
    """
    schema = load_cms_schema(schema_path)
    desired_fields = schema.get("issue_fields") or []

    # 1. Read live REST org issue fields (numeric IDs + option numeric IDs)
    rest_ok, rest_out, rest_err = _run_read(
        ["gh", "api", f"orgs/{ORG}/issue-fields", "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}"],
        runner=runner,
    )
    if not rest_ok:
        sys.stderr.write(f"[FAIL] could not list org issue fields for {ORG}: {rest_err}\n")
        return False
    try:
        rest_list = json.loads(rest_out) if rest_out.strip() else []
    except json.JSONDecodeError as exc:
        sys.stderr.write(f"[FAIL] malformed JSON from org issue-fields: {exc}\n")
        return False
    rest_by_name = {
        str(item["name"]): item
        for item in rest_list
        if isinstance(item, dict) and item.get("name")
    }

    # 2. Read GraphQL org planning state (org node ID, live option usage counts, pinnedFields)
    gql_ok, org_data, gql_err = _query_org_planning_state(runner=runner)
    if not gql_ok:
        sys.stderr.write(f"[FAIL] could not query GraphQL org planning state for {ORG}: {gql_err}\n")
        return False
    org_node_id = (org_data.get("organization") or {}).get("id") or ""
    gql_fields_nodes = ((org_data.get("organization") or {}).get("issueFields") or {}).get("nodes") or []
    gql_by_name = {
        str(item["name"]): item
        for item in gql_fields_nodes
        if isinstance(item, dict) and item.get("name")
    }
    in_use_counts = compute_option_usage(org_data)

    all_ok = True
    for fspec in desired_fields:
        fname = str(fspec["name"])
        dtype = str(fspec["data_type"]).lower()
        desc = str(fspec.get("description") or "")
        vis = str(fspec.get("visibility") or "all").lower()
        want_opts = _desired_options_normalized(fspec) if dtype == "single_select" else None

        existing_rest = rest_by_name.get(fname)
        existing_gql = gql_by_name.get(fname)
        existing = existing_rest or existing_gql

        if existing:
            # Verify data_type matches
            live_dtype = str(existing.get("data_type") or existing.get("dataType") or "").lower()
            if live_dtype and live_dtype != dtype:
                sys.stderr.write(
                    f"  [FAIL] issue field {fname!r} live data_type={live_dtype!r} != schema {dtype!r}\n"
                )
                all_ok = False
                continue

            # Check in-use option deletion guard BEFORE any mutation
            if dtype == "single_select":
                want_names = {o["name"] for o in (want_opts or [])}
                live_opts = _normalize_live_options(existing.get("options"))
                blocked_drops: list[str] = []
                for lopt in live_opts:
                    if lopt["name"] not in want_names:
                        used = in_use_counts.get((fname, lopt["name"]), 0)
                        if used > 0 and not allow_option_delete:
                            blocked_drops.append(f"{lopt['name']!r} (in_use={used})")
                if blocked_drops:
                    sys.stderr.write(
                        f"  [FAIL] refusing to drop in-use option(s) on Org Issue Field {fname!r}: "
                        f"{', '.join(blocked_drops)}. Re-run with --allow-option-delete to override.\n"
                    )
                    all_ok = False
                    continue

            if _field_matches(existing, fspec):
                fid = existing.get("id")
                print(f"[OK] issue field unchanged: {fname} (id={fid})")
                continue

            # Update existing org issue field (REST PATCH preserving option IDs, GraphQL updateIssueField fallback)
            updated = False
            if existing_rest and existing_rest.get("id") is not None:
                live_opt_ids = {
                    str(o["name"]): o["id"]
                    for o in (existing_rest.get("options") or [])
                    if isinstance(o, dict) and o.get("name") and o.get("id") is not None
                }
                rest_payload: dict = {
                    "name": fname,
                    "description": desc,
                    "visibility": vis,
                }
                if want_opts is not None:
                    rest_opts = []
                    for opt in want_opts:
                        entry = {
                            "name": opt["name"],
                            "color": opt["color"],
                            "description": opt["description"],
                            "priority": opt["priority"],
                        }
                        if opt["name"] in live_opt_ids:
                            entry["id"] = live_opt_ids[opt["name"]]
                        rest_opts.append(entry)
                    rest_payload["options"] = rest_opts
                rest_upd_ok, _, rest_upd_err = _run(
                    [
                        "gh", "api", "-X", "PATCH",
                        f"orgs/{ORG}/issue-fields/{existing_rest['id']}",
                        "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}",
                        "--input", "-",
                    ],
                    input_data=json.dumps(rest_payload),
                    dry_run=dry_run,
                    runner=runner,
                )
                if rest_upd_ok:
                    updated = True
                    if not dry_run:
                        print(f"[OK] issue field updated (REST): {fname} (id={existing_rest['id']})")
                else:
                    print(
                        f"[INFO] REST PATCH orgs/{ORG}/issue-fields/{existing_rest['id']} returned error "
                        f"for {fname!r} ({rest_upd_err}); trying GraphQL updateIssueField"
                    )

            if not updated:
                node_id = (existing_rest or {}).get("node_id") or (existing_gql or {}).get("id")
                if not node_id:
                    sys.stderr.write(f"  [FAIL] missing GraphQL node ID for issue field {fname!r}\n")
                    all_ok = False
                    continue
                gql_input: dict = {
                    "id": node_id,
                    "name": fname,
                    "description": desc,
                    "visibility": _GQL_VIS_MAP.get(vis, "ALL"),
                }
                if want_opts is not None:
                    gql_input["options"] = [
                        {
                            "name": opt["name"],
                            "color": opt["color"].upper(),
                            "description": opt["description"],
                            "priority": opt["priority"],
                        }
                        for opt in want_opts
                    ]
                mut = """
                mutation($input: UpdateIssueFieldInput!) {
                  updateIssueField(input: $input) {
                    issueField {
                      __typename
                      ... on IssueFieldSingleSelect { id name visibility }
                      ... on IssueFieldDate { id name visibility }
                      ... on IssueFieldText { id name visibility }
                    }
                  }
                }
                """
                g_ok, _, g_err = _gql_mutate(mut, {"input": gql_input}, dry_run=dry_run, runner=runner)
                if g_ok:
                    if not dry_run:
                        print(f"[OK] issue field updated (GraphQL): {fname} (id={node_id})")
                else:
                    sys.stderr.write(f"  [FAIL] issue field update failed for {fname!r}: {g_err}\n")
                    all_ok = False
        else:
            # Create new Org Issue Field (REST POST, GraphQL createIssueField fallback)
            created = False
            rest_payload = {
                "name": fname,
                "description": desc,
                "data_type": dtype,
                "visibility": vis,
            }
            if want_opts is not None:
                rest_payload["options"] = want_opts
            rest_cre_ok, _, rest_cre_err = _run(
                [
                    "gh", "api", "-X", "POST",
                    f"orgs/{ORG}/issue-fields",
                    "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}",
                    "--input", "-",
                ],
                input_data=json.dumps(rest_payload),
                dry_run=dry_run,
                runner=runner,
            )
            if rest_cre_ok:
                created = True
                if not dry_run:
                    print(f"[OK] issue field created (REST): {fname}")
            else:
                print(
                    f"[INFO] REST POST orgs/{ORG}/issue-fields returned error for {fname!r} "
                    f"({rest_cre_err}); trying GraphQL createIssueField"
                )

            if not created:
                if not org_node_id:
                    sys.stderr.write(f"  [FAIL] missing org node ID for GraphQL createIssueField({fname!r})\n")
                    all_ok = False
                    continue
                gql_input = {
                    "ownerId": org_node_id,
                    "name": fname,
                    "description": desc,
                    "dataType": dtype.upper(),
                    "visibility": _GQL_VIS_MAP.get(vis, "ALL"),
                }
                if want_opts is not None:
                    gql_input["options"] = [
                        {
                            "name": opt["name"],
                            "color": opt["color"].upper(),
                            "description": opt["description"],
                            "priority": opt["priority"],
                        }
                        for opt in want_opts
                    ]
                mut = """
                mutation($input: CreateIssueFieldInput!) {
                  createIssueField(input: $input) {
                    issueField {
                      __typename
                      ... on IssueFieldSingleSelect { id name visibility }
                      ... on IssueFieldDate { id name visibility }
                      ... on IssueFieldText { id name visibility }
                    }
                  }
                }
                """
                g_ok, _, g_err = _gql_mutate(mut, {"input": gql_input}, dry_run=dry_run, runner=runner)
                if g_ok:
                    if not dry_run:
                        print(f"[OK] issue field created (GraphQL): {fname}")
                else:
                    sys.stderr.write(f"  [FAIL] issue field create failed for {fname!r}: {g_err}\n")
                    all_ok = False

    # 3. Read-only pinnedFields drift audit (GitHub API does not expose write mutations for pinning)
    drift_lines = audit_pinned_fields_drift(schema, org_data)
    if drift_lines:
        print(
            "\n[INFO] Org Issue Field -> Issue Type pinning drift (apply once at "
            f"https://github.com/organizations/{ORG}/settings/issue-fields):"
        )
        for line in drift_lines:
            print(line)
    else:
        print("[OK] All Org Issue Fields match schema pinned_issue_types across all Issue Types.")

    return all_ok


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Synchronize Kanso-Project GitHub repository metadata, labels, security, and org planning."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned gh CLI / API mutations without modifying remote GitHub state.",
    )
    parser.add_argument(
        "--schema",
        default=str(DEFAULT_SCHEMA_PATH),
        help="Path to project_cms_schema.json (used by --sync-issue-types / --sync-issue-fields).",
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
        "--sync-issue-types",
        action="store_true",
        help="Local-only (admin:org): reconcile native Org Issue Types from project_cms_schema.json.",
    )
    parser.add_argument(
        "--only-issue-types",
        action="store_true",
        help="Run only --sync-issue-types (skip repo metadata, labels, and security).",
    )
    parser.add_argument(
        "--sync-issue-fields",
        action="store_true",
        help="Local-only (admin:org): reconcile native Org Issue Fields from project_cms_schema.json.",
    )
    parser.add_argument(
        "--only-issue-fields",
        action="store_true",
        help="Run only --sync-issue-fields (skip repo metadata, labels, and security).",
    )
    parser.add_argument(
        "--sync-org-planning",
        action="store_true",
        help="Local-only (admin:org): combine --sync-issue-types and --sync-issue-fields (alongside repo metadata & labels).",
    )
    parser.add_argument(
        "--only-org-planning",
        action="store_true",
        help="Run only --sync-issue-types and --sync-issue-fields (skip repo metadata, labels, and security).",
    )
    parser.add_argument(
        "--allow-option-delete",
        action="store_true",
        help="Allow --sync-issue-fields to drop single-select options that are currently in use on live issues.",
    )
    parser.add_argument(
        "--skip-labels",
        action="store_true",
        help="Skip creating/updating the standardized repository labels.",
    )
    return parser


def main(argv: list[str] | None = None, *, runner=None) -> int:
    args = build_parser().parse_args(argv)
    expected = {spec.name for spec in ECOSYSTEM_REPOS}
    missing = sorted(expected - set(REPO_METADATA))
    if missing:
        sys.stderr.write(f"[ERROR] REPO_METADATA missing registered repos: {', '.join(missing)}\n")
        return 1

    only_mode = bool(
        args.only_security or args.only_issue_types or args.only_issue_fields or args.only_org_planning
    )
    do_meta = not only_mode
    do_security = bool(args.sync_security or args.only_security)
    do_issue_types = bool(
        args.sync_issue_types or args.only_issue_types or args.sync_org_planning or args.only_org_planning
    )
    do_issue_fields = bool(
        args.sync_issue_fields or args.only_issue_fields or args.sync_org_planning or args.only_org_planning
    )

    ok = True
    if do_meta:
        if not sync_org_metadata(dry_run=args.dry_run, skip_labels=args.skip_labels, runner=runner):
            ok = False

    if do_security:
        if not sync_secret_scanning(dry_run=args.dry_run, runner=runner):
            ok = False

    if do_issue_types:
        if not sync_issue_types(schema_path=args.schema, dry_run=args.dry_run, runner=runner):
            ok = False

    if do_issue_fields:
        if not sync_issue_fields(
            schema_path=args.schema,
            allow_option_delete=args.allow_option_delete,
            dry_run=args.dry_run,
            runner=runner,
        ):
            ok = False

    if not ok:
        return 1
    print("[DONE] Kanso-Project GitHub synchronization complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Declarative, idempotent CMS sync engine for GitHub Project #2 (Kanso-Project Management).

Single source of truth: ``development.kanso/scripts/project_cms_schema.json`` +
``development.kanso/scripts/_workspace.py`` (zero duplicated repo lists and zero sibling
repo checkouts required in CI).

Usage:
  python3 development.kanso/scripts/sync_project_cms.py --validate-schema
  python3 development.kanso/scripts/sync_project_cms.py --apply-schema --sync-items --dry-run
  python3 development.kanso/scripts/sync_project_cms.py --migrate-project-fields --prune-migrated-project-fields --apply-schema --sync-items --backfill-all-closed --post-status --status-cadence always
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _workspace import CDN_BASE, ECOSYSTEM_REPOS, GH_ORG  # noqa: E402

DEFAULT_SCHEMA_PATH = _SCRIPTS_DIR / "project_cms_schema.json"
GRAPHQL_FEATURES_HEADER = "GraphQL-Features: issue_types,issue_fields,sub_issues"
REST_API_VERSION = "2026-03-10"

VALID_REST_COLORS = frozenset({"gray", "blue", "green", "yellow", "orange", "red", "pink", "purple"})
VALID_GQL_COLORS = frozenset({"GRAY", "BLUE", "GREEN", "YELLOW", "ORANGE", "RED", "PINK", "PURPLE"})
VALID_ISSUE_FIELD_TYPES = frozenset({"single_select", "text", "date", "number", "multi_select"})
VALID_PROJECT_FIELD_TYPES = frozenset({"SINGLE_SELECT", "TEXT", "DATE", "NUMBER"})
VALID_VIEW_LAYOUTS = frozenset({"TABLE_LAYOUT", "BOARD_LAYOUT", "ROADMAP_LAYOUT"})
FORBIDDEN_CUSTOM_PROJECT_FIELDS = frozenset({"type", "work type"})
BUILTIN_PROJECT_FIELDS = frozenset({
    "Title",
    "Assignees",
    "Labels",
    "Linked pull requests",
    "Milestone",
    "Repository",
    "Reviewers",
    "Parent issue",
    "Sub-issues progress",
    "Type",
    "Created",
    "Updated",
    "Closed",
})
ENVIRONMENT_ISSUE_TYPES = frozenset({"Bug", "Concern", "Performance"})
CONCERN_ID_RE = re.compile(r"\bC-(\d+)\b", re.IGNORECASE)
TITLE_PREFIX_RE = re.compile(r"^\[\s*([A-Za-z]+)(?:\b|\s|\])")
TYPE_FILTER_RE = re.compile(r"(?:^|\s)-?type:([^\s]+)")
FORM_HEADING_RE = re.compile(r"^###\s+(.+?)\s*$", re.MULTILINE)
TRANSIENT_ERR_MARKERS = ("502", "503", "504", "secondary rate limit", "something went wrong", "timeout")

OPTION_ALIASES: dict[str, str] = {
    # Channel aliases
    "omega": "omega (Kodi 21)",
    "kodi 21": "omega (Kodi 21)",
    "kodi 21 (omega)": "omega (Kodi 21)",
    "omega (kodi 21) only": "omega (Kodi 21)",
    "piers": "piers (Kodi 22)",
    "kodi 22": "piers (Kodi 22)",
    "kodi 22 (piers)": "piers (Kodi 22)",
    "piers (kodi 22) only": "piers (Kodi 22)",
    "omega & piers": "omega + piers",
    "omega + piers": "omega + piers",
    "both": "omega + piers",
    "repo": "repo (Universal)",
    "universal": "repo (Universal)",
    "universal (repo)": "repo (Universal)",
    "webext": "webext (Browser)",
    "browser": "webext (Browser)",
    "data": "data (Releases)",
    "infra": "infra / dev",
    "dev": "infra / dev",
    "infrastructure / dev tooling": "infra / dev",
    # Priority aliases
    "p0": "P0 Critical",
    "critical": "P0 Critical",
    "urgent": "P0 Critical",
    "p0 critical": "P0 Critical",
    "p1": "P1 High",
    "high": "P1 High",
    "p1 high": "P1 High",
    "p2": "P2 Normal",
    "normal": "P2 Normal",
    "medium": "P2 Normal",
    "p2 normal": "P2 Normal",
    "p3": "P3 Nice-to-Have",
    "low": "P3 Nice-to-Have",
    "nice-to-have": "P3 Nice-to-Have",
    "p3 nice-to-have": "P3 Nice-to-Have",
    # Environment aliases
    "all": "All Platforms",
    "all platforms": "All Platforms",
    "android 32-bit": "Android ARM (32-bit)",
    "android arm 32-bit": "Android ARM (32-bit)",
    "armv7": "Android ARM (32-bit)",
    "android 64-bit": "Android ARM64 (64-bit)",
    "android arm64": "Android ARM64 (64-bit)",
    "arm64": "Android ARM64 (64-bit)",
    "linux": "Linux",
    "windows": "Windows",
    "macos": "macOS",
    "mac": "macOS",
}

FORM_HEADING_TO_FIELD: dict[str, str] = {
    "channel": "Channel",
    "target channel": "Channel",
    "kodi version / channel": "Channel",
    "component": "Component",
    "sub-project / component": "Component",
    "sub-project": "Component",
    "environment": "Environment",
    "runtime os / hardware": "Environment",
    "runtime os": "Environment",
    "device / os": "Environment",
    "priority": "Priority",
    "severity": "Priority",
    "priority hint": "Priority",
    "concern id": "Concern ID",
    "concern id (c-xx)": "Concern ID",
}


def editable_repo_specs() -> list:
    """Return canonical editable Kanso-Project repos (excluding Pages CDN) from _workspace.py."""
    return [spec for spec in ECOSYSTEM_REPOS if not spec.is_pages_cdn]


def load_schema(schema_path: Path | str | None = None) -> dict:
    path = Path(schema_path) if schema_path else DEFAULT_SCHEMA_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_option_name(raw_value: str | None, valid_options: list[str] | tuple[str, ...]) -> str | None:
    """Normalize a raw option string against canonical option names via exact, alias, or unique prefix match."""
    if not raw_value:
        return None
    cleaned = str(raw_value).strip()
    if not cleaned or cleaned.lower() == "_no response_":
        return None
    if cleaned in valid_options:
        return cleaned
    lower_map = {opt.lower(): opt for opt in valid_options}
    low = cleaned.lower()
    if low in lower_map:
        return lower_map[low]
    alias = OPTION_ALIASES.get(low)
    if alias and alias in valid_options:
        return alias
    # Strip trailing parenthetical hint e.g. "P1 High — urgent" or "omega (Kodi 21) — ..."
    for sep in (" — ", " - "):
        if sep in low:
            head = low.split(sep, 1)[0].strip()
            if head in lower_map:
                return lower_map[head]
            head_alias = OPTION_ALIASES.get(head)
            if head_alias and head_alias in valid_options:
                return head_alias
    # Unambiguous case-insensitive prefix match
    prefixes = [opt for opt in valid_options if opt.lower().startswith(low)]
    if len(prefixes) == 1:
        return prefixes[0]
    return None


def extract_concern_ids(text: str | None) -> str | None:
    """Extract unique C-\\d+ tokens in order and join with ' / ' (e.g. 'C-55 / C-59')."""
    if not text:
        return None
    seen: list[str] = []
    for num in CONCERN_ID_RE.findall(str(text)):
        token = f"C-{num}"
        if token not in seen:
            seen.append(token)
    return " / ".join(seen) if seen else None


def infer_issue_type(labels: list[str], title: str, schema: dict) -> str | None:
    """Infer native Org Issue Type from legacy labels first, then leading [Tag] title prefix."""
    lower_labels = {str(lbl).strip().lower() for lbl in (labels or []) if str(lbl).strip()}
    for pair in schema.get("legacy_label_issue_type") or []:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        lbl, target = str(pair[0]).strip().lower(), str(pair[1]).strip()
        if lbl in lower_labels:
            return target

    title_map = {
        str(k).strip().lower(): str(v).strip()
        for k, v in (schema.get("title_prefix_issue_type") or {}).items()
    }
    m = TITLE_PREFIX_RE.match((title or "").strip())
    if m:
        tag = m.group(1).lower()
        if tag in title_map:
            return title_map[tag]
    return None


def parse_issue_form_body(body: str | None, issue_field_options: dict[str, list[str]]) -> dict[str, str]:
    """Deterministically parse GitHub Issue Form '### <Heading>' sections into Org Issue Field values.

    Explicitly ignores 'Graduation Target' so new Concern issues never prematurely receive a
    target Release Stage as their current Release Stage.
    """
    if not body:
        return {}
    matches = list(FORM_HEADING_RE.finditer(body))
    if not matches:
        return {}

    parsed: dict[str, str] = {}
    for idx, match in enumerate(matches):
        heading = match.group(1).strip()
        low_heading = heading.lower()
        # Explicitly ignore Graduation Target (target state != current Release Stage)
        if "graduation target" in low_heading:
            continue
        target_field = FORM_HEADING_TO_FIELD.get(low_heading)
        if not target_field:
            continue
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        raw_section = body[start:end].strip()
        if not raw_section:
            continue
        # Use first non-empty line for dropdown/input fields
        first_line = next((ln.strip() for ln in raw_section.splitlines() if ln.strip()), "")
        if not first_line or first_line.lower() == "_no response_":
            continue
        if target_field == "Concern ID":
            extracted = extract_concern_ids(first_line)
            parsed[target_field] = extracted or first_line[:64]
        elif target_field in issue_field_options:
            norm = normalize_option_name(first_line, issue_field_options[target_field])
            if norm:
                parsed[target_field] = norm
        else:
            parsed[target_field] = first_line[:128]
    return parsed


def validate_schema(schema: dict, *, editable_repos: list[str] | None = None) -> list[str]:
    """Strictly validate project_cms_schema.json offline; returns a list of error strings."""
    errors: list[str] = []

    if not isinstance(schema.get("public"), bool):
        errors.append("schema['public'] must be a boolean")
    if not str(schema.get("title") or "").strip():
        errors.append("schema['title'] must be a non-empty string")
    if not isinstance(schema.get("project_number"), int) or schema["project_number"] <= 0:
        errors.append("schema['project_number'] must be a positive integer")
    if not str(schema.get("org") or "").strip():
        errors.append("schema['org'] must be a non-empty string")

    # 1. Validate native Org Issue Types
    issue_types = schema.get("issue_types")
    issue_type_names: set[str] = set()
    if not isinstance(issue_types, list) or not issue_types:
        errors.append("schema['issue_types'] must be a non-empty list")
    else:
        for idx, it in enumerate(issue_types):
            if not isinstance(it, dict):
                errors.append(f"issue_types[{idx}] must be an object")
                continue
            name = str(it.get("name") or "").strip()
            color = str(it.get("color") or "")
            desc = str(it.get("description") or "").strip()
            if not name:
                errors.append(f"issue_types[{idx}] missing name")
            elif name in issue_type_names:
                errors.append(f"duplicate issue_type name: {name!r}")
            else:
                issue_type_names.add(name)
            if color not in VALID_REST_COLORS:
                errors.append(f"issue_types[{name or idx}] invalid REST color {color!r} (must be lowercase)")
            if not desc:
                errors.append(f"issue_types[{name or idx}] missing non-empty description")
            if not isinstance(it.get("is_enabled", True), bool):
                errors.append(f"issue_types[{name or idx}] is_enabled must be bool")

    # 2. Validate native Org Issue Fields
    issue_fields = schema.get("issue_fields")
    issue_field_names: set[str] = set()
    issue_field_options: dict[str, set[str]] = {}
    if not isinstance(issue_fields, list) or not issue_fields:
        errors.append("schema['issue_fields'] must be a non-empty list")
    else:
        for idx, fspec in enumerate(issue_fields):
            if not isinstance(fspec, dict):
                errors.append(f"issue_fields[{idx}] must be an object")
                continue
            fname = str(fspec.get("name") or "").strip()
            dtype = str(fspec.get("data_type") or "")
            vis = str(fspec.get("visibility") or "")
            if not fname:
                errors.append(f"issue_fields[{idx}] missing name")
            elif fname.lower() in {n.lower() for n in issue_field_names}:
                errors.append(f"duplicate issue_field name: {fname!r}")
            else:
                issue_field_names.add(fname)
            if dtype not in VALID_ISSUE_FIELD_TYPES:
                errors.append(f"issue_fields[{fname or idx}] invalid data_type {dtype!r}")
            if vis != "all":
                errors.append(f"issue_fields[{fname or idx}] visibility must be 'all', got {vis!r}")
            pinned = fspec.get("pinned_issue_types")
            if not isinstance(pinned, list) or not pinned:
                errors.append(f"issue_fields[{fname or idx}] pinned_issue_types must be a non-empty list")
            else:
                for ptype in pinned:
                    if ptype not in issue_type_names:
                        errors.append(
                            f"issue_fields[{fname or idx}] pinned_issue_types references unknown type {ptype!r}"
                        )
            if dtype in ("single_select", "multi_select"):
                opts = fspec.get("options")
                if not isinstance(opts, list) or not opts:
                    errors.append(f"issue_fields[{fname or idx}] must define non-empty options")
                else:
                    opt_names: set[str] = set()
                    for oidx, opt in enumerate(opts):
                        oname = str((opt or {}).get("name") or "").strip()
                        ocolor = str((opt or {}).get("color") or "")
                        if not oname:
                            errors.append(f"issue_fields[{fname}].options[{oidx}] missing name")
                        elif oname in opt_names:
                            errors.append(f"issue_fields[{fname}] duplicate option {oname!r}")
                        else:
                            opt_names.add(oname)
                        if ocolor not in VALID_REST_COLORS:
                            errors.append(
                                f"issue_fields[{fname}].options[{oname or oidx}] invalid color {ocolor!r}"
                            )
                    issue_field_options[fname] = opt_names

    # 3. Validate Project #2 custom fields (only Status; forbid Type, Work Type, and any issue_fields overlap)
    proj_fields = schema.get("fields")
    proj_field_names: set[str] = set()
    issue_field_lower = {n.lower() for n in issue_field_names}
    if not isinstance(proj_fields, list) or not proj_fields:
        errors.append("schema['fields'] must define at least Project Status field")
    else:
        for idx, pf in enumerate(proj_fields):
            pname = str((pf or {}).get("name") or "").strip()
            dtype = str((pf or {}).get("data_type") or "")
            if not pname:
                errors.append(f"fields[{idx}] missing name")
                continue
            if pname.lower() in FORBIDDEN_CUSTOM_PROJECT_FIELDS:
                errors.append(f"fields[{pname!r}] is forbidden (use native GitHub Org Issue Types instead)")
            if pname.lower() in issue_field_lower:
                errors.append(
                    f"fields[{pname!r}] duplicates native Org Issue Field {pname!r} (do not duplicate on Project)"
                )
            if pname in proj_field_names:
                errors.append(f"duplicate project field name: {pname!r}")
            proj_field_names.add(pname)
            if dtype not in VALID_PROJECT_FIELD_TYPES:
                errors.append(f"fields[{pname}] invalid data_type {dtype!r}")
            if dtype == "SINGLE_SELECT":
                opts = (pf or {}).get("options") or []
                seen_opts: set[str] = set()
                if not opts:
                    errors.append(f"fields[{pname}] missing options")
                for oidx, opt in enumerate(opts):
                    oname = str((opt or {}).get("name") or "").strip()
                    ocolor = str((opt or {}).get("color") or "")
                    if not oname:
                        errors.append(f"fields[{pname}].options[{oidx}] missing name")
                    elif oname in seen_opts:
                        errors.append(f"fields[{pname}] duplicate option {oname!r}")
                    else:
                        seen_opts.add(oname)
                    if ocolor not in VALID_GQL_COLORS:
                        errors.append(
                            f"fields[{pname}].options[{oname or oidx}] invalid GraphQL color {ocolor!r}"
                        )

    # 4. Validate repo_defaults parity against _workspace.ECOSYSTEM_REPOS
    expected_repos = (
        list(editable_repos)
        if editable_repos is not None
        else [spec.name for spec in editable_repo_specs()]
    )
    repo_defaults = schema.get("repo_defaults")
    if not isinstance(repo_defaults, dict):
        errors.append("schema['repo_defaults'] must be an object")
    else:
        missing_repos = sorted(set(expected_repos) - set(repo_defaults.keys()))
        extra_repos = sorted(set(repo_defaults.keys()) - set(expected_repos))
        if missing_repos:
            errors.append(f"repo_defaults missing editable repos from _workspace.py: {', '.join(missing_repos)}")
        if extra_repos:
            errors.append(f"repo_defaults contains unknown/CDN repos: {', '.join(extra_repos)}")
        for rname, defaults in repo_defaults.items():
            if not isinstance(defaults, dict):
                errors.append(f"repo_defaults[{rname}] must be an object")
                continue
            for req_field in ("Component", "Channel", "Environment"):
                val = defaults.get(req_field)
                valid_set = issue_field_options.get(req_field, set())
                if val not in valid_set:
                    errors.append(
                        f"repo_defaults[{rname}][{req_field!r}]={val!r} not in issue_fields[{req_field!r}] options"
                    )

    # 5. Validate legacy_label_issue_type and title_prefix_issue_type
    for idx, pair in enumerate(schema.get("legacy_label_issue_type") or []):
        if not isinstance(pair, list) or len(pair) != 2:
            errors.append(f"legacy_label_issue_type[{idx}] must be [label, issue_type]")
            continue
        if pair[1] not in issue_type_names:
            errors.append(f"legacy_label_issue_type[{pair[0]!r}] targets unknown issue_type {pair[1]!r}")
    for tag, target in (schema.get("title_prefix_issue_type") or {}).items():
        if target not in issue_type_names:
            errors.append(f"title_prefix_issue_type[{tag!r}] targets unknown issue_type {target!r}")

    # 6. Validate views (layouts, type: filters, and visible_fields)
    allowed_columns = BUILTIN_PROJECT_FIELDS | proj_field_names | issue_field_names
    views = schema.get("views")
    if not isinstance(views, list) or not views:
        errors.append("schema['views'] must be a non-empty list")
    else:
        seen_views: set[str] = set()
        for idx, view in enumerate(views):
            vname = str((view or {}).get("name") or "").strip()
            layout = str((view or {}).get("layout") or "")
            flt = str((view or {}).get("filter") or "")
            cols = (view or {}).get("visible_fields") or []
            if not vname:
                errors.append(f"views[{idx}] missing name")
            elif vname in seen_views:
                errors.append(f"duplicate view name: {vname!r}")
            else:
                seen_views.add(vname)
            if layout not in VALID_VIEW_LAYOUTS:
                errors.append(f"views[{vname or idx}] invalid layout {layout!r}")
            for raw_tok in TYPE_FILTER_RE.findall(flt):
                for part in raw_tok.split(","):
                    cleaned = part.strip().strip('"').strip("'")
                    if cleaned and cleaned not in issue_type_names:
                        errors.append(
                            f"views[{vname or idx}] filter references unknown issue type {cleaned!r}"
                        )
            for col in cols:
                if col not in allowed_columns:
                    errors.append(f"views[{vname or idx}] visible_fields references unknown column {col!r}")

    return errors


def render_project_readme(schema: dict) -> str:
    """Render Project #2 README dynamically using the live editable repo list from _workspace.py."""
    org = str(schema.get("org") or GH_ORG)
    rows = [
        "| Repository | Channel(s) | Summary |",
        "| :--- | :--- | :--- |",
    ]
    for spec in editable_repo_specs():
        ch_label = spec.channel_label or (", ".join(f"`{c}`" for c in spec.channels) if spec.channels else "—")
        rows.append(
            f"| [`{spec.name}`](https://github.com/{org}/{spec.name}) | {ch_label} | {spec.summary} |"
        )
    table = "\n".join(rows)
    template = str(schema.get("readme_template") or "")
    return template.replace("{{REPO_TABLE}}", table).strip() + "\n"


class GitHubClient:
    """Thin stdlib GraphQL + REST wrapper over gh CLI with retry/backoff and mutation counting."""

    def __init__(
        self,
        *,
        dry_run: bool = False,
        runner=None,
        sleep_fn=None,
        max_retries: int = 3,
    ) -> None:
        self.dry_run = dry_run
        self._runner = runner or subprocess.run
        self._sleep = sleep_fn or time.sleep
        self._max_retries = max_retries
        self.mutations: list[str] = []

    def _exec(self, cmd: list[str], *, input_data: str | None = None) -> tuple[bool, str, str]:
        for attempt in range(self._max_retries):
            kwargs: dict = {"capture_output": True, "text": True, "check": False}
            if input_data is not None:
                kwargs["input"] = input_data
            res = self._runner(cmd, **kwargs)
            if res.returncode == 0:
                return True, res.stdout or "", (res.stderr or "").strip()
            err = (res.stderr or res.stdout or "").strip()
            low = err.lower()
            if attempt + 1 < self._max_retries and any(tok in low for tok in TRANSIENT_ERR_MARKERS):
                self._sleep(float(2**attempt))
                continue
            return False, res.stdout or "", err
        return False, "", "exhausted retries"

    def graphql_query(self, query: str, variables: dict | None = None) -> dict:
        payload: dict = {"query": query}
        if variables:
            payload["variables"] = variables
        cmd = ["gh", "api", "graphql", "-H", GRAPHQL_FEATURES_HEADER, "--input", "-"]
        ok, out, err = self._exec(cmd, input_data=json.dumps(payload))
        if not ok:
            raise RuntimeError(f"GraphQL query failed: {err}")
        parsed = json.loads(out) if out.strip() else {}
        if parsed.get("errors"):
            raise RuntimeError(f"GraphQL errors: {json.dumps(parsed['errors'])}")
        return parsed.get("data") or {}

    def graphql_mutate(self, label: str, query: str, variables: dict) -> dict:
        self.mutations.append(label)
        if self.dry_run:
            print(f"[DRY-RUN] {label}")
            return {}
        payload = {"query": query, "variables": variables}
        cmd = ["gh", "api", "graphql", "-H", GRAPHQL_FEATURES_HEADER, "--input", "-"]
        ok, out, err = self._exec(cmd, input_data=json.dumps(payload))
        if not ok:
            raise RuntimeError(f"GraphQL mutation {label!r} failed: {err}")
        parsed = json.loads(out) if out.strip() else {}
        if parsed.get("errors"):
            raise RuntimeError(f"GraphQL mutation {label!r} errors: {json.dumps(parsed['errors'])}")
        return parsed.get("data") or {}

    def rest_mutate(self, label: str, method: str, endpoint: str, payload: dict) -> dict:
        self.mutations.append(label)
        if self.dry_run:
            print(f"[DRY-RUN] {label}")
            return {}
        cmd = [
            "gh", "api", "-X", method, endpoint,
            "-H", f"X-GitHub-Api-Version: {REST_API_VERSION}",
            "--input", "-",
        ]
        ok, out, err = self._exec(cmd, input_data=json.dumps(payload))
        if not ok:
            raise RuntimeError(f"REST {method} {endpoint} ({label}) failed: {err}")
        return json.loads(out) if out.strip() else {}


def fetch_org_and_project_state(client: GitHubClient, org: str, project_number: int) -> dict:
    """Fetch org issueTypes, org issueFields, Project #2 metadata, fields, views, repos, status updates & paginated items."""
    base_query = """
    query($org: String!, $num: Int!) {
      organization(login: $org) {
        id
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
        issueFields(first: 50) {
          nodes {
            __typename
            ... on IssueFieldSingleSelect {
              id
              name
              dataType
              visibility
              options { id name color priority }
            }
            ... on IssueFieldDate { id name dataType visibility }
            ... on IssueFieldText { id name dataType visibility }
            ... on IssueFieldNumber { id name dataType visibility }
            ... on IssueFieldMultiSelect {
              id
              name
              dataType
              visibility
              options { id name color priority }
            }
          }
        }
        projectV2(number: $num) {
          id
          title
          shortDescription
          readme
          public
          repositories(first: 50) {
            nodes { id name }
          }
          fields(first: 50) {
            nodes {
              __typename
              ... on ProjectV2Field {
                id
                name
                dataType
                isIssueField
                issueField {
                  ... on IssueFieldSingleSelect { id name }
                  ... on IssueFieldDate { id name }
                  ... on IssueFieldText { id name }
                  ... on IssueFieldNumber { id name }
                  ... on IssueFieldMultiSelect { id name }
                }
              }
              ... on ProjectV2SingleSelectField {
                id
                name
                dataType
                isIssueField
                issueField {
                  ... on IssueFieldSingleSelect { id name }
                }
                options { id name color description }
              }
              ... on ProjectV2IterationField { id name dataType }
            }
          }
          views(first: 50) {
            nodes {
              id
              name
              layout
              filter
              visibleFields(first: 50) {
                nodes {
                  ... on ProjectV2FieldCommon { id name }
                }
              }
            }
          }
          statusUpdates(first: 5) {
            nodes { id status startDate targetDate createdAt body }
          }
        }
      }
    }
    """
    data = client.graphql_query(base_query, {"org": org, "num": project_number})
    org_node = data.get("organization") or {}
    proj = org_node.get("projectV2")
    if not proj:
        raise RuntimeError(f"Project #{project_number} not found in organization {org}")

    # Paginate Project #2 items (50 per page)
    items_query = """
    query($projId: ID!, $after: String) {
      node(id: $projId) {
        ... on ProjectV2 {
          items(first: 50, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes {
              id
              isArchived
              updatedAt
              content {
                __typename
                ... on Issue {
                  id
                  number
                  title
                  body
                  state
                  stateReason
                  closedAt
                  repository { name }
                  issueType { id name }
                  labels(first: 25) { nodes { name } }
                  blockedBy(first: 20) {
                    totalCount
                    nodes { state number repository { name } }
                  }
                  issueFieldValues(first: 25) {
                    nodes {
                      __typename
                      ... on IssueFieldSingleSelectValue {
                        optionId
                        name
                        field { ... on IssueFieldSingleSelect { id name } }
                      }
                      ... on IssueFieldTextValue {
                        value
                        field { ... on IssueFieldText { id name } }
                      }
                      ... on IssueFieldDateValue {
                        value
                        field { ... on IssueFieldDate { id name } }
                      }
                    }
                  }
                }
                ... on PullRequest {
                  id
                  number
                  title
                  state
                  isDraft
                  merged
                  repository { name }
                  closingIssuesReferences(first: 20) {
                    nodes { id number repository { name } }
                  }
                }
              }
              fieldValues(first: 25) {
                nodes {
                  __typename
                  ... on ProjectV2ItemFieldSingleSelectValue {
                    name
                    optionId
                    updatedAt
                    field { ... on ProjectV2FieldCommon { id name } }
                  }
                  ... on ProjectV2ItemFieldTextValue {
                    text
                    updatedAt
                    field { ... on ProjectV2FieldCommon { id name } }
                  }
                  ... on ProjectV2ItemFieldDateValue {
                    date
                    updatedAt
                    field { ... on ProjectV2FieldCommon { id name } }
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    all_items: list[dict] = []
    cursor: str | None = None
    while True:
        page = client.graphql_query(items_query, {"projId": proj["id"], "after": cursor})
        conn = ((page.get("node") or {}).get("items")) or {}
        all_items.extend(n for n in (conn.get("nodes") or []) if isinstance(n, dict))
        pinfo = conn.get("pageInfo") or {}
        if not pinfo.get("hasNextPage") or not pinfo.get("endCursor"):
            break
        cursor = pinfo["endCursor"]
    proj["items_list"] = all_items
    return org_node


def build_org_issue_field_catalog(org_node: dict) -> dict[str, dict]:
    """Resolve Org Issue Field catalogs strictly from organization.issueFields (never Project fields)."""
    catalog: dict[str, dict] = {}
    for node in ((org_node.get("issueFields") or {}).get("nodes")) or []:
        if not isinstance(node, dict) or not node.get("name"):
            continue
        opts = node.get("options") or []
        catalog[str(node["name"])] = {
            "id": node["id"],
            "name": str(node["name"]),
            "dataType": str(node.get("dataType") or ""),
            "visibility": str(node.get("visibility") or ""),
            "options": [
                {"id": o["id"], "name": str(o["name"])}
                for o in opts
                if isinstance(o, dict) and o.get("id") and o.get("name")
            ],
            "option_id_by_name": {
                str(o["name"]): o["id"]
                for o in opts
                if isinstance(o, dict) and o.get("id") and o.get("name")
            },
            "option_names": [str(o["name"]) for o in opts if isinstance(o, dict) and o.get("name")],
        }
    return catalog


def extract_issue_field_values(issue: dict) -> dict[str, str]:
    """Extract {field_name: value_str} from an Issue's GraphQL issueFieldValues nodes."""
    out: dict[str, str] = {}
    nodes = ((issue.get("issueFieldValues") or {}).get("nodes")) or []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        fname = ((node.get("field") or {}).get("name") or "").strip()
        if not fname:
            continue
        tname = node.get("__typename")
        if tname == "IssueFieldSingleSelectValue":
            val = (node.get("name") or "").strip()
            if val:
                out[fname] = val
        elif tname in ("IssueFieldTextValue", "IssueFieldDateValue"):
            val = (node.get("value") or "").strip()
            if val:
                out[fname] = val
    return out


def extract_project_item_field_values(item: dict) -> tuple[dict[str, str], dict[str, str]]:
    """Extract ({field_name: value_str}, {field_name: updatedAt}) from a ProjectV2Item's fieldValues."""
    vals: dict[str, str] = {}
    updated: dict[str, str] = {}
    for node in ((item.get("fieldValues") or {}).get("nodes")) or []:
        if not isinstance(node, dict):
            continue
        fname = ((node.get("field") or {}).get("name") or "").strip()
        if not fname:
            continue
        tname = node.get("__typename")
        val = None
        if tname == "ProjectV2ItemFieldSingleSelectValue":
            val = (node.get("name") or "").strip()
        elif tname == "ProjectV2ItemFieldTextValue":
            val = (node.get("text") or "").strip()
        elif tname == "ProjectV2ItemFieldDateValue":
            val = (node.get("date") or "").strip()
        if val:
            vals[fname] = val
            if node.get("updatedAt"):
                updated[fname] = str(node["updatedAt"])
    return vals, updated


def _truncate_rationale(text: str) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= 280 else cleaned[:277] + "..."


def set_issue_fields_batch(
    client: GitHubClient,
    issue_id: str,
    issue_ref: str,
    updates: dict[str, tuple[str, str]],
    catalog: dict[str, dict],
) -> bool:
    """Atomically write changed Org Issue Fields on one issue via GraphQL setIssueFieldValue.

    *updates* maps ``field_name -> (value_str, rationale_str)``.
    """
    inputs: list[dict] = []
    for fname, (val, rationale) in updates.items():
        fmeta = catalog.get(fname)
        if not fmeta:
            continue
        dtype = fmeta["dataType"]
        entry: dict = {
            "fieldId": fmeta["id"],
            "rationale": _truncate_rationale(rationale),
        }
        if dtype == "SINGLE_SELECT":
            opt_id = fmeta["option_id_by_name"].get(val)
            if not opt_id:
                continue
            entry["singleSelectOptionId"] = opt_id
        elif dtype == "TEXT":
            entry["textValue"] = str(val)
        elif dtype == "DATE":
            entry["dateValue"] = str(val)
        else:
            continue
        inputs.append(entry)

    if not inputs:
        return True

    mut = """
    mutation($input: SetIssueFieldValueInput!) {
      setIssueFieldValue(input: $input) {
        issue { id }
      }
    }
    """
    summary = ", ".join(f"{k}={updates[k][0]!r}" for k in updates if k in catalog)
    client.graphql_mutate(
        f"setIssueFieldValue({issue_ref}: {summary})",
        mut,
        {"input": {"issueId": issue_id, "issueFields": inputs}},
    )
    return True


def migrate_legacy_project_fields(
    client: GitHubClient,
    schema: dict,
    org_node: dict,
    *,
    prune: bool = False,
) -> bool:
    """Migrate legacy Project-scoped Priority/Channel/Component values into Org Issue Fields.

    Fail-closed: refuses to call deleteProjectV2Field when prune=True if ANY non-empty legacy
    value failed to map cleanly to an Org Issue Field option.
    """
    proj = org_node["projectV2"]
    catalog = build_org_issue_field_catalog(org_node)
    target_names = set(schema.get("migrated_project_fields") or [])
    legacy_fields = [
        f
        for f in ((proj.get("fields") or {}).get("nodes") or [])
        if isinstance(f, dict)
        and f.get("name") in target_names
        and not bool(f.get("isIssueField"))
    ]
    if not legacy_fields:
        print("[OK] No legacy Project-scoped fields remaining to migrate.")
        return True

    legacy_names = {str(f["name"]) for f in legacy_fields}
    unmapped_errors: list[str] = []

    for item in proj.get("items_list") or []:
        content = item.get("content") or {}
        if content.get("__typename") != "Issue":
            continue
        repo_name = ((content.get("repository") or {}).get("name")) or "?"
        issue_ref = f"{repo_name}#{content.get('number')}"
        existing_org_vals = extract_issue_field_values(content)
        proj_vals, _ = extract_project_item_field_values(item)

        issue_updates: dict[str, tuple[str, str]] = {}
        for fname in sorted(legacy_names):
            raw_val = proj_vals.get(fname)
            if not raw_val:
                continue
            fmeta = catalog.get(fname)
            if not fmeta:
                unmapped_errors.append(f"{issue_ref}: Org Issue Field {fname!r} missing from organization.issueFields")
                continue
            if fmeta["dataType"] == "SINGLE_SELECT":
                norm = normalize_option_name(raw_val, fmeta["option_names"])
                if not norm:
                    unmapped_errors.append(
                        f"{issue_ref}: legacy {fname}={raw_val!r} did not match any Org Issue Field option"
                    )
                    continue
            else:
                norm = raw_val
            if fname not in existing_org_vals:
                issue_updates[fname] = (
                    norm,
                    "Migrated from legacy Project #2 field by sync_project_cms.py",
                )

        if issue_updates:
            set_issue_fields_batch(client, content["id"], issue_ref, issue_updates, catalog)
            if not client.dry_run:
                print(f"[OK] migrated legacy fields on {issue_ref}: {list(issue_updates.keys())}")

    if unmapped_errors:
        sys.stderr.write("[FAIL] Fail-closed migration aborted — unmapped legacy Project field values:\n")
        for err in unmapped_errors:
            sys.stderr.write(f"  - {err}\n")
        if prune:
            sys.stderr.write(
                "[FAIL] Refusing to call deleteProjectV2Field (--prune-migrated-project-fields blocked).\n"
            )
        return False

    if prune:
        del_mut = """
        mutation($input: DeleteProjectV2FieldInput!) {
          deleteProjectV2Field(input: $input) {
            projectV2Field { ... on ProjectV2FieldCommon { id name } }
          }
        }
        """
        for lf in legacy_fields:
            client.graphql_mutate(
                f"deleteProjectV2Field({lf['name']}={lf['id']})",
                del_mut,
                {"input": {"fieldId": lf["id"]}},
            )
            if not client.dry_run:
                print(f"[OK] retired legacy Project-scoped field: {lf['name']} ({lf['id']})")
    return True


def _audit_pinned_fields(schema: dict, org_node: dict) -> list[str]:
    desired_by_type: dict[str, set[str]] = {
        str(it["name"]): set() for it in (schema.get("issue_types") or [])
    }
    for fspec in schema.get("issue_fields") or []:
        fname = str(fspec["name"])
        for it_name in fspec.get("pinned_issue_types") or []:
            desired_by_type.setdefault(str(it_name), set()).add(fname)

    live_by_type: dict[str, set[str]] = {}
    for lt in ((org_node.get("issueTypes") or {}).get("nodes")) or []:
        if not isinstance(lt, dict) or not lt.get("name"):
            continue
        live_by_type[str(lt["name"])] = {
            str(pf["name"])
            for pf in (lt.get("pinnedFields") or [])
            if isinstance(pf, dict) and pf.get("name")
        }

    drift: list[str] = []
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
            drift.append(f"  - {it_name}: {'; '.join(parts)}")
    return drift


def apply_schema(
    client: GitHubClient,
    schema: dict,
    org_node: dict,
    *,
    allow_option_delete: bool = False,
) -> bool:
    """Idempotently reconcile Project #2 metadata, public visibility, repo links, Status field, Org Issue Field attachments, and 7 views."""
    org = str(schema["org"])
    proj = org_node["projectV2"]
    proj_id = proj["id"]
    catalog = build_org_issue_field_catalog(org_node)

    # 1. Reconcile Project title, shortDescription, public visibility, and dynamically-rendered README
    want_title = str(schema["title"])
    want_desc = str(schema["short_description"])
    want_public = bool(schema["public"])
    want_readme = render_project_readme(schema)

    meta_diff = (
        (proj.get("title") or "") != want_title
        or (proj.get("shortDescription") or "") != want_desc
        or bool(proj.get("public")) != want_public
        or ((proj.get("readme") or "").strip() + "\n") != want_readme
    )
    if meta_diff:
        mut = """
        mutation($input: UpdateProjectV2Input!) {
          updateProjectV2(input: $input) {
            projectV2 { id title public }
          }
        }
        """
        client.graphql_mutate(
            f"updateProjectV2(title={want_title!r}, public={want_public})",
            mut,
            {
                "input": {
                    "projectId": proj_id,
                    "title": want_title,
                    "shortDescription": want_desc,
                    "readme": want_readme,
                    "public": want_public,
                }
            },
        )
        if not client.dry_run:
            print(f"[OK] Project #{schema['project_number']} metadata, README & visibility synced.")
    else:
        print(f"[OK] Project #{schema['project_number']} metadata, README & visibility unchanged.")

    # 2. Link all 16 editable repos from _workspace.py
    linked_names = {
        str(r["name"])
        for r in ((proj.get("repositories") or {}).get("nodes") or [])
        if isinstance(r, dict) and r.get("name")
    }
    needed_repos = [spec.name for spec in editable_repo_specs() if spec.name not in linked_names]
    if needed_repos:
        # Resolve repo node IDs via a single org query
        repo_q = """
        query($org: String!) {
          organization(login: $org) {
            repositories(first: 50) { nodes { id name } }
          }
        }
        """
        rdata = client.graphql_query(repo_q, {"org": org})
        repo_id_by_name = {
            str(r["name"]): r["id"]
            for r in (((rdata.get("organization") or {}).get("repositories") or {}).get("nodes") or [])
            if isinstance(r, dict) and r.get("name") and r.get("id")
        }
        link_mut = """
        mutation($input: LinkProjectV2ToRepositoryInput!) {
          linkProjectV2ToRepository(input: $input) { repository { name } }
        }
        """
        for rname in needed_repos:
            rid = repo_id_by_name.get(rname)
            if not rid:
                print(f"[WARN] Could not resolve repository node ID for {org}/{rname}; skipping link.")
                continue
            client.graphql_mutate(
                f"linkProjectV2ToRepository({rname})",
                link_mut,
                {"input": {"projectId": proj_id, "repositoryId": rid}},
            )
            if not client.dry_run:
                print(f"[OK] linked repository: {rname}")
    else:
        print(f"[OK] All {len(editable_repo_specs())} editable repositories already linked.")

    # 3. Reconcile Project-scoped custom fields (Status only) with in-use option deletion guard
    live_fields_list = [f for f in ((proj.get("fields") or {}).get("nodes") or []) if isinstance(f, dict)]
    live_proj_fields_by_name = {
        str(f["name"]): f for f in live_fields_list if f.get("name") and not bool(f.get("isIssueField"))
    }
    in_use_project_option_ids: dict[tuple[str, str], int] = {}
    for item in proj.get("items_list") or []:
        for fv in ((item.get("fieldValues") or {}).get("nodes") or []):
            if not isinstance(fv, dict) or fv.get("__typename") != "ProjectV2ItemFieldSingleSelectValue":
                continue
            fname = ((fv.get("field") or {}).get("name") or "").strip()
            oid = (fv.get("optionId") or "").strip()
            if fname and oid:
                key = (fname, oid)
                in_use_project_option_ids[key] = in_use_project_option_ids.get(key, 0) + 1

    for fspec in schema.get("fields") or []:
        fname = str(fspec["name"])
        dtype = str(fspec["data_type"])
        existing = live_proj_fields_by_name.get(fname)
        want_opts = fspec.get("options") or []
        if existing and dtype == "SINGLE_SELECT":
            live_opts = existing.get("options") or []
            live_by_name = {str(o["name"]): o for o in live_opts if isinstance(o, dict) and o.get("name")}
            want_names = {str(o["name"]) for o in want_opts}

            blocked_drops: list[str] = []
            for lo in live_opts:
                lname = str(lo.get("name") or "")
                loid = str(lo.get("id") or "")
                if lname not in want_names:
                    used = in_use_project_option_ids.get((fname, loid), 0)
                    if used > 0 and not allow_option_delete:
                        blocked_drops.append(f"{lname!r} (id={loid}, in_use={used})")
            if blocked_drops:
                sys.stderr.write(
                    f"[FAIL] refusing to drop in-use option(s) on Project field {fname!r}: "
                    f"{', '.join(blocked_drops)}. Pass --allow-option-delete to override.\n"
                )
                return False

            live_sig = [
                (str(o.get("name") or ""), str(o.get("color") or ""), str(o.get("description") or ""))
                for o in live_opts
            ]
            want_sig = [
                (str(o["name"]), str(o["color"]), str(o.get("description") or ""))
                for o in want_opts
            ]
            if live_sig == want_sig:
                print(f"[OK] Project field unchanged: {fname}")
                continue

            opt_inputs = []
            for o in want_opts:
                entry = {
                    "name": str(o["name"]),
                    "color": str(o["color"]),
                    "description": str(o.get("description") or ""),
                }
                if str(o["name"]) in live_by_name and live_by_name[str(o["name"])].get("id"):
                    entry["id"] = live_by_name[str(o["name"])]["id"]
                opt_inputs.append(entry)

            upd_mut = """
            mutation($input: UpdateProjectV2FieldInput!) {
              updateProjectV2Field(input: $input) {
                projectV2Field {
                  ... on ProjectV2SingleSelectField { id name options { id name color } }
                }
              }
            }
            """
            client.graphql_mutate(
                f"updateProjectV2Field({fname})",
                upd_mut,
                {
                    "input": {
                        "fieldId": existing["id"],
                        "name": fname,
                        "singleSelectOptions": opt_inputs,
                    }
                },
            )
            if not client.dry_run:
                print(f"[OK] Project field updated: {fname}")

    # 4. Attach missing native Org Issue Fields to Project #2 via createProjectV2IssueField
    attached_issue_field_names = {
        str(f["name"]) for f in live_fields_list if f.get("name") and bool(f.get("isIssueField"))
    }
    legacy_project_field_names = {
        str(f["name"]) for f in live_fields_list if f.get("name") and not bool(f.get("isIssueField"))
    }
    attach_mut = """
    mutation($input: CreateProjectV2IssueFieldInput!) {
      createProjectV2IssueField(input: $input) {
        projectV2Field {
          ... on ProjectV2FieldCommon { id name dataType }
        }
      }
    }
    """
    for fspec in schema.get("issue_fields") or []:
        fname = str(fspec["name"])
        if fname in attached_issue_field_names:
            continue
        if fname in legacy_project_field_names:
            print(
                f"[INFO] Skipping Org Issue Field attachment for {fname!r} while legacy Project-scoped "
                "field with the same name still exists (run --migrate-project-fields --prune-migrated-project-fields)."
            )
            continue
        org_fmeta = catalog.get(fname)
        if not org_fmeta:
            print(
                f"[INFO] Org Issue Field {fname!r} not found in organization.issueFields "
                "(run sync_github_org.py --sync-org-planning locally first)."
            )
            continue
        try:
            res = client.graphql_mutate(
                f"createProjectV2IssueField({fname}={org_fmeta['id']})",
                attach_mut,
                {"input": {"projectId": proj_id, "issueFieldId": org_fmeta["id"]}},
            )
            new_field = (res.get("createProjectV2IssueField") or {}).get("projectV2Field")
            if isinstance(new_field, dict) and new_field.get("id"):
                new_field["isIssueField"] = True
                live_fields_list.append(new_field)
            if not client.dry_run:
                print(f"[OK] attached Org Issue Field to Project #{schema['project_number']}: {fname}")
        except RuntimeError as exc:
            print(f"[INFO] Could not attach Org Issue Field {fname!r} via API ({exc}); toggle on in Project UI.")

    # Build lookup of Project #2 field IDs for view visibleFieldIds (strictly resolving 'Type' -> ISSUE_TYPE)
    proj_field_id_by_name: dict[str, str] = {}
    for f in live_fields_list:
        if not f.get("id") or not f.get("name"):
            continue
        if str(f["name"]) == "Type":
            if str(f.get("dataType") or "") == "ISSUE_TYPE":
                proj_field_id_by_name["Type"] = f["id"]
            continue
        # Prefer attached Org Issue Field over legacy Project field if both existed
        if bool(f.get("isIssueField")) or str(f["name"]) not in proj_field_id_by_name:
            proj_field_id_by_name[str(f["name"])] = f["id"]

    # 5. Reconcile all 7 curated views (strict no-op diffing)
    live_views = [v for v in ((proj.get("views") or {}).get("nodes") or []) if isinstance(v, dict)]
    views_by_name = {str(v["name"]): v for v in live_views if v.get("name")}

    create_view_mut = """
    mutation($input: CreateProjectV2ViewInput!) {
      createProjectV2View(input: $input) {
        projectV2View { id name layout filter }
      }
    }
    """
    update_view_mut = """
    mutation($input: UpdateProjectV2ViewInput!) {
      updateProjectV2View(input: $input) {
        projectV2View { id name layout filter }
      }
    }
    """

    for vspec in schema.get("views") or []:
        vname = str(vspec["name"])
        rename_from = vspec.get("rename_from")
        layout = str(vspec["layout"])
        flt = str(vspec.get("filter") or "")
        want_cols = list(vspec.get("visible_fields") or [])

        visible_ids: list[str] = []
        visible_names: set[str] = set()
        omitted_cols: list[str] = []
        for col in want_cols:
            fid = proj_field_id_by_name.get(col)
            if fid:
                visible_ids.append(fid)
                visible_names.add(col)
            else:
                omitted_cols.append(col)
        if omitted_cols:
            print(
                f"[INFO] View {vname!r}: omitting unattached/hidden column(s) {omitted_cols} "
                "(re-run --apply-schema after toggling built-in Type visible in Project UI)."
            )

        existing = views_by_name.get(vname)
        if not existing and rename_from and rename_from in views_by_name:
            existing = views_by_name[rename_from]

        if not existing:
            res = client.graphql_mutate(
                f"createProjectV2View({vname}, layout={layout})",
                create_view_mut,
                {"input": {"projectId": proj_id, "name": vname, "layout": layout}},
            )
            created_view = (res.get("createProjectV2View") or {}).get("projectV2View") or {}
            vid = created_view.get("id")
            if vid or client.dry_run:
                upd_input: dict = {
                    "viewId": vid or f"<new:{vname}>",
                    "name": vname,
                    "layout": layout,
                    "filter": flt,
                }
                if visible_ids and layout != "ROADMAP_LAYOUT":
                    upd_input["configuration"] = {"visibleFieldIds": visible_ids}
                client.graphql_mutate(
                    f"updateProjectV2View({vname}: filter+columns)",
                    update_view_mut,
                    {"input": upd_input},
                )
            if not client.dry_run:
                print(f"[OK] created view: {vname} ({layout})")
        else:
            cur_name = str(existing.get("name") or "")
            cur_layout = str(existing.get("layout") or "")
            cur_filter = str(existing.get("filter") or "")
            cur_vis_names = {
                str(n["name"])
                for n in ((existing.get("visibleFields") or {}).get("nodes") or [])
                if isinstance(n, dict) and n.get("name")
            }
            # GitHub's view.visibleFields connection returns fields in field-creation order and maps
            # PVTSSF_* IDs to PVTF_* under ProjectV2FieldCommon, so compare by field-name set.
            cols_diff = bool(visible_names) and layout != "ROADMAP_LAYOUT" and cur_vis_names != visible_names
            if cur_name == vname and cur_layout == layout and cur_filter == flt and not cols_diff:
                print(f"[OK] view unchanged: {vname}")
                continue
            upd_input = {
                "viewId": existing["id"],
                "name": vname,
                "layout": layout,
                "filter": flt,
            }
            if visible_ids and layout != "ROADMAP_LAYOUT":
                upd_input["configuration"] = {"visibleFieldIds": visible_ids}
            client.graphql_mutate(
                f"updateProjectV2View({cur_name}->{vname})",
                update_view_mut,
                {"input": upd_input},
            )
            if not client.dry_run:
                print(f"[OK] updated view: {vname}")

    # 6. Audit read-only Org Issue Field pinning drift
    drift = _audit_pinned_fields(schema, org_node)
    if drift:
        print(
            f"[INFO] Org Issue Field -> Issue Type pinning drift (apply once at "
            f"https://github.com/organizations/{org}/settings/issue-fields):"
        )
        for line in drift:
            print(line)
    else:
        print("[OK] All Org Issue Field pins match project_cms_schema.json.")
    return True


def fetch_repo_issues_and_prs(
    client: GitHubClient,
    org: str,
    repo_name: str,
    *,
    closed_since_iso: str | None,
) -> tuple[list[dict], list[dict]]:
    """Paginate open issues, bounded closed issues, and open PRs for one repository (zero disk checkouts)."""
    issues_q = """
    query($org: String!, $repo: String!, $states: [IssueState!], $since: DateTime, $after: String) {
      repository(owner: $org, name: $repo) {
        issues(first: 50, states: $states, filterBy: { since: $since }, after: $after) {
          pageInfo { hasNextPage endCursor }
          nodes {
            id
            number
            title
            body
            state
            stateReason
            closedAt
            repository { name }
            issueType { id name }
            labels(first: 25) { nodes { name } }
            blockedBy(first: 20) {
              totalCount
              nodes { state number repository { name } }
            }
            issueFieldValues(first: 25) {
              nodes {
                __typename
                ... on IssueFieldSingleSelectValue {
                  optionId
                  name
                  field { ... on IssueFieldSingleSelect { id name } }
                }
                ... on IssueFieldTextValue {
                  value
                  field { ... on IssueFieldText { id name } }
                }
                ... on IssueFieldDateValue {
                  value
                  field { ... on IssueFieldDate { id name } }
                }
              }
            }
          }
        }
      }
    }
    """
    issues_out: list[dict] = []
    seen_ids: set[str] = set()

    # 1. Open issues (unbounded)
    cursor: str | None = None
    while True:
        data = client.graphql_query(
            issues_q,
            {"org": org, "repo": repo_name, "states": ["OPEN"], "since": None, "after": cursor},
        )
        conn = ((data.get("repository") or {}).get("issues")) or {}
        for node in conn.get("nodes") or []:
            if isinstance(node, dict) and node.get("id") and node["id"] not in seen_ids:
                seen_ids.add(node["id"])
                issues_out.append(node)
        pinfo = conn.get("pageInfo") or {}
        if not pinfo.get("hasNextPage") or not pinfo.get("endCursor"):
            break
        cursor = pinfo["endCursor"]

    # 2. Closed issues (bounded by closed_since_iso unless --backfill-all-closed passes None)
    cursor = None
    while True:
        data = client.graphql_query(
            issues_q,
            {"org": org, "repo": repo_name, "states": ["CLOSED"], "since": closed_since_iso, "after": cursor},
        )
        conn = ((data.get("repository") or {}).get("issues")) or {}
        for node in conn.get("nodes") or []:
            if isinstance(node, dict) and node.get("id") and node["id"] not in seen_ids:
                seen_ids.add(node["id"])
                issues_out.append(node)
        pinfo = conn.get("pageInfo") or {}
        if not pinfo.get("hasNextPage") or not pinfo.get("endCursor"):
            break
        cursor = pinfo["endCursor"]

    # 3. Open PRs (for linked-PR auto-advance and orphan PR ingestion)
    prs_q = """
    query($org: String!, $repo: String!, $after: String) {
      repository(owner: $org, name: $repo) {
        pullRequests(first: 50, states: [OPEN], after: $after) {
          pageInfo { hasNextPage endCursor }
          nodes {
            id
            number
            title
            state
            isDraft
            merged
            repository { name }
            closingIssuesReferences(first: 20) {
              nodes { id number repository { name } }
            }
          }
        }
      }
    }
    """
    prs_out: list[dict] = []
    cursor = None
    while True:
        data = client.graphql_query(prs_q, {"org": org, "repo": repo_name, "after": cursor})
        conn = ((data.get("repository") or {}).get("pullRequests")) or {}
        prs_out.extend(n for n in (conn.get("nodes") or []) if isinstance(n, dict) and n.get("id"))
        pinfo = conn.get("pageInfo") or {}
        if not pinfo.get("hasNextPage") or not pinfo.get("endCursor"):
            break
        cursor = pinfo["endCursor"]

    return issues_out, prs_out


def _infer_label_fields(labels: list[str]) -> dict[str, str]:
    """Derive deterministic Org Issue Field overrides from explicit GitHub labels."""
    low = {str(lbl).strip().lower() for lbl in (labels or [])}
    out: dict[str, str] = {}
    if "priority:critical" in low:
        out["Priority"] = "P0 Critical"
    elif "priority:high" in low:
        out["Priority"] = "P1 High"

    has_omega = "channel:omega" in low
    has_piers = "channel:piers" in low
    has_repo = "channel:repo" in low
    if has_omega and has_piers:
        out["Channel"] = "omega + piers"
    elif has_piers:
        out["Channel"] = "piers (Kodi 22)"
    elif has_omega:
        out["Channel"] = "omega (Kodi 21)"
    elif has_repo:
        out["Channel"] = "repo (Universal)"
    return out


def _append_step_summary(lines: list[str]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not summary_path or not lines:
        return
    try:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError:
        pass


def sync_items(
    client: GitHubClient,
    schema: dict,
    org_node: dict,
    *,
    backfill_all_closed: bool = False,
    force_fields: bool = False,
    now_utc: datetime.datetime | None = None,
) -> dict:
    """Ingest, type-backfill, status-sync, and Org-Issue-Field-sync all issues and orphan PRs across all 16 editable repos."""
    org = str(schema["org"])
    proj = org_node["projectV2"]
    proj_id = proj["id"]
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    today_str = now.strftime("%Y-%m-%d")
    closed_since_iso = None if backfill_all_closed else (now - datetime.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

    catalog = build_org_issue_field_catalog(org_node)
    option_names_by_field = {fname: meta["option_names"] for fname, meta in catalog.items() if meta["option_names"]}
    issue_type_id_by_name = {
        str(it["name"]): it["id"]
        for it in ((org_node.get("issueTypes") or {}).get("nodes") or [])
        if isinstance(it, dict) and it.get("name") and it.get("id")
    }

    # Locate Project Status field & option IDs
    status_field = next(
        (
            f
            for f in ((proj.get("fields") or {}).get("nodes") or [])
            if isinstance(f, dict) and f.get("name") == "Status" and not bool(f.get("isIssueField"))
        ),
        None,
    )
    if not status_field:
        raise RuntimeError("Project #2 is missing required Project-scoped 'Status' field.")
    status_field_id = status_field["id"]
    status_opt_id = {
        str(o["name"]): o["id"]
        for o in (status_field.get("options") or [])
        if isinstance(o, dict) and o.get("name") and o.get("id")
    }

    # Index existing Project #2 items by content node ID
    existing_item_by_content_id: dict[str, dict] = {}
    for item in proj.get("items_list") or []:
        cid = ((item.get("content") or {}).get("id")) or ""
        if cid:
            existing_item_by_content_id[cid] = item

    # Fetch issues and PRs across all 16 editable repos (purely via GitHub API — zero disk checkouts)
    all_issues_by_id: dict[str, dict] = {}
    all_open_prs: list[dict] = []
    for spec in editable_repo_specs():
        repo_issues, repo_prs = fetch_repo_issues_and_prs(
            client, org, spec.name, closed_since_iso=closed_since_iso
        )
        for iss in repo_issues:
            all_issues_by_id[iss["id"]] = iss
        all_open_prs.extend(repo_prs)

    # Also include existing Project #2 issue items (even if closed > 30 days ago)
    for cid, item in existing_item_by_content_id.items():
        content = item.get("content") or {}
        if content.get("__typename") == "Issue" and cid not in all_issues_by_id:
            all_issues_by_id[cid] = content

    # Map linked open PRs to issues; collect orphan PRs (no closingIssuesReferences)
    issue_to_open_prs: dict[str, list[dict]] = {}
    orphan_prs: list[dict] = []
    for pr in all_open_prs:
        refs = ((pr.get("closingIssuesReferences") or {}).get("nodes")) or []
        linked_ids = [r["id"] for r in refs if isinstance(r, dict) and r.get("id")]
        if linked_ids:
            for iid in linked_ids:
                issue_to_open_prs.setdefault(iid, []).append(pr)
        else:
            orphan_prs.append(pr)

    add_item_mut = """
    mutation($input: AddProjectV2ItemByIdInput!) {
      addProjectV2ItemById(input: $input) { item { id } }
    }
    """
    set_status_mut = """
    mutation($input: UpdateProjectV2ItemFieldValueInput!) {
      updateProjectV2ItemFieldValue(input: $input) { projectV2Item { id } }
    }
    """
    archive_mut = """
    mutation($input: ArchiveProjectV2ItemInput!) {
      archiveProjectV2Item(input: $input) { item { id } }
    }
    """
    unarchive_mut = """
    mutation($input: UnarchiveProjectV2ItemInput!) {
      unarchiveProjectV2Item(input: $input) { item { id } }
    }
    """
    set_type_mut = """
    mutation($input: UpdateIssueIssueTypeInput!) {
      updateIssueIssueType(input: $input) { issue { id issueType { name } } }
    }
    """

    untyped_open_warnings: list[str] = []
    repo_defaults = schema.get("repo_defaults") or {}

    def _set_project_status(item_id: str, ref: str, current_status: str | None, target_status: str) -> str:
        if current_status == target_status:
            return target_status
        opt_id = status_opt_id.get(target_status)
        if not opt_id:
            return current_status or target_status
        client.graphql_mutate(
            f"updateProjectV2ItemFieldValue({ref}: Status={target_status!r})",
            set_status_mut,
            {
                "input": {
                    "projectId": proj_id,
                    "itemId": item_id,
                    "fieldId": status_field_id,
                    "value": {"singleSelectOptionId": opt_id},
                }
            },
        )
        return target_status

    # --- Process Issues ---
    for issue_id, issue in sorted(
        all_issues_by_id.items(),
        key=lambda kv: (((kv[1].get("repository") or {}).get("name") or ""), int(kv[1].get("number") or 0)),
    ):
        repo_name = str(((issue.get("repository") or {}).get("name")) or "")
        number = int(issue.get("number") or 0)
        issue_ref = f"{repo_name}#{number}"
        state = str(issue.get("state") or "OPEN").upper()
        state_reason = str(issue.get("stateReason") or "").upper()
        title = str(issue.get("title") or "")
        body = str(issue.get("body") or "")
        labels = [
            str(n["name"])
            for n in ((issue.get("labels") or {}).get("nodes") or [])
            if isinstance(n, dict) and n.get("name")
        ]

        # 1. Native issueType backfill (never overwrite an existing issueType)
        existing_type = ((issue.get("issueType") or {}).get("name")) or None
        effective_type = existing_type
        if not existing_type:
            inferred = infer_issue_type(labels, title, schema)
            if inferred:
                effective_type = inferred
                type_node_id = issue_type_id_by_name.get(inferred)
                updated_type = False
                if type_node_id:
                    try:
                        client.graphql_mutate(
                            f"updateIssueIssueType({issue_ref} -> {inferred})",
                            set_type_mut,
                            {"input": {"issueId": issue_id, "issueTypeId": type_node_id}},
                        )
                        updated_type = True
                    except RuntimeError as exc:
                        print(f"[INFO] GraphQL updateIssueIssueType failed on {issue_ref} ({exc}); trying REST PATCH")
                if not updated_type:
                    client.rest_mutate(
                        f"PATCH repos/{org}/{repo_name}/issues/{number} (type={inferred})",
                        "PATCH",
                        f"repos/{org}/{repo_name}/issues/{number}",
                        {"type": inferred},
                    )
            elif state == "OPEN":
                msg = f"[WARN] Open issue {issue_ref} ({title!r}) still has issueType=null (no matching label or [Tag] prefix)."
                print(msg)
                untyped_open_warnings.append(msg)

        # 2. Ensure item is on Project #2 (skip creating brand-new items for already-closed NOT_PLANNED issues)
        existing_item = existing_item_by_content_id.get(issue_id)
        if not existing_item and state == "CLOSED" and state_reason == "NOT_PLANNED":
            continue

        is_new_item = existing_item is None
        if existing_item:
            item_id = existing_item["id"]
            is_archived = bool(existing_item.get("isArchived"))
            proj_vals, _ = extract_project_item_field_values(existing_item)
            cur_status: str | None = proj_vals.get("Status")
        else:
            res = client.graphql_mutate(
                f"addProjectV2ItemById({issue_ref})",
                add_item_mut,
                {"input": {"projectId": proj_id, "contentId": issue_id}},
            )
            item_id = ((res.get("addProjectV2ItemById") or {}).get("item") or {}).get("id") or f"<new:{issue_ref}>"
            is_archived = False
            cur_status = None

        # 3. Compute blockedBy & linked-PR signals
        blocked_conn = issue.get("blockedBy") or {}
        blocked_total = int(blocked_conn.get("totalCount") or 0)
        blocked_nodes = [n for n in (blocked_conn.get("nodes") or []) if isinstance(n, dict)]
        open_blockers = [n for n in blocked_nodes if str(n.get("state") or "").upper() == "OPEN"]
        if blocked_total == 0 and blocked_nodes:
            blocked_total = len(blocked_nodes)

        linked_prs = issue_to_open_prs.get(issue_id) or []
        has_ready_pr = any(not bool(p.get("isDraft")) for p in linked_prs)
        has_draft_pr = any(bool(p.get("isDraft")) for p in linked_prs)

        # 4. Compute & apply target Project Status / archive state
        final_status = cur_status
        if state == "CLOSED":
            if state_reason == "NOT_PLANNED":
                if not is_archived:
                    client.graphql_mutate(
                        f"archiveProjectV2Item({issue_ref}: NOT_PLANNED)",
                        archive_mut,
                        {"input": {"projectId": proj_id, "itemId": item_id}},
                    )
            else:
                # COMPLETED (or legacy closed with null stateReason) -> Done
                final_status = _set_project_status(item_id, issue_ref, cur_status, "Done")
        else:
            # OPEN issue
            if is_archived:
                client.graphql_mutate(
                    f"unarchiveProjectV2Item({issue_ref}: reopened)",
                    unarchive_mut,
                    {"input": {"projectId": proj_id, "itemId": item_id}},
                )
                is_archived = False

            was_reopened = (existing_item is not None) and (
                bool(existing_item.get("isArchived")) or cur_status == "Done"
            )
            if was_reopened:
                if open_blockers:
                    target_status = "Blocked"
                elif has_ready_pr:
                    target_status = "In Review / QA"
                elif has_draft_pr:
                    target_status = "In Progress"
                else:
                    target_status = "Todo"
                final_status = _set_project_status(item_id, issue_ref, cur_status, target_status)
            elif open_blockers:
                if cur_status in (None, "Backlog", "Todo", "In Progress"):
                    final_status = _set_project_status(item_id, issue_ref, cur_status, "Blocked")
            elif cur_status == "Blocked" and blocked_total > 0 and not open_blockers:
                # All native blockedBy dependencies are now CLOSED -> auto-unblock
                if has_ready_pr:
                    target_status = "In Review / QA"
                elif has_draft_pr:
                    target_status = "In Progress"
                else:
                    target_status = "Todo"
                final_status = _set_project_status(item_id, issue_ref, cur_status, target_status)
            elif has_ready_pr and cur_status in (None, "Backlog", "Todo", "In Progress"):
                final_status = _set_project_status(item_id, issue_ref, cur_status, "In Review / QA")
            elif has_draft_pr and cur_status in (None, "Backlog", "Todo"):
                final_status = _set_project_status(item_id, issue_ref, cur_status, "In Progress")
            elif is_new_item or cur_status is None:
                final_status = _set_project_status(item_id, issue_ref, cur_status, "Backlog")

        # 5. Populate blank Org Issue Fields atomically via setIssueFieldValue
        # Precedence: labels -> Issue Form body (ignoring Graduation Target) -> Concern title/default -> repo_defaults
        existing_org_vals = extract_issue_field_values(issue)
        desired_fields: dict[str, tuple[str, str]] = {}

        def _propose(fname: str, val: str | None, source: str) -> None:
            if not val or fname not in catalog:
                return
            if fname in desired_fields:
                return
            if not force_fields and fname in existing_org_vals:
                return
            if existing_org_vals.get(fname) == val:
                return
            desired_fields[fname] = (val, f"Auto-populated by sync_project_cms.py ({source})")

        # (a) Explicit labels
        for fname, val in _infer_label_fields(labels).items():
            _propose(fname, val, "labels")

        # (b) Deterministic Issue Form body parser (explicitly ignores Graduation Target)
        for fname, val in parse_issue_form_body(body, option_names_by_field).items():
            _propose(fname, val, "issue form body")

        # (c) Concern title C-\d+ extraction & explicit Release Stage default ('Not Started')
        if effective_type == "Concern":
            cid_val = extract_concern_ids(title)
            if cid_val:
                _propose("Concern ID", cid_val, "concern title")
            _propose("Release Stage", "Not Started", "concern default")

        # (d) Repo defaults (Component, Channel, plus Environment for Bug/Concern/Performance)
        rdef = repo_defaults.get(repo_name) or {}
        _propose("Component", rdef.get("Component"), f"repo_defaults:{repo_name}")
        _propose("Channel", rdef.get("Channel"), f"repo_defaults:{repo_name}")
        if effective_type in ENVIRONMENT_ISSUE_TYPES:
            _propose("Environment", rdef.get("Environment"), f"repo_defaults:{repo_name}")

        # (e) Auto-stamp Start date (In Progress) and Target date (Done) when blank
        if final_status == "In Progress" and "Start date" not in existing_org_vals:
            _propose("Start date", today_str, "auto Start date on In Progress")
        if final_status == "Done" and "Target date" not in existing_org_vals:
            closed_at = str(issue.get("closedAt") or "")
            done_date = closed_at[:10] if len(closed_at) >= 10 and closed_at[4] == "-" else today_str
            _propose("Target date", done_date, "auto Target date on Done")

        if desired_fields:
            set_issue_fields_batch(client, issue_id, issue_ref, desired_fields, catalog)

    # --- Process Orphan PRs (no closingIssuesReferences; keep only Project Status) ---
    for pr in orphan_prs:
        pr_id = pr["id"]
        repo_name = str(((pr.get("repository") or {}).get("name")) or "")
        pr_ref = f"{repo_name}!{pr.get('number')}"
        is_draft = bool(pr.get("isDraft"))
        existing_item = existing_item_by_content_id.get(pr_id)
        if existing_item:
            item_id = existing_item["id"]
            proj_vals, _ = extract_project_item_field_values(existing_item)
            cur_status = proj_vals.get("Status")
        else:
            res = client.graphql_mutate(
                f"addProjectV2ItemById({pr_ref})",
                add_item_mut,
                {"input": {"projectId": proj_id, "contentId": pr_id}},
            )
            item_id = ((res.get("addProjectV2ItemById") or {}).get("item") or {}).get("id") or f"<new:{pr_ref}>"
            cur_status = None

        if cur_status is None:
            _set_project_status(item_id, pr_ref, cur_status, "In Progress" if is_draft else "In Review / QA")

    if untyped_open_warnings:
        _append_step_summary([
            "",
            "### Untyped Open Issues (`issueType == null`)",
            "",
            *[f"- {w}" for w in untyped_open_warnings],
        ])

    return {
        "issues_processed": len(all_issues_by_id),
        "orphan_prs_processed": len(orphan_prs),
        "untyped_open_warnings": untyped_open_warnings,
    }


def _parse_iso_utc(raw: str | None) -> datetime.datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def find_stale_blocked_items(
    items: list[dict],
    *,
    now_utc: datetime.datetime | None = None,
    stale_days: int = 7,
) -> list[dict]:
    """Identify open items in Status='Blocked' for > stale_days along with their open blockedBy repo#N refs."""
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    cutoff = datetime.timedelta(days=stale_days)
    stale: list[dict] = []

    for item in items:
        if bool(item.get("isArchived")):
            continue
        content = item.get("content") or {}
        if content.get("__typename") != "Issue":
            continue
        if str(content.get("state") or "").upper() != "OPEN":
            continue
        proj_vals, updated_map = extract_project_item_field_values(item)
        if proj_vals.get("Status") != "Blocked":
            continue
        blocked_since = _parse_iso_utc(updated_map.get("Status")) or _parse_iso_utc(item.get("updatedAt"))
        if not blocked_since:
            continue
        age = now - blocked_since
        if age <= cutoff:
            continue
        repo_name = str(((content.get("repository") or {}).get("name")) or "?")
        issue_ref = f"{repo_name}#{content.get('number')}"
        open_blocker_refs = [
            f"{((b.get('repository') or {}).get('name') or '?')}#{b.get('number')}"
            for b in (((content.get("blockedBy") or {}).get("nodes")) or [])
            if isinstance(b, dict) and str(b.get("state") or "").upper() == "OPEN"
        ]
        stale.append({
            "ref": issue_ref,
            "title": str(content.get("title") or ""),
            "days": int(age.total_seconds() // 86400),
            "open_blockers": open_blocker_refs,
        })
    return stale


def post_status_update(
    client: GitHubClient,
    schema: dict,
    org_node: dict,
    *,
    cadence: str = "auto",
    ci_fetcher=None,
    now_utc: datetime.datetime | None = None,
) -> dict:
    """Compute ecosystem health and post a native ProjectV2 Status Update (gated by cadence/transition)."""
    proj = org_node["projectV2"]
    proj_id = proj["id"]
    now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    today_str = now.strftime("%Y-%m-%d")
    items = proj.get("items_list") or []

    # Live CI check across editable repos (requires zero sibling checkouts on disk)
    if ci_fetcher is None:
        import kanso_dashboard  # lazy import avoids verify_kanso_ecosystem <-> kanso_dashboard cycle

        fetcher = kanso_dashboard.fetch_latest_ci_run
    else:
        fetcher = ci_fetcher
    ci_failures: list[str] = []
    for spec in editable_repo_specs():
        if spec.kind == "org":
            continue
        ci = fetcher(spec.name)
        if isinstance(ci, dict) and ci.get("conclusion") == "failure":
            ci_failures.append(spec.name)

    open_p0: list[str] = []
    status_counts: dict[str, int] = {}
    for item in items:
        if bool(item.get("isArchived")):
            continue
        content = item.get("content") or {}
        proj_vals, _ = extract_project_item_field_values(item)
        st = proj_vals.get("Status") or "Unassigned"
        status_counts[st] = status_counts.get(st, 0) + 1
        if content.get("__typename") == "Issue" and str(content.get("state") or "").upper() == "OPEN":
            org_vals = extract_issue_field_values(content)
            if org_vals.get("Priority") == "P0 Critical":
                repo_name = str(((content.get("repository") or {}).get("name")) or "?")
                open_p0.append(f"{repo_name}#{content.get('number')}")

    stale_blocked = find_stale_blocked_items(items, now_utc=now, stale_days=7)

    if ci_failures:
        health = "OFF_TRACK"
    elif stale_blocked or open_p0:
        health = "AT_RISK"
    else:
        health = "ON_TRACK"

    latest_nodes = ((proj.get("statusUpdates") or {}).get("nodes")) or []
    latest = latest_nodes[0] if latest_nodes else None
    should_post = cadence == "always"
    reason = "forced (--status-cadence always)"
    if not should_post:
        if latest is None:
            should_post = True
            reason = "initial status update"
        elif str(latest.get("status") or "") != health:
            should_post = True
            reason = f"health transition ({latest.get('status')} -> {health})"
        else:
            last_dt = _parse_iso_utc(latest.get("createdAt"))
            if last_dt is None or (now - last_dt) >= datetime.timedelta(days=7):
                should_post = True
                reason = "weekly cadence (>= 7 days)"
            else:
                reason = f"skipped (< 7 days since last {health} update)"

    if not should_post:
        print(f"[OK] Project Status Update {reason} (0 mutations).")
        return {"posted": False, "status": health, "reason": reason, "stale_blocked": stale_blocked}

    lines = [
        f"### Kanso-Project Ecosystem Health — `{health}` ({today_str})",
        "",
        f"- **Trigger:** {reason}",
        f"- **Tracked Board Items:** `{sum(status_counts.values())}` active "
        f"(`Backlog={status_counts.get('Backlog', 0)}`, `Todo={status_counts.get('Todo', 0)}`, "
        f"`In Progress={status_counts.get('In Progress', 0)}`, `In Review / QA={status_counts.get('In Review / QA', 0)}`, "
        f"`Blocked={status_counts.get('Blocked', 0)}`, `Release Pending={status_counts.get('Release Pending', 0)}`, "
        f"`Done={status_counts.get('Done', 0)}`)",
        f"- **CI Failures (latest runs):** `{len(ci_failures)}`"
        + (f" (`{', '.join(ci_failures)}`)" if ci_failures else " (all green)"),
        f"- **Open `P0 Critical` Issues:** `{len(open_p0)}`"
        + (f" ({', '.join(f'`{r}`' for r in open_p0)})" if open_p0 else ""),
        f"- **Stale `Blocked` (> 7 days):** `{len(stale_blocked)}`",
        f"- **Live Dashboard:** [`Kanso-Project/development.kanso#3`](https://github.com/Kanso-Project/development.kanso/issues/3) · **CDN:** [{CDN_BASE}/]({CDN_BASE}/)",
    ]
    if stale_blocked:
        lines.extend(["", "#### Stale Blocked Items (> 7 days)", ""])
        for sb in stale_blocked:
            blocker_suffix = (
                f" — blocked by: {', '.join(f'`{b}`' for b in sb['open_blockers'])}"
                if sb["open_blockers"]
                else " — no open native `blockedBy` link recorded"
            )
            lines.append(f"- `{sb['ref']}` ({sb['days']}d): {sb['title']}{blocker_suffix}")

    body = "\n".join(lines) + "\n"
    mut = """
    mutation($input: CreateProjectV2StatusUpdateInput!) {
      createProjectV2StatusUpdate(input: $input) {
        statusUpdate { id status }
      }
    }
    """
    client.graphql_mutate(
        f"createProjectV2StatusUpdate(status={health})",
        mut,
        {
            "input": {
                "projectId": proj_id,
                "status": health,
                "startDate": today_str,
                "body": body,
            }
        },
    )
    if not client.dry_run:
        print(f"[OK] posted Project Status Update: {health} ({reason})")
    return {"posted": True, "status": health, "reason": reason, "stale_blocked": stale_blocked, "body": body}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Declarative CMS sync engine for Kanso-Project Management (GitHub Project #2)."
    )
    parser.add_argument("--project-number", type=int, default=None, help="Override schema project_number (default: 2).")
    parser.add_argument("--schema", default=str(DEFAULT_SCHEMA_PATH), help="Path to project_cms_schema.json.")
    parser.add_argument("--workspace-dir", default=None, help="Optional workspace root (not required in CI).")
    parser.add_argument(
        "--validate-schema",
        action="store_true",
        help="Run 100%% offline validation of project_cms_schema.json against _workspace.py and exit.",
    )
    parser.add_argument(
        "--migrate-project-fields",
        action="store_true",
        help="Migrate legacy Project-scoped Priority/Channel/Component values into native Org Issue Fields.",
    )
    parser.add_argument(
        "--prune-migrated-project-fields",
        action="store_true",
        help="After fail-closed migration succeeds with 0 unmapped values, delete legacy Project-scoped duplicate fields.",
    )
    parser.add_argument(
        "--apply-schema",
        action="store_true",
        help="Reconcile Project #2 metadata, public visibility, repo links, Status field, Org Issue Field attachments, and 7 views.",
    )
    parser.add_argument(
        "--allow-option-delete",
        action="store_true",
        help="Allow --apply-schema to drop in-use Project Status single-select option IDs.",
    )
    parser.add_argument(
        "--sync-items",
        action="store_true",
        help="Sync issues, native issueType backfill, Org Issue Fields, blockedBy deps, linked PRs, and orphan PRs.",
    )
    parser.add_argument(
        "--backfill-all-closed",
        action="store_true",
        help="One-time historical scan of closed issues older than 30 days (off by default on 6h cron).",
    )
    parser.add_argument(
        "--force-fields",
        action="store_true",
        help="Overwrite existing Org Issue Field values during --sync-items (default preserves manual values).",
    )
    parser.add_argument(
        "--post-status",
        action="store_true",
        help="Post a native ProjectV2 Status Update (gated by --status-cadence).",
    )
    parser.add_argument(
        "--status-cadence",
        choices=("auto", "always"),
        default="auto",
        help="Status Update cadence: 'auto' (weekly or health transition) or 'always'.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run all read-only queries and print planned mutations without modifying GitHub.",
    )
    return parser


def main(argv: list[str] | None = None, *, runner=None, sleep_fn=None, ci_fetcher=None) -> int:
    args = build_parser().parse_args(argv)
    schema = load_schema(args.schema)
    schema_errors = validate_schema(schema)
    if schema_errors:
        sys.stderr.write("[FAIL] project_cms_schema.json validation failed:\n")
        for err in schema_errors:
            sys.stderr.write(f"  - {err}\n")
        return 1

    if args.validate_schema:
        print(
            f"[PASS] project_cms_schema.json valid "
            f"(issue_types={len(schema['issue_types'])}, issue_fields={len(schema['issue_fields'])}, "
            f"project_fields={len(schema['fields'])}, views={len(schema['views'])}, "
            f"repos={len(schema['repo_defaults'])})."
        )
        return 0

    if not any((
        args.migrate_project_fields,
        args.prune_migrated_project_fields,
        args.apply_schema,
        args.sync_items,
        args.post_status,
    )):
        sys.stderr.write(
            "[ERROR] Specify at least one action: --validate-schema, --migrate-project-fields, "
            "--apply-schema, --sync-items, or --post-status.\n"
        )
        return 2

    org = str(schema["org"])
    project_number = int(args.project_number or schema["project_number"])
    client = GitHubClient(dry_run=args.dry_run, runner=runner, sleep_fn=sleep_fn)

    try:
        org_node = fetch_org_and_project_state(client, org, project_number)

        if args.migrate_project_fields or args.prune_migrated_project_fields:
            if not migrate_legacy_project_fields(
                client, schema, org_node, prune=args.prune_migrated_project_fields
            ):
                return 1
            if not args.dry_run and (args.apply_schema or args.sync_items or args.post_status):
                org_node = fetch_org_and_project_state(client, org, project_number)

        if args.apply_schema:
            if not apply_schema(
                client, schema, org_node, allow_option_delete=args.allow_option_delete
            ):
                return 1
            if not args.dry_run and (args.sync_items or args.post_status):
                org_node = fetch_org_and_project_state(client, org, project_number)

        if args.sync_items:
            summary = sync_items(
                client,
                schema,
                org_node,
                backfill_all_closed=args.backfill_all_closed,
                force_fields=args.force_fields,
            )
            print(
                f"[OK] sync-items complete: issues={summary['issues_processed']}, "
                f"orphan_prs={summary['orphan_prs_processed']}, "
                f"untyped_open_warnings={len(summary['untyped_open_warnings'])}"
            )
            if not args.dry_run and args.post_status:
                org_node = fetch_org_and_project_state(client, org, project_number)

        if args.post_status:
            post_status_update(
                client,
                schema,
                org_node,
                cadence=args.status_cadence,
                ci_fetcher=ci_fetcher,
            )
    except RuntimeError as exc:
        sys.stderr.write(f"[FAIL] {exc}\n")
        return 1

    print(f"[DONE] Project #{project_number} CMS sync finished (mutations={len(client.mutations)}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

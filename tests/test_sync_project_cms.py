"""Hermetic offline unit tests for sync_project_cms.py, project_cms_schema.json, and .github templates."""

from __future__ import annotations

import copy
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import yaml

_DEV_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = str(_DEV_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _workspace  # noqa: E402
import sync_project_cms as cms  # noqa: E402
import verify_kanso_ecosystem as vke  # noqa: E402

_DOT_GITHUB_DIR = _DEV_ROOT.parent / ".github"


def _make_org_issue_fields(schema: dict) -> list[dict]:
    nodes = []
    for idx, fspec in enumerate(schema["issue_fields"], 1):
        dtype = fspec["data_type"].upper()
        node: dict = {
            "__typename": {
                "SINGLE_SELECT": "IssueFieldSingleSelect",
                "TEXT": "IssueFieldText",
                "DATE": "IssueFieldDate",
            }[dtype],
            "id": f"IF_{idx}",
            "name": fspec["name"],
            "dataType": dtype,
            "visibility": "ALL",
        }
        if dtype == "SINGLE_SELECT":
            node["options"] = [
                {"id": f"IFO_{idx}_{oidx}", "name": opt["name"], "color": opt["color"].upper(), "priority": oidx}
                for oidx, opt in enumerate(fspec["options"], 1)
            ]
        nodes.append(node)
    return nodes


def _make_synced_org_node(
    schema: dict,
    *,
    items: list[dict] | None = None,
    legacy_fields: list[dict] | None = None,
    include_attached_org_fields: bool = True,
    include_type_column: bool = True,
    status_updates: list[dict] | None = None,
) -> dict:
    org_issue_fields = _make_org_issue_fields(schema)
    proj_fields: list[dict] = [
        {"__typename": "ProjectV2Field", "id": "PVTF_TITLE", "name": "Title", "dataType": "TITLE", "isIssueField": False},
        {"__typename": "ProjectV2Field", "id": "PVTF_REPO", "name": "Repository", "dataType": "REPOSITORY", "isIssueField": False},
        {"__typename": "ProjectV2Field", "id": "PVTF_LABELS", "name": "Labels", "dataType": "LABELS", "isIssueField": False},
        {"__typename": "ProjectV2Field", "id": "PVTF_LPR", "name": "Linked pull requests", "dataType": "LINKED_PULL_REQUESTS", "isIssueField": False},
        {"__typename": "ProjectV2Field", "id": "PVTF_PARENT", "name": "Parent issue", "dataType": "PARENT_ISSUE", "isIssueField": False},
        {"__typename": "ProjectV2Field", "id": "PVTF_SUB", "name": "Sub-issues progress", "dataType": "SUB_ISSUES_PROGRESS", "isIssueField": False},
        {
            "__typename": "ProjectV2SingleSelectField",
            "id": "PVTSSF_STATUS",
            "name": "Status",
            "dataType": "SINGLE_SELECT",
            "isIssueField": False,
            "options": [
                {
                    "id": f"ST_{idx}",
                    "name": opt["name"],
                    "color": opt["color"],
                    "description": opt["description"],
                }
                for idx, opt in enumerate(schema["fields"][0]["options"], 1)
            ],
        },
    ]
    if include_type_column:
        proj_fields.append({
            "__typename": "ProjectV2Field",
            "id": "PVTF_TYPE",
            "name": "Type",
            "dataType": "ISSUE_TYPE",
            "isIssueField": False,
        })
    if include_attached_org_fields:
        for fnode in org_issue_fields:
            proj_fields.append({
                "__typename": "ProjectV2SingleSelectField" if fnode["dataType"] == "SINGLE_SELECT" else "ProjectV2Field",
                "id": f"PVT_{fnode['id']}",
                "name": fnode["name"],
                "dataType": fnode["dataType"],
                "isIssueField": True,
                "issueField": {"id": fnode["id"], "name": fnode["name"]},
            })
    if legacy_fields:
        proj_fields.extend(legacy_fields)

    fid_map = {f["name"]: f["id"] for f in proj_fields}
    views = []
    for idx, vspec in enumerate(schema["views"], 1):
        vis_nodes = [{"id": fid_map[c], "name": c} for c in vspec["visible_fields"] if c in fid_map]
        views.append({
            "id": f"PVTV_{idx}",
            "name": vspec["name"],
            "layout": vspec["layout"],
            "filter": vspec["filter"],
            "visibleFields": {"nodes": vis_nodes},
        })

    issue_types = [
        {"id": f"IT_{idx}", "name": it["name"], "pinnedFields": []}
        for idx, it in enumerate(schema["issue_types"], 1)
    ]

    return {
        "id": "O_ORG",
        "issueTypes": {"nodes": issue_types},
        "issueFields": {"nodes": org_issue_fields},
        "projectV2": {
            "id": "PVT_2",
            "title": schema["title"],
            "shortDescription": schema["short_description"],
            "readme": cms.render_project_readme(schema),
            "public": schema["public"],
            "repositories": {
                "nodes": [{"id": f"R_{i}", "name": spec.name} for i, spec in enumerate(cms.editable_repo_specs(), 1)]
            },
            "fields": {"nodes": proj_fields},
            "views": {"nodes": views},
            "statusUpdates": {"nodes": status_updates or []},
            "items_list": items or [],
        },
    }


class _MockGraphQLClient(cms.GitHubClient):
    """In-memory mock client recording every GraphQL/REST mutation with zero subprocess calls."""

    def __init__(self, *, repo_data: dict[str, tuple[list[dict], list[dict]]] | None = None, dry_run: bool = False):
        super().__init__(dry_run=dry_run, sleep_fn=lambda _: None)
        self.repo_data = repo_data or {}
        self.recorded_calls: list[tuple[str, str, dict]] = []
        self.query_log: list[tuple[str, dict]] = []
        self._new_item_seq = 0

    def graphql_query(self, query: str, variables: dict | None = None) -> dict:
        v = variables or {}
        self.query_log.append((query, v))
        if "pullRequests(" in query:
            _, prs = self.repo_data.get(v.get("repo", ""), ([], []))
            return {"repository": {"pullRequests": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": prs}}}
        if "issues(" in query:
            issues, _ = self.repo_data.get(v.get("repo", ""), ([], []))
            want_states = set(v.get("states") or [])
            since = v.get("since")
            out = []
            for iss in issues:
                if want_states and iss.get("state") not in want_states:
                    continue
                if since and iss.get("state") == "CLOSED":
                    closed_at = iss.get("closedAt") or ""
                    if closed_at and closed_at < since:
                        continue
                out.append(iss)
            return {"repository": {"issues": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": out}}}
        return {}

    def graphql_mutate(self, label: str, query: str, variables: dict) -> dict:
        self.mutations.append(label)
        self.recorded_calls.append(("graphql", label, copy.deepcopy(variables)))
        if "addProjectV2ItemById" in query:
            self._new_item_seq += 1
            return {"addProjectV2ItemById": {"item": {"id": f"PVTI_NEW_{self._new_item_seq}"}}}
        if "createProjectV2IssueField" in query:
            return {"createProjectV2IssueField": {"projectV2Field": {"id": "PVT_NEW_IF", "name": "Attached"}}}
        if "createProjectV2View" in query:
            return {"createProjectV2View": {"projectV2View": {"id": "PVTV_NEW"}}}
        return {}

    def rest_mutate(self, label: str, method: str, endpoint: str, payload: dict) -> dict:
        self.mutations.append(label)
        self.recorded_calls.append(("rest", label, {"method": method, "endpoint": endpoint, "payload": payload}))
        return {}


class TestValidateSchema(unittest.TestCase):
    def test_live_project_cms_schema_passes_offline_validation(self):
        schema = cms.load_schema()
        self.assertEqual(cms.validate_schema(schema), [])
        self.assertEqual(cms.main(["--validate-schema"]), 0)

    def test_rejects_custom_type_and_work_type_project_fields(self):
        for bad_name in ("Type", "Work Type"):
            schema = cms.load_schema()
            schema["fields"].append({
                "name": bad_name,
                "data_type": "SINGLE_SELECT",
                "options": [{"name": "Bug", "color": "RED", "description": ""}],
            })
            errs = cms.validate_schema(schema)
            self.assertTrue(any("forbidden" in e.lower() for e in errs), f"Expected rejection for {bad_name}: {errs}")

    def test_rejects_project_field_duplicating_org_issue_field(self):
        schema = cms.load_schema()
        schema["fields"].append({
            "name": "Priority",
            "data_type": "SINGLE_SELECT",
            "options": [{"name": "P0 Critical", "color": "RED", "description": ""}],
        })
        errs = cms.validate_schema(schema)
        self.assertTrue(any("duplicates native Org Issue Field" in e for e in errs))

    def test_rejects_non_all_visibility_on_org_issue_field(self):
        schema = cms.load_schema()
        schema["issue_fields"][0]["visibility"] = "organization_members_only"
        errs = cms.validate_schema(schema)
        self.assertTrue(any("visibility must be 'all'" in e for e in errs))

    def test_rejects_unknown_pinned_issue_type_and_unknown_view_type_filter(self):
        schema = cms.load_schema()
        schema["issue_fields"][0]["pinned_issue_types"].append("NonexistentType")
        schema["views"][1]["filter"] = "-type:GhostType"
        errs = cms.validate_schema(schema)
        self.assertTrue(any("NonexistentType" in e for e in errs))
        self.assertTrue(any("GhostType" in e for e in errs))

    def test_rejects_non_boolean_public_and_missing_workspace_repo(self):
        schema = cms.load_schema()
        schema["public"] = "yes"
        schema["repo_defaults"].pop("plugin.video.kanso")
        errs = cms.validate_schema(schema)
        self.assertTrue(any("boolean" in e for e in errs))
        self.assertTrue(any("plugin.video.kanso" in e for e in errs))


class TestApplySchemaAndMigration(unittest.TestCase):
    def test_apply_schema_is_strict_zero_mutation_noop_when_synced(self):
        schema = cms.load_schema()
        org_node = _make_synced_org_node(schema)
        # Simulate GitHub returning visibleFields in database-ID order and rewriting PVTSSF_ -> PVTF_
        for v in org_node["projectV2"]["views"]["nodes"]:
            v["visibleFields"]["nodes"].reverse()
            for node in v["visibleFields"]["nodes"]:
                node["id"] = node["id"].replace("PVTSSF_", "PVTF_")
        client = _MockGraphQLClient()
        ok = cms.apply_schema(client, schema, org_node)
        self.assertTrue(ok)
        self.assertEqual(client.mutations, [])

    def test_apply_schema_blocks_in_use_status_option_delete_without_override(self):
        schema = cms.load_schema()
        org_node = _make_synced_org_node(
            schema,
            items=[{
                "id": "PVTI_1",
                "isArchived": False,
                "content": {"__typename": "Issue", "id": "I_1", "number": 1, "repository": {"name": "plugin.video.kanso"}},
                "fieldValues": {
                    "nodes": [{
                        "__typename": "ProjectV2ItemFieldSingleSelectValue",
                        "name": "LegacyStage",
                        "optionId": "OPT_LEGACY",
                        "field": {"id": "PVTSSF_STATUS", "name": "Status"},
                    }]
                },
            }],
        )
        status_field = next(f for f in org_node["projectV2"]["fields"]["nodes"] if f["name"] == "Status")
        status_field["options"].append({"id": "OPT_LEGACY", "name": "LegacyStage", "color": "GRAY", "description": ""})

        client = _MockGraphQLClient()
        buf = io.StringIO()
        with redirect_stderr(buf):
            ok = cms.apply_schema(client, schema, org_node, allow_option_delete=False)
        self.assertFalse(ok)
        self.assertEqual(client.mutations, [])
        self.assertIn("LegacyStage", buf.getvalue())

        # Override succeeds
        ok2 = cms.apply_schema(client, schema, org_node, allow_option_delete=True)
        self.assertTrue(ok2)
        self.assertTrue(any("updateProjectV2Field(Status)" in m for m in client.mutations))

    def test_migrate_and_prune_migrates_aliases_and_deletes_legacy_fields(self):
        schema = cms.load_schema()
        legacy = [
            {"__typename": "ProjectV2SingleSelectField", "id": "PVTSSF_PRI", "name": "Priority", "dataType": "SINGLE_SELECT", "isIssueField": False},
            {"__typename": "ProjectV2SingleSelectField", "id": "PVTSSF_CH", "name": "Channel", "dataType": "SINGLE_SELECT", "isIssueField": False},
            {"__typename": "ProjectV2SingleSelectField", "id": "PVTSSF_CMP", "name": "Component", "dataType": "SINGLE_SELECT", "isIssueField": False},
        ]
        item = {
            "id": "PVTI_1",
            "isArchived": False,
            "content": {
                "__typename": "Issue",
                "id": "I_1",
                "number": 1,
                "repository": {"name": "plugin.video.kanso"},
                "issueFieldValues": {"nodes": []},
            },
            "fieldValues": {
                "nodes": [
                    {"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "high", "optionId": "o1", "field": {"id": "PVTSSF_PRI", "name": "Priority"}},
                    {"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "omega & piers", "optionId": "o2", "field": {"id": "PVTSSF_CH", "name": "Channel"}},
                    {"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Artwork & UI", "optionId": "o3", "field": {"id": "PVTSSF_CMP", "name": "Component"}},
                ]
            },
        }
        org_node = _make_synced_org_node(schema, items=[item], legacy_fields=legacy, include_attached_org_fields=False)
        client = _MockGraphQLClient()
        ok = cms.migrate_legacy_project_fields(client, schema, org_node, prune=True)
        self.assertTrue(ok)
        # First call writes Org Issue Fields via setIssueFieldValue, then 3 deleteProjectV2Field calls
        self.assertTrue(client.mutations[0].startswith("setIssueFieldValue(plugin.video.kanso#1"))
        deletes = [m for m in client.mutations if m.startswith("deleteProjectV2Field(")]
        self.assertEqual(len(deletes), 3)

    def test_prune_migrated_project_fields_fails_closed_on_unmapped_value(self):
        schema = cms.load_schema()
        legacy = [
            {"__typename": "ProjectV2SingleSelectField", "id": "PVTSSF_PRI", "name": "Priority", "dataType": "SINGLE_SELECT", "isIssueField": False},
        ]
        item = {
            "id": "PVTI_BAD",
            "isArchived": False,
            "content": {
                "__typename": "Issue",
                "id": "I_BAD",
                "number": 9,
                "repository": {"name": "plugin.video.kanso"},
                "issueFieldValues": {"nodes": []},
            },
            "fieldValues": {
                "nodes": [
                    {"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "MysteryUnmappedValue", "optionId": "ox", "field": {"id": "PVTSSF_PRI", "name": "Priority"}},
                ]
            },
        }
        org_node = _make_synced_org_node(schema, items=[item], legacy_fields=legacy, include_attached_org_fields=False)
        client = _MockGraphQLClient()
        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            ok = cms.migrate_legacy_project_fields(client, schema, org_node, prune=True)
        self.assertFalse(ok)
        self.assertFalse(any("deleteProjectV2Field" in m for m in client.mutations))
        self.assertIn("MysteryUnmappedValue", err_buf.getvalue())


class TestSyncItemsWorkflows(unittest.TestCase):
    def _set_field_inputs(self, client: _MockGraphQLClient, issue_id: str) -> list[dict]:
        out = []
        for kind, label, vars_ in client.recorded_calls:
            if kind == "graphql" and label.startswith("setIssueFieldValue("):
                inp = vars_["input"]
                if inp["issueId"] == issue_id:
                    out.extend(inp["issueFields"])
        return out

    def test_form_body_parser_precedence_rationale_and_concern_release_stage_default(self):
        schema = cms.load_schema()
        org_node = _make_synced_org_node(schema)
        body = (
            "### Concern ID\n\nC-77\n\n"
            "### Priority\n\nP1 High\n\n"
            "### Channel\n\npiers (Kodi 22)\n\n"
            "### Environment\n\nAndroid ARM (32-bit)\n\n"
            "### Graduation Target\n\nPRODUCTION_CONFIRMED\n\n"
            "### Telemetry Evidence (Redacted)\n\n_No response_\n"
        )
        issue = {
            "id": "I_CONCERN",
            "number": 42,
            "title": "[Concern] C-77: Memory spike check",
            "body": body,
            "state": "OPEN",
            "stateReason": None,
            "closedAt": None,
            "repository": {"name": "plugin.video.kanso"},
            "issueType": None,
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        client = _MockGraphQLClient(repo_data={"plugin.video.kanso": ([issue], [])})
        cms.sync_items(client, schema, org_node)

        # Backfilled native type from [Concern] title prefix
        self.assertTrue(any("updateIssueIssueType(plugin.video.kanso#42 -> Concern)" in m for m in client.mutations))
        # Newly ingested untriaged open issue defaults to Status: Backlog
        self.assertTrue(any("Status='Backlog'" in m for m in client.mutations))

        catalog = cms.build_org_issue_field_catalog(org_node)
        id_to_name = {m["id"]: name for name, m in catalog.items()}
        opt_id_to_name = {
            oid: oname
            for m in catalog.values()
            for oname, oid in m["option_id_by_name"].items()
        }
        written = self._set_field_inputs(client, "I_CONCERN")
        written_map = {}
        for entry in written:
            self.assertTrue(entry.get("rationale"))
            self.assertLessEqual(len(entry["rationale"]), 280)
            fname = id_to_name[entry["fieldId"]]
            written_map[fname] = (
                opt_id_to_name.get(entry.get("singleSelectOptionId", ""))
                or entry.get("textValue")
                or entry.get("dateValue")
            )
        self.assertEqual(written_map["Concern ID"], "C-77")
        self.assertEqual(written_map["Priority"], "P1 High")
        self.assertEqual(written_map["Channel"], "piers (Kodi 22)")
        self.assertEqual(written_map["Environment"], "Android ARM (32-bit)")
        self.assertEqual(written_map["Component"], "Core Video")
        # Graduation Target MUST be ignored; Concern defaults Release Stage -> Not Started
        self.assertEqual(written_map["Release Stage"], "Not Started")

    def test_blocked_by_auto_block_auto_unblock_and_manual_blocked_preservation(self):
        schema = cms.load_schema()
        # Issue 1: Todo with 1 open blocker -> auto-Blocked
        iss_to_block = {
            "id": "I_BLK",
            "number": 10,
            "title": "[Bug] Blocked task",
            "body": "",
            "state": "OPEN",
            "stateReason": None,
            "repository": {"name": "service.kanso"},
            "issueType": {"id": "IT_2", "name": "Bug"},
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 1, "nodes": [{"state": "OPEN", "number": 9, "repository": {"name": "service.kanso"}}]},
            "issueFieldValues": {"nodes": []},
        }
        # Issue 2: Blocked with all blockers CLOSED + linked open draft PR -> auto-unblock to In Progress + Start date
        iss_to_unblock = {
            "id": "I_UNBLK",
            "number": 11,
            "title": "[Bug] Unblocked with draft PR",
            "body": "",
            "state": "OPEN",
            "stateReason": None,
            "repository": {"name": "service.kanso"},
            "issueType": {"id": "IT_2", "name": "Bug"},
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 1, "nodes": [{"state": "CLOSED", "number": 8, "repository": {"name": "service.kanso"}}]},
            "issueFieldValues": {"nodes": []},
        }
        # Issue 3: Manually Blocked with 0 native blockedBy deps -> MUST remain Blocked
        iss_manual_block = {
            "id": "I_MANBLK",
            "number": 12,
            "title": "[Bug] External manual block",
            "body": "",
            "state": "OPEN",
            "stateReason": None,
            "repository": {"name": "service.kanso"},
            "issueType": {"id": "IT_2", "name": "Bug"},
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        draft_pr = {
            "id": "PR_1",
            "number": 50,
            "title": "WIP fix",
            "state": "OPEN",
            "isDraft": True,
            "merged": False,
            "repository": {"name": "service.kanso"},
            "closingIssuesReferences": {"nodes": [{"id": "I_UNBLK", "number": 11, "repository": {"name": "service.kanso"}}]},
        }
        items = [
            {
                "id": "PVTI_10",
                "isArchived": False,
                "content": iss_to_block,
                "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Todo", "optionId": "ST_2", "field": {"id": "PVTSSF_STATUS", "name": "Status"}}]},
            },
            {
                "id": "PVTI_11",
                "isArchived": False,
                "content": iss_to_unblock,
                "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Blocked", "optionId": "ST_3", "field": {"id": "PVTSSF_STATUS", "name": "Status"}}]},
            },
            {
                "id": "PVTI_12",
                "isArchived": False,
                "content": iss_manual_block,
                "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Blocked", "optionId": "ST_3", "field": {"id": "PVTSSF_STATUS", "name": "Status"}}]},
            },
        ]
        org_node = _make_synced_org_node(schema, items=items)
        client = _MockGraphQLClient(repo_data={"service.kanso": ([iss_to_block, iss_to_unblock, iss_manual_block], [draft_pr])})
        now = datetime.datetime(2026, 12, 20, 12, 0, tzinfo=datetime.timezone.utc)
        cms.sync_items(client, schema, org_node, now_utc=now)

        self.assertTrue(any("service.kanso#10: Status='Blocked'" in m for m in client.mutations))
        self.assertTrue(any("service.kanso#11: Status='In Progress'" in m for m in client.mutations))
        self.assertTrue(any("Start date='2026-12-20'" in m for m in client.mutations))
        self.assertFalse(any("service.kanso#12: Status=" in m for m in client.mutations))
        # Linked PR must NOT be added as a separate orphan card
        self.assertFalse(any("addProjectV2ItemById(service.kanso!50)" in m for m in client.mutations))

    def test_reopened_archived_and_done_issues_unarchive_and_reset_status(self):
        schema = cms.load_schema()
        iss_archived = {
            "id": "I_RE1",
            "number": 21,
            "title": "[Bug] Reopened from archived",
            "body": "",
            "state": "OPEN",
            "stateReason": "REOPENED",
            "repository": {"name": "context.kanso"},
            "issueType": {"id": "IT_2", "name": "Bug"},
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        iss_done_draft = {
            "id": "I_RE2",
            "number": 22,
            "title": "[Bug] Reopened from Done with draft PR",
            "body": "",
            "state": "OPEN",
            "stateReason": "REOPENED",
            "repository": {"name": "context.kanso"},
            "issueType": {"id": "IT_2", "name": "Bug"},
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        draft_pr = {
            "id": "PR_22",
            "number": 99,
            "title": "Draft fix",
            "state": "OPEN",
            "isDraft": True,
            "merged": False,
            "repository": {"name": "context.kanso"},
            "closingIssuesReferences": {"nodes": [{"id": "I_RE2", "number": 22, "repository": {"name": "context.kanso"}}]},
        }
        items = [
            {
                "id": "PVTI_RE1",
                "isArchived": True,
                "content": iss_archived,
                "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Done", "optionId": "ST_7", "field": {"id": "PVTSSF_STATUS", "name": "Status"}}]},
            },
            {
                "id": "PVTI_RE2",
                "isArchived": False,
                "content": iss_done_draft,
                "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Done", "optionId": "ST_7", "field": {"id": "PVTSSF_STATUS", "name": "Status"}}]},
            },
        ]
        org_node = _make_synced_org_node(schema, items=items)
        client = _MockGraphQLClient(repo_data={"context.kanso": ([iss_archived, iss_done_draft], [draft_pr])})
        cms.sync_items(client, schema, org_node)

        self.assertTrue(any("unarchiveProjectV2Item(context.kanso#21" in m for m in client.mutations))
        self.assertTrue(any("context.kanso#21: Status='Todo'" in m for m in client.mutations))
        self.assertTrue(any("context.kanso#22: Status='In Progress'" in m for m in client.mutations))

    def test_state_reason_not_planned_archives_without_done_and_untyped_open_warns_summary(self):
        schema = cms.load_schema()
        iss_not_planned = {
            "id": "I_NP",
            "number": 30,
            "title": "[Idea] Wontfix",
            "body": "",
            "state": "CLOSED",
            "stateReason": "NOT_PLANNED",
            "closedAt": "2026-12-19T00:00:00Z",
            "repository": {"name": "development.kanso"},
            "issueType": {"id": "IT_4", "name": "Idea"},
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        iss_untyped = {
            "id": "I_UNTYPED",
            "number": 31,
            "title": "Untyped mystery open issue",
            "body": "",
            "state": "OPEN",
            "stateReason": None,
            "closedAt": None,
            "repository": {"name": "development.kanso"},
            "issueType": None,
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        iss_old_closed = {
            "id": "I_OLD",
            "number": 5,
            "title": "[Docs] Ancient closed doc task",
            "body": "",
            "state": "CLOSED",
            "stateReason": "COMPLETED",
            "closedAt": "2025-01-01T00:00:00Z",
            "repository": {"name": "development.kanso"},
            "issueType": None,
            "labels": {"nodes": []},
            "blockedBy": {"totalCount": 0, "nodes": []},
            "issueFieldValues": {"nodes": []},
        }
        orphan_pr = {
            "id": "PR_ORPHAN",
            "number": 7,
            "title": "Standalone PR",
            "state": "OPEN",
            "isDraft": False,
            "merged": False,
            "repository": {"name": "development.kanso"},
            "closingIssuesReferences": {"nodes": []},
        }
        items = [{
            "id": "PVTI_NP",
            "isArchived": False,
            "content": iss_not_planned,
            "fieldValues": {"nodes": [{"__typename": "ProjectV2ItemFieldSingleSelectValue", "name": "Todo", "optionId": "ST_2", "field": {"id": "PVTSSF_STATUS", "name": "Status"}}]},
        }]
        org_node = _make_synced_org_node(schema, items=items)
        client = _MockGraphQLClient(
            repo_data={"development.kanso": ([iss_not_planned, iss_untyped, iss_old_closed], [orphan_pr])}
        )

        with tempfile.NamedTemporaryFile(mode="w+", delete=False) as tf:
            summary_path = tf.name
        old_env = os.environ.get("GITHUB_STEP_SUMMARY")
        os.environ["GITHUB_STEP_SUMMARY"] = summary_path
        try:
            now = datetime.datetime(2026, 12, 20, 12, 0, tzinfo=datetime.timezone.utc)
            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                res = cms.sync_items(client, schema, org_node, backfill_all_closed=False, now_utc=now)
            # NOT_PLANNED archived without setting Done
            self.assertTrue(any("archiveProjectV2Item(development.kanso#30" in m for m in client.mutations))
            self.assertFalse(any("development.kanso#30: Status='Done'" in m for m in client.mutations))
            # Untyped open issue logged [WARN] + appended to GITHUB_STEP_SUMMARY
            self.assertEqual(len(res["untyped_open_warnings"]), 1)
            self.assertIn("[WARN]", out_buf.getvalue())
            self.assertIn("development.kanso#31", Path(summary_path).read_text(encoding="utf-8"))
            # Orphan PR added to board without touching Org Issue Fields
            self.assertTrue(any("addProjectV2ItemById(development.kanso!7)" in m for m in client.mutations))
            self.assertFalse(any("setIssueFieldValue(development.kanso!7" in m for m in client.mutations))
            # Old closed issue (> 30d) skipped by default
            self.assertFalse(any("development.kanso#5" in m for m in client.mutations))

            # --backfill-all-closed picks up the old closed issue and types it as Docs
            client2 = _MockGraphQLClient(
                repo_data={"development.kanso": ([iss_old_closed], [])}
            )
            cms.sync_items(client2, schema, _make_synced_org_node(schema), backfill_all_closed=True, now_utc=now)
            self.assertTrue(any("updateIssueIssueType(development.kanso#5 -> Docs)" in m for m in client2.mutations))
            self.assertTrue(any("Target date='2025-01-01'" in m for m in client2.mutations))
        finally:
            if old_env is None:
                os.environ.pop("GITHUB_STEP_SUMMARY", None)
            else:
                os.environ["GITHUB_STEP_SUMMARY"] = old_env
            Path(summary_path).unlink(missing_ok=True)


class TestStatusUpdateAndStaleBlocked(unittest.TestCase):
    def test_stale_blocked_items_surface_blocker_refs_and_cadence_gate(self):
        schema = cms.load_schema()
        now = datetime.datetime(2026, 12, 20, 12, 0, tzinfo=datetime.timezone.utc)
        stale_item = {
            "id": "PVTI_SB",
            "isArchived": False,
            "updatedAt": "2026-12-10T00:00:00Z",
            "content": {
                "__typename": "Issue",
                "id": "I_SB",
                "number": 7,
                "title": "Blocked on upstream scraper",
                "state": "OPEN",
                "repository": {"name": "plugin.video.kanso"},
                "blockedBy": {
                    "totalCount": 1,
                    "nodes": [{"state": "OPEN", "number": 4, "repository": {"name": "service.scraper.kanso"}}],
                },
                "issueFieldValues": {"nodes": []},
            },
            "fieldValues": {
                "nodes": [{
                    "__typename": "ProjectV2ItemFieldSingleSelectValue",
                    "name": "Blocked",
                    "optionId": "ST_3",
                    "updatedAt": "2026-12-10T00:00:00Z",
                    "field": {"id": "PVTSSF_STATUS", "name": "Status"},
                }]
            },
        }
        # Recent matching AT_RISK update (< 7d) -> auto skips (0 mutations)
        org_recent = _make_synced_org_node(
            schema,
            items=[stale_item],
            status_updates=[{"id": "SU_1", "status": "AT_RISK", "createdAt": "2026-12-18T00:00:00Z", "body": ""}],
        )
        client1 = _MockGraphQLClient()
        res1 = cms.post_status_update(
            client1, schema, org_recent, cadence="auto", ci_fetcher=lambda _: {"conclusion": "success"}, now_utc=now
        )
        self.assertFalse(res1["posted"])
        self.assertEqual(client1.mutations, [])

        # Health transition (ON_TRACK -> AT_RISK) -> posts with stale Blocked + repo#N ref
        org_trans = _make_synced_org_node(
            schema,
            items=[stale_item],
            status_updates=[{"id": "SU_1", "status": "ON_TRACK", "createdAt": "2026-12-19T00:00:00Z", "body": ""}],
        )
        client2 = _MockGraphQLClient()
        res2 = cms.post_status_update(
            client2, schema, org_trans, cadence="auto", ci_fetcher=lambda _: {"conclusion": "success"}, now_utc=now
        )
        self.assertTrue(res2["posted"])
        self.assertEqual(res2["status"], "AT_RISK")
        self.assertIn("plugin.video.kanso#7", res2["body"])
        self.assertIn("service.scraper.kanso#4", res2["body"])


class TestWorkflowAndTemplatesRoundTrip(unittest.TestCase):
    def test_project_sync_workflow_lints_clean_and_has_hardening(self):
        wf_path = _DEV_ROOT / ".github" / "workflows" / "project-sync.yml"
        text = wf_path.read_text(encoding="utf-8")
        self.assertEqual(vke.lint_workflow_text("development.kanso/.github/workflows/project-sync.yml", text), [])
        wf = yaml.safe_load(text)
        self.assertEqual(wf["name"], "Kanso-Project CMS Sync")
        self.assertEqual(wf["permissions"], {"contents": "read"})
        self.assertEqual(wf["concurrency"], {"group": "project-cms-sync", "cancel-in-progress": False})
        job = wf["jobs"]["sync-project-cms"]
        self.assertEqual(job["name"], "Sync Kanso-Project Management (Project #2)")
        self.assertEqual(job["timeout-minutes"], 10)
        on_block = wf.get("on") or wf.get(True)
        inputs = on_block["workflow_dispatch"]["inputs"]
        self.assertIs(inputs["dry_run"]["default"], True)
        self.assertIn('FORCE_STATUS" = "true"', text)
        self.assertIn("--post-status --status-cadence always", text)
        self.assertNotIn("--sync-issue-types", text)
        self.assertNotIn("--sync-issue-fields", text)

    def test_verify_kanso_ecosystem_respects_repo_scoping_for_cms_schema(self):
        # Verify check_project_cms_schema skips cleanly when scoped to another repo
        rep = vke.GateReport()
        vke.check_project_cms_schema(
            _DEV_ROOT.parent,
            {"development.kanso": set(), "service.kanso": set()},
            rep,
            active_repos={"service.kanso"},
        )
        self.assertEqual(rep.failures, [])
        self.assertEqual(rep.infos, [])

        rep2 = vke.GateReport()
        vke.check_project_cms_schema(
            _DEV_ROOT.parent,
            {"development.kanso": set()},
            rep2,
            active_repos={"development.kanso"},
        )
        self.assertEqual(rep2.failures, [])
        self.assertTrue(any("[CMS-SCHEMA]" in i for i in rep2.infos))

    def test_dot_github_forms_policies_and_live_form_to_parser_round_trip(self):
        if not (_DOT_GITHUB_DIR / "ISSUE_TEMPLATE").is_dir():
            self.skipTest("Sibling .github repository not present in single-repo checkout")

        schema = cms.load_schema()
        valid_types = {it["name"] for it in schema["issue_types"]}
        field_options = {
            f["name"]: [o["name"] for o in f["options"]]
            for f in schema["issue_fields"]
            if f["data_type"] == "single_select"
        }

        # Policies & PR template checks
        sec_text = (_DOT_GITHUB_DIR / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("Private Vulnerability Reporting", sec_text)
        contrib_text = (_DOT_GITHUB_DIR / "CONTRIBUTING.md").read_text(encoding="utf-8")
        self.assertIn("projects/2", contrib_text)
        pr_text = (_DOT_GITHUB_DIR / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
        self.assertIn("Closes #", pr_text)
        self.assertIn("Refs #", pr_text)

        cfg = yaml.safe_load((_DOT_GITHUB_DIR / "ISSUE_TEMPLATE" / "config.yml").read_text(encoding="utf-8"))
        self.assertTrue(any("SECURITY.md" in (c.get("url") or "") for c in cfg["contact_links"]))

        # Live form-to-parser round-trip across 01..04-*.yml
        expected_forms = [
            ("01-bug-report.yml", True, {"Channel", "Component", "Environment"}),
            ("02-feature-request.yml", False, {"Channel", "Component", "Priority"}),
            ("03-concern-telemetry.yml", True, {"Concern ID", "Priority", "Channel", "Environment"}),
            ("04-scraper-broken.yml", True, {"Channel", "Environment"}),
        ]
        for fname, expects_logs, expected_parsed_fields in expected_forms:
            form = yaml.safe_load((_DOT_GITHUB_DIR / "ISSUE_TEMPLATE" / fname).read_text(encoding="utf-8"))
            self.assertIn(form["type"], valid_types, f"{fname} type {form['type']!r} not in schema issue_types")
            for lbl in form.get("labels") or []:
                self.assertNotIn(lbl, {"type:bug", "type:idea", "type:concern", "type:perf", "type:release", "type:docs"})

            # Render a realistic GitHub Markdown issue body directly from live attributes.label + options
            sections: list[str] = []
            has_render_text = False
            has_required_checkbox = False
            for item in form["body"]:
                itype = item["type"]
                attrs = item.get("attributes") or {}
                label = attrs.get("label") or ""
                if itype == "dropdown":
                    val = attrs["options"][0]
                    sections.append(f"### {label}\n\n{val}")
                elif itype == "input":
                    sample = "C-55 / C-59" if "concern id" in label.lower() else "v1.4.6"
                    sections.append(f"### {label}\n\n{sample}")
                elif itype == "textarea":
                    if attrs.get("render") == "text":
                        has_render_text = True
                    sections.append(f"### {label}\n\nSample redacted details.")
                elif itype == "checkboxes":
                    if any(bool(o.get("required")) for o in (attrs.get("options") or [])):
                        has_required_checkbox = True
                    sections.append(f"### {label}\n\n- [X] Confirmed")

            if expects_logs:
                self.assertTrue(has_render_text, f"{fname} missing render: text log textarea")
                self.assertTrue(has_required_checkbox, f"{fname} missing required log-redaction checkbox")

            rendered_body = "\n\n".join(sections)
            parsed = cms.parse_issue_form_body(rendered_body, field_options)
            self.assertEqual(
                set(parsed.keys()),
                expected_parsed_fields,
                f"{fname} round-trip parsed mismatch: got {parsed!r}",
            )
            # CRITICAL: Graduation Target must NEVER map into Release Stage
            self.assertNotIn("Release Stage", parsed)


if __name__ == "__main__":
    unittest.main()

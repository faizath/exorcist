"""Extractors for JSON records, SQLite-compatible SQL dumps and text ledgers."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from ..loaders import parse_ts
from .model import (Obs, RESOURCE_RE, add_text_tokens, add_value, kind_of_resource,
                    system_of_kind)

RECORD_TYPE_KIND = {
    "USER_PROFILE": "account",
    "SEARCH_INDEX_ENTRY": "search",
    "ANALYTICS_PROFILE": "analytics",
    "SUPPORT_MESSAGE": "support_message",
    "SUPPORT_ATTACHMENT": "support_attachment",
    "DATA_FLOW": "connector",
    "BACKUP_ARCHIVE": "backup",
    "USER_EXPORT": "export",
    "SECURITY_AUDIT_LOG": "audit",
    "LEGAL_HOLD_RECORD": "legal",
    "MARKETING_PROFILE": "marketing",
    "ACCOUNT_TOMBSTONE": "tombstone",
}
COLLECTION_KIND = {
    "customer_profiles": "account",
    "customer_search_documents": "search",
    "customer_analytics_reports": "analytics",
    "customer_analytics_profiles": "analytics",
    "support_conversations": "support_message",
    "support_records": "support_message",
    "customer_export_jobs": "export",
    "customer_exports": "export",
    "connector_configurations": "connector",
    "connector_subscriptions": "connector",
    "backup_catalog": "backup",
    "backup_restore_entries": "backup",
    "security_audit_events": "audit",
    "security_audit_records": "audit",
    "retained_order_records": "legal",
    "deleted_customer_references": "tombstone",
    "search_documents_primary": "search",
}


def _flatten(obj: Any, prefix: str = "") -> Iterable[tuple[str, Any]]:
    """Yield (key, scalar) pairs of a nested record (dict keys only)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict):
                yield from _flatten(v, k)
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        yield from _flatten(item, k)
            else:
                yield k, v


def obs_from_record(file_id: str, rec: dict, *, store: str = "", kind_hint: str | None = None,
                    observed_at=None, system_hint: str | None = None) -> Obs | None:
    rid = rec.get("resource_id")
    if not rid or not isinstance(rid, str):
        return None
    kind = kind_hint or kind_of_resource(rid)
    if kind is None:
        return None
    # support records can describe attachments
    if kind == "support_message" and any(
        k in rec for k in ("attachment_name", "file_name", "attachment_id", "file")
    ) and "message_text" not in rec and "message_excerpt" not in rec:
        kind = "support_attachment"
    obs = Obs(file_id=file_id, resource_id=rid, kind=kind,
              system_id=system_hint or system_of_kind(kind), store=store,
              observed_at=observed_at or parse_ts(str(rec.get("observed_at") or rec.get("updated_at") or "")))
    for k, v in _flatten(rec):
        if k == "resource_id":
            continue
        obs.fields[k] = v
        if isinstance(v, str) and k in ("message_text", "message_excerpt", "text"):
            add_text_tokens(obs, v)
            obs.fields["_text"] = v
        else:
            add_value(obs, k, v)
    # explicit existence flags used by lookup-style records
    if "status_code" in rec:
        obs.fields["exists"] = (rec.get("status_code") == 200) and rec.get("profile") is not None
    if kind == "account" and "profile" in rec and rec.get("profile") is None:
        obs.fields["exists"] = False
    return obs


# ----------------------------------------------------------------- JSON files

def parse_json_file(path: Path, file_id: str, captured_at) -> list[Obs]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: list[Obs] = []
    if isinstance(data, dict) and "snapshots" in data:
        for snap in data["snapshots"]:
            at = parse_ts(snap.get("captured_at")) or captured_at
            coll = snap.get("collection", "")
            kind = COLLECTION_KIND.get(coll)
            for rec in snap.get("records", []):
                o = obs_from_record(file_id, rec, store=f"{snap.get('data_store')}/{coll}",
                                    kind_hint=kind, observed_at=at)
                if o:
                    o.fields["snapshot_at"] = at
                    out.append(o)
    elif isinstance(data, dict) and "service_exports" in data:
        for service, groups in data["service_exports"].items():
            for group, items in groups.items():
                for rec in items:
                    if group == "index_queries":
                        docs = (rec.get("hits") or {}).get("documents") or []
                        if not docs:
                            o = obs_from_record(file_id, {"resource_id": rec.get("resource_id"),
                                                          "observed_at": rec.get("observed_at"),
                                                          "query": rec.get("query"), "exists": False},
                                                store=service)
                            if o:
                                o.fields["exists"] = False
                                add_text_tokens(o, rec.get("query"))
                                out.append(o)
                        for d in docs:
                            d = dict(d)
                            d.setdefault("resource_id", rec.get("resource_id"))
                            d["observed_at"] = rec.get("observed_at")
                            o = obs_from_record(file_id, d, store=service)
                            if o:
                                o.fields["exists"] = True
                                add_text_tokens(o, rec.get("query"))
                                out.append(o)
                        continue
                    o = obs_from_record(file_id, rec, store=service)
                    if o:
                        out.append(o)
    elif isinstance(data, dict) and isinstance(data.get("records"), list):
        recs = data["records"]
        at = parse_ts(data.get("captured_at") or data.get("exported_at")) or captured_at
        coll = data.get("collection", "")
        for rec in recs:
            if "record_type" in rec and "result" in rec:
                o = lookup_obs(file_id, rec)
            else:
                o = obs_from_record(file_id, rec, store=coll, kind_hint=COLLECTION_KIND.get(coll),
                                    observed_at=at)
            if o:
                out.append(o)
    return out


def lookup_obs(file_id: str, rec: dict) -> Obs | None:
    """record_type/result style entries (ledgers, manifests, handover notes)."""
    rid = rec.get("resource_id")
    kind = RECORD_TYPE_KIND.get(str(rec.get("record_type")).upper()) or kind_of_resource(rid or "")
    if not rid or not kind:
        return None
    system = rec.get("system") or system_of_kind(kind)
    o = Obs(file_id=file_id, resource_id=rid, kind=kind, system_id=system,
            observed_at=parse_ts(rec.get("recorded_at")), store="ledger")
    o.fields["result"] = str(rec.get("result", "")).upper()
    o.fields["record_type"] = rec.get("record_type")
    subj = str(rec.get("subject_reference") or "")
    o.fields["subject_reference"] = subj
    if subj and subj.lower() not in ("no direct identifier", "none", "null"):
        add_value(o, "subject_reference", subj)
    return o


LEDGER_LINE = re.compile(
    r"^\s*-?\s*(\d{4}-\d\d-\d\dT[\d:]+Z)\s*\|\s*(\w+)\s*\|\s*(\w+)\s*\|\s*(\w+)\s*\|\s*(\w+)\s*\|\s*(.*?)\s*$"
)


def parse_text_ledger(path: Path, file_id: str, captured_at) -> list[Obs]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = LEDGER_LINE.match(line)
        if not m:
            continue
        ts, system, rid, rtype, result, subj = m.groups()
        o = lookup_obs(file_id, {"recorded_at": ts, "system": system, "resource_id": rid,
                                 "record_type": rtype, "result": result, "subject_reference": subj})
        if o:
            out.append(o)
    return out


# ------------------------------------------------------------------------ SQL

def parse_sql_file(path: Path, file_id: str, captured_at) -> list[Obs]:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"Captured at:\s*(\S+)", text)
    cap = parse_ts(m.group(1)) if m else captured_at
    topo = re.search(r"Database topology:\s*(\S+)", text)
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    try:
        con.executescript(text)
    except sqlite3.Error:
        # tolerate unsupported pragmas: retry statement by statement
        for stmt in text.split(";\n"):
            try:
                con.execute(stmt)
            except sqlite3.Error:
                pass
    out: list[Obs] = []
    tables = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
    for t in tables:
        if t == "snapshot_scope":
            continue
        for row in con.execute(f'select * from "{t}"'):
            rec = dict(row)
            origin = rec.get("origin_system")
            coll = rec.get("collection_name")
            if "record_json" in rec:
                try:
                    inner = json.loads(rec["record_json"])
                except json.JSONDecodeError:
                    continue
                inner.setdefault("resource_id", rec["resource_id"])
                inner["updated_at"] = rec.get("updated_at")
                rec = inner
            kind = COLLECTION_KIND.get(coll or "") or COLLECTION_KIND.get(t)
            if kind is None and "_" in t:
                for ck, kk in COLLECTION_KIND.items():
                    if t.startswith(ck):
                        kind = kk
                        break
            o = obs_from_record(file_id, rec, store=t, kind_hint=kind, observed_at=cap,
                                system_hint=origin)
            if o:
                o.fields["topology"] = topo.group(1) if topo else ""
                if kind == "account" or o.kind == "account":
                    o.fields["exists"] = True
                out.append(o)
    con.close()
    return out

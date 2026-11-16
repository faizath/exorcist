"""Multi-dialect service log parser.

Supported dialects (auto-detected per line):
  * key=value lines            ``ts level=INFO service=x ... event=y``
  * bracketed lines            ``ts [LEVEL] [service] [trace] event: k="v" ...``
  * pipe separated lines       ``ts | LEVEL | service | trace | event | k="v" ...``
  * syslog (RFC 5424-ish)      ``ts <15>1 ts host service - - k=v``
  * JSON lines                 ``ts {"service": ..., "event": ...}``
  * cloud-runtime lines        ``ts requestId=.. function=.. message="k=\\"v\\" ..."``
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..loaders import parse_ts
from ..identity import tokens_in_text
from .model import Obs, add_text_tokens, add_value, kind_of_resource, system_of_kind, truthy
from .records import RECORD_TYPE_KIND, lookup_obs

KV = re.compile(r'([A-Za-z_][\w.]*)=("(?:[^"\\]|\\.)*"|\S+)')
TS = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:]+Z)\s+(.*)$")


def _kvs(s: str) -> dict[str, str]:
    out = {}
    for k, v in KV.findall(s):
        if v.startswith('"'):
            v = v[1:-1].replace('\\"', '"')
        out[k] = v
    return out


def parse_line(line: str) -> dict[str, str] | None:
    m = TS.match(line.rstrip("\n"))
    if not m:
        return None
    ts, rest = m.groups()
    d: dict[str, str] = {"ts": ts}
    if rest.startswith("{"):
        try:
            d.update({k: str(v) for k, v in json.loads(rest).items()})
        except json.JSONDecodeError:
            return None
        return d
    m2 = re.match(r"\[(\w+)\] \[(\w+)\] \[([\w-]+)\] (\w+): (.*)$", rest)
    if m2:
        d.update(level=m2[1], service=m2[2], trace_id=m2[3], event=m2[4])
        d.update(_kvs(m2[5]))
        return d
    if " | " in rest:
        p = rest.split(" | ", 5)
        if len(p) >= 5:
            d.update(level=p[0], service=p[1], trace_id=p[2], event=p[3])
            d.update(_kvs(p[4] if len(p) == 5 else " ".join(p[4:])))
            return d
    m3 = re.match(r"<\d+>1 (\S+) (\S+) (\S+) - - (.*)$", rest)
    if m3:
        d.update(node=m3[2], service=m3[3])
        d.update(_kvs(m3[4]))
        return d
    k = _kvs(rest)
    if "message" in k:
        inner = _kvs(k.pop("message"))
        k["trace_id"] = k.pop("requestId", None) or ""
        k["service"] = k.pop("function", None) or k.get("service", "")
        k.update(inner)
    d.update(k)
    return d


ATTACHMENT_EVENTS = {"attachment_pii_scan", "attachment_scan_started", "thumbnail_failed"}
MARKETING_EVENTS = {"contact_lookup_completed"}


def _apply(o: Obs, d: dict[str, str], event: str) -> None:
    for k, v in d.items():
        if k in ("ts", "level", "service", "event", "trace_id", "instance", "pod", "region",
                 "node", "resource_id", "severity", "logger", "attempt", "seq", "system"):
            continue
        o.fields[k] = v
        if k in ("message_text",):
            add_text_tokens(o, v)
            o.fields["_text"] = v
        else:
            add_value(o, k, v)
    if event == "profile_lookup_completed":
        o.fields["exists"] = (d.get("rows") not in ("0", None)) and d.get("http_status", "200") == "200"
    elif event == "index_query_completed":
        o.fields["exists"] = d.get("result") == "hit" and d.get("total_hits", "1") != "0"
    elif event in ("analytics_identity_scan", "message_pii_scan", "attachment_pii_scan"):
        o.fields["identifiable"] = True
        o.fields["exists"] = True
    elif event == "contact_lookup_completed":
        o.fields["exists"] = d.get("rows") not in ("0", None)
    elif event in ("export_download_check_completed", "export_metadata_read_completed"):
        o.fields["exists"] = truthy(d.get("available")) is not False
    elif event in ("connector_config_read_completed", "connector_config_loaded", "connector_heartbeat"):
        o.fields["enabled"] = truthy(d.get("enabled"))
    elif event == "restore_policy_read_completed":
        o.fields["restore_allowed"] = truthy(d.get("restore_allowed"))
    elif event == "restore_candidate_evaluated":
        o.fields["restore_allowed"] = (truthy(d.get("eligible")) is True
                                       and truthy(d.get("deletion_block")) is not True)
    elif event == "restore_authorization_completed":
        o.fields["restore_allowed"] = d.get("decision") != "deny"
    elif event == "audit_record_read_completed":
        o.fields["exists"] = d.get("rows") not in ("0", None)
    elif event == "retained_order_loaded":
        o.fields["exists"] = True
    elif event == "deletion_marker_check":
        o.fields["exists"] = truthy(d.get("marker_found")) is not True
        o.fields["marker_found"] = truthy(d.get("marker_found"))
    elif event == "contact_query_completed":
        o.fields["exists"] = d.get("rows") not in ("0", None)
    elif event == "message_read":
        o.fields["exists"] = True
    elif event == "support_ticket_read_completed":
        o.fields["exists"] = True


def parse_log_file(path: Path, file_id: str, captured_at) -> list[Obs]:
    merged: dict[tuple[str, str], Obs] = {}
    order: list[Obs] = []
    trace_tokens: dict[str, dict[str, set]] = {}
    obs_traces: dict[int, set[str]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        d = parse_line(line)
        if not d:
            continue
        tid = d.get("trace_id") or ""
        if tid:
            tk = tokens_in_text(line)
            acc = trace_tokens.setdefault(tid, {"emails": set(), "hashes": set(), "users": set(), "phones": set()})
            for k in acc:
                acc[k] |= tk[k]
        event = d.get("event", "")
        service = d.get("service", "")
        ts = parse_ts(d.get("ts"))
        if event == "record_lookup" and d.get("resource_id"):
            o = lookup_obs(file_id, {"recorded_at": d.get("ts"), "system": d.get("system"),
                                     "resource_id": d["resource_id"], "record_type": d.get("record_type"),
                                     "result": d.get("result"), "subject_reference": d.get("subject_reference")})
            if o:
                o.store = service
                order.append(o)
            continue
        rid = d.get("resource_id")
        if not rid:
            continue
        kind = kind_of_resource(rid)
        if kind is None:
            continue
        if event in MARKETING_EVENTS and kind == "analytics":
            kind = "marketing"
        if event in ATTACHMENT_EVENTS or d.get("file"):
            if kind == "support_message":
                kind = "support_attachment"
        key = (rid, kind)
        o = merged.get(key)
        if o is None:
            sysid = service if service in ("account_service", "search_service", "analytics_platform",
                                           "support_platform", "export_service", "integration_service",
                                           "backup_service", "security_service", "legal_service") else system_of_kind(kind)
            o = Obs(file_id=file_id, resource_id=rid, kind=kind, system_id=sysid, store=service)
            merged[key] = o
            order.append(o)
        o.observed_at = ts or o.observed_at
        if service and service != o.store:
            o.fields.setdefault("services", set()).add(service)
        o.fields.setdefault("events", []).append(event)
        o.fields.setdefault("services", set()).add(service)
        _apply(o, d, event)
        if tid:
            obs_traces.setdefault(id(o), set()).add(tid)
    # a request trace ties the tokenless "completed" line to the "started" line
    # that carried the lookup key
    for o in order:
        for tid in obs_traces.get(id(o), ()):
            tk = trace_tokens[tid]
            o.emails |= tk["emails"]
            o.hashes |= tk["hashes"]
            o.users |= tk["users"]
            o.phones |= tk["phones"]
    return order

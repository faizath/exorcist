"""Derive the audited state of one observation (what is true at capture time)."""
from __future__ import annotations

from datetime import datetime

from .evidence.model import Obs, truthy
from .loaders import parse_ts

_NULLS = (None, "", "None", "null")


def _has(v) -> bool:
    return v not in _NULLS


def exists(o: Obs) -> bool:
    v = o.fields.get("exists")
    if v is not None:
        return bool(v)
    res = str(o.fields.get("result", "")).upper()
    if res in ("NOT_FOUND", "ABSENT", "MISSING", "DELETED"):
        return False
    if o.kind == "export":
        dl = truthy(o.fields.get("download_available"))
        if dl is False:
            return False
    return True


def identifiable(o: Obs) -> bool:
    """True when the record still carries personal data."""
    f = o.fields
    flag = f.get("identifiable")
    if flag is not None:
        return bool(flag)
    if o.kind == "analytics":
        res = str(f.get("result", "")).upper()
        if res:
            return res == "IDENTIFIABLE"
        if truthy(f.get("direct_identifiers")) is not None and str(f.get("direct_identifiers")).isdigit():
            return int(f["direct_identifiers"]) > 0
        keys = ("user_id", "email", "phone", "email_hash", "customer_reference", "subject_reference")
        return any(_has(f.get(k)) for k in keys)
    if o.kind == "support_message":
        res = str(f.get("result", "")).upper()
        if res:
            return res != "REDACTED"
        txt = str(f.get("message_text") or f.get("message_excerpt") or "")
        if txt.strip().upper() in ("[REDACTED]", "REDACTED"):
            return False
        keys = ("requester_email", "requester_name", "requester_phone", "email", "phone", "email_hash")
        if any(_has(f.get(k)) for k in keys):
            return True
        return bool(o.emails or o.phones or o.hashes)
    if o.kind == "tombstone":
        keys = ("name", "email", "phone", "email_hash")
        return any(_has(f.get(k)) for k in keys)
    return False


def active_flow(o: Obs) -> bool:
    v = truthy(o.fields.get("enabled"))
    if v is None:
        res = str(o.fields.get("result", "")).upper()
        return res == "ACTIVE"
    return v


def restorable(o: Obs) -> bool:
    f = o.fields
    v = truthy(f.get("restore_allowed"))
    if v is not None:
        return v
    if str(f.get("decision", "")).lower() == "deny":
        return False
    el = truthy(f.get("eligible"))
    if el is not None:
        return el and not truthy(f.get("deletion_block"))
    res = str(f.get("result", "")).upper()
    if res:
        return res == "ACTIVE"
    return truthy(f.get("archive_present")) is True


def retained(o: Obs, audit_at: datetime | None) -> bool:
    if not exists(o):
        return False
    until = o.fields.get("retention_until") or o.fields.get("retained_until")
    dt = parse_ts(str(until)) if until else None
    if dt and audit_at and dt < audit_at:
        return False
    return True

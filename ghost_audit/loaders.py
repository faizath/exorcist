"""CSV loaders for the challenge dataset.

All loaders return plain dataclasses / dicts so the rest of the pipeline
does not depend on pandas. Nothing here looks at organizer-only files.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def parse_ts(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp (``...Z``) into an aware datetime."""
    if not value:
        return None
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class Request:
    case_id: str
    email: str
    requested_at: datetime | None
    reported_status: str
    reported_at: datetime | None
    audit_at: datetime | None
    request_text: str


@dataclass
class Identity:
    user_id: str
    name: str
    email: str
    phone: str
    email_hash: str
    updated_at: datetime | None


@dataclass
class AuditEntry:
    audit_id: str
    user_id: str
    event_time: datetime | None
    field_name: str
    old_value: str
    new_value: str


@dataclass
class Activity:
    activity_id: str
    event_time: datetime
    event_type: str
    source_system: str
    target_system: str
    resource_id: str
    reported_result: str
    details: str


@dataclass
class Rule:
    rule_id: str
    data_category: str
    condition: str
    required_action: str


@dataclass
class EvidenceFile:
    file_id: str
    file_path: str
    origin: str
    captured_at: datetime | None


@dataclass
class Dataset:
    root: Path
    requests: list[Request] = field(default_factory=list)
    identities: list[Identity] = field(default_factory=list)
    audit_log: list[AuditEntry] = field(default_factory=list)
    activity: list[Activity] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    evidence: list[EvidenceFile] = field(default_factory=list)


def _rows(path: Path):
    with path.open(newline="", encoding="utf-8") as fh:
        yield from csv.DictReader(fh)


def load_requests(path: Path) -> list[Request]:
    return [
        Request(
            case_id=r["case_id"],
            email=r["email"].strip(),
            requested_at=parse_ts(r["requested_at"]),
            reported_status=r["reported_status"].strip(),
            reported_at=parse_ts(r["reported_at"]),
            audit_at=parse_ts(r["audit_at"]),
            request_text=r["request_text"],
        )
        for r in _rows(path)
    ]


def load_dataset(root: Path, requests_csv: Path | None = None) -> Dataset:
    """Load every supporting CSV from ``root`` (the ``dataset/`` folder)."""
    root = Path(root)
    ds = Dataset(root=root)
    ds.requests = load_requests(requests_csv or root / "deletion_requests.csv")
    ds.identities = [
        Identity(r["user_id"], r["name"], r["email"].strip(), r["phone"].strip(),
                 r["email_hash"].strip(), parse_ts(r["updated_at"]))
        for r in _rows(root / "user_identities.csv")
    ]
    ds.audit_log = [
        AuditEntry(r["audit_id"], r["user_id"], parse_ts(r["event_time"]),
                   r["field_name"], r["old_value"].strip(), r["new_value"].strip())
        for r in _rows(root / "user_audit_log.csv")
    ]
    ds.activity = sorted(
        (
            Activity(r["activity_id"], parse_ts(r["event_time"]), r["event_type"],
                     r["source_system"], r["target_system"], r["resource_id"],
                     r["reported_result"], r["details"])
            for r in _rows(root / "system_activity.csv")
        ),
        key=lambda a: (a.event_time, a.activity_id),
    )
    ds.rules = [
        Rule(r["rule_id"], r["data_category"], r["condition"], r["required_action"])
        for r in _rows(root / "deletion_rules.csv")
    ]
    ds.evidence = [
        EvidenceFile(r["file_id"], r["file_path"], r["origin"], parse_ts(r["captured_at"]))
        for r in _rows(root / "evidence_files.csv")
    ]
    return ds

"""Normalized observation model shared by every evidence extractor."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..identity import EMAIL_RE, HASH_RE, USER_RE, norm_email, norm_phone

# resource-id prefix -> (kind, owning system)
PREFIXES = [
    ("account_", "account", "account_service"),
    ("search_", "search", "search_service"),
    ("analytics_", "analytics", "analytics_platform"),
    ("support_", "support_message", "support_platform"),
    ("export_", "export", "export_service"),
    ("data_flow_", "connector", "integration_service"),
    ("backup_", "backup", "backup_service"),
    ("audit_record_", "audit", "security_service"),
    ("legal_hold_", "legal", "legal_service"),
    ("tombstone_", "tombstone", "identity_service"),
    ("marketing_", "marketing", "marketing_platform"),
    ("object_", "object", "object_storage"),
    ("cache_", "cache", "account_service"),
    ("email_delivery_", "email_log", "notification_service"),
]
RESOURCE_RE = re.compile(
    r"\b(?:account|search|analytics|support|export|data_flow|backup|audit_record|"
    r"legal_hold|tombstone|marketing|object|cache|email_delivery)_\d+\b"
)

SYSTEM_BY_KIND = {k: s for _, k, s in PREFIXES}
SYSTEM_BY_KIND["support_attachment"] = "support_platform"


def kind_of_resource(resource_id: str) -> str | None:
    for prefix, kind, _ in PREFIXES:
        if resource_id.startswith(prefix):
            return kind
    return None


def system_of_kind(kind: str) -> str:
    return SYSTEM_BY_KIND[kind]


@dataclass
class Obs:
    """One observation of one resource inside one evidence file."""

    file_id: str
    resource_id: str
    kind: str
    system_id: str
    observed_at: datetime | None = None
    store: str = ""            # table / collection / service the record came from
    fields: dict[str, Any] = field(default_factory=dict)
    # identifier tokens that tie the record to a person
    emails: set[str] = field(default_factory=set)
    users: set[str] = field(default_factory=set)
    phones: set[str] = field(default_factory=set)
    hashes: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)

    def tokens(self) -> set[str]:
        return self.emails | self.users | self.phones | self.hashes

    # ---- state helpers -------------------------------------------------
    def has_direct_identifier(self) -> bool:
        return bool(self.emails or self.phones or self.hashes or self.names)


def add_text_tokens(obs: Obs, text: str | None, *, users: bool = True) -> None:
    """Harvest identifier-like tokens from a free-text field."""
    if not text:
        return
    for e in EMAIL_RE.findall(text):
        obs.emails.add(norm_email(e))
    for h in HASH_RE.findall(text):
        obs.hashes.add(h.lower())
    if users:
        for u in USER_RE.findall(text):
            obs.users.add(u)


def add_value(obs: Obs, key: str, value: Any) -> None:
    """Classify a scalar field into the right identifier bucket."""
    if value in (None, "", "null", "None"):
        return
    if not isinstance(value, str):
        return
    k = key.lower()
    v = value.strip()
    if "hash" in k:
        obs.hashes.add(v.lower())
    elif "phone" in k:
        obs.phones.add(norm_phone(v))
    elif ("name" in k) and "connector" not in k and "index" not in k and "file" not in k:
        obs.names.add(v)
    elif any(t in k for t in ("email", "selector", "key", "subject", "owner", "customer_reference",
                              "user_id", "reference")):
        if USER_RE.fullmatch(v):
            obs.users.add(v)
        else:
            add_text_tokens(obs, v)
    else:
        add_text_tokens(obs, v, users=False)


def truthy(v: Any) -> bool | None:
    if isinstance(v, bool):
        return v
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "y", "enabled", "active"):
        return True
    if s in ("0", "false", "no", "n", "disabled", "inactive", "stopped"):
        return False
    return None

"""Identity resolution: request e-mail -> user_id plus every known identifier.

The request e-mail may be a *historical* address, so we walk
``user_identities.csv`` (current values) and ``user_audit_log.csv``
(old/new values) in both directions. Only audit entries at or before
``audit_at`` are honoured.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from .loaders import Dataset, Request

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
HASH_RE = re.compile(r"\b[0-9a-f]{64}\b")
USER_RE = re.compile(r"\buser_\d+\b")


def norm_email(value: str) -> str:
    return value.strip().lower()


def norm_phone(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def email_hash(email: str) -> str:
    return hashlib.sha256(norm_email(email).encode()).hexdigest()


@dataclass
class Profile:
    """All identifiers that belong to one data subject."""

    user_id: str | None
    name: str = ""
    emails: set[str] = field(default_factory=set)
    phones: set[str] = field(default_factory=set)  # digits only
    hashes: set[str] = field(default_factory=set)
    request_email: str = ""

    def tokens(self) -> set[str]:
        out = set(self.emails) | set(self.phones) | set(self.hashes)
        if self.user_id:
            out.add(self.user_id)
        return out


class IdentityResolver:
    def __init__(self, ds: Dataset):
        self.ds = ds
        self.by_user = {i.user_id: i for i in ds.identities}
        self.audit_by_user: dict[str, list] = defaultdict(list)
        for a in ds.audit_log:
            self.audit_by_user[a.user_id].append(a)
        self.user_by_email: dict[str, set[str]] = defaultdict(set)
        for i in ds.identities:
            self.user_by_email[norm_email(i.email)].add(i.user_id)
        for a in ds.audit_log:
            if a.field_name == "email":
                self.user_by_email[norm_email(a.old_value)].add(a.user_id)
                self.user_by_email[norm_email(a.new_value)].add(a.user_id)

    def resolve(self, req: Request) -> Profile:
        email = norm_email(req.email)
        users = sorted(self.user_by_email.get(email, ()))
        if not users:
            h = email_hash(email)
            users = sorted(i.user_id for i in self.ds.identities if i.email_hash == h)
        profile = Profile(user_id=users[0] if users else None, request_email=email)
        profile.emails.add(email)
        profile.hashes.add(email_hash(email))
        if profile.user_id is None:
            return profile
        self._collect(profile, req.audit_at)
        return profile

    def _collect(self, profile: Profile, audit_at: datetime | None) -> None:
        ident = self.by_user[profile.user_id]
        profile.name = ident.name
        profile.emails.add(norm_email(ident.email))
        profile.hashes.add(ident.email_hash)
        if ident.phone:
            profile.phones.add(norm_phone(ident.phone))
        for a in self.audit_by_user.get(profile.user_id, []):
            if audit_at and a.event_time and a.event_time > audit_at:
                continue
            for v in (a.old_value, a.new_value):
                if a.field_name == "email":
                    profile.emails.add(norm_email(v))
                    profile.hashes.add(email_hash(v))
                elif a.field_name == "email_hash":
                    profile.hashes.add(v.strip().lower())
                elif a.field_name == "phone":
                    profile.phones.add(norm_phone(v))


def tokens_in_text(text: str) -> dict[str, set[str]]:
    """Extract identifier-like tokens from arbitrary text."""
    return {
        "emails": {norm_email(e) for e in EMAIL_RE.findall(text)},
        "hashes": {h.lower() for h in HASH_RE.findall(text)},
        "users": set(USER_RE.findall(text)),
        "phones": {
            norm_phone(p) for p in re.findall(r"\+\d[\d ()\-]{7,}\d", text)
        },
    }

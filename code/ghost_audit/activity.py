"""System-activity helpers: resource index, catalog links, time lattice."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from .identity import EMAIL_RE, USER_RE, norm_email
from .loaders import Activity, Dataset

LINK_LABEL = re.compile(r"linked\s+\S+\s+\(([^)]*)\)|confirmed\s+\S+\s+\(([^)]*)\)")


def catalog_links(ds: Dataset) -> dict[str, dict]:
    """resource_id -> {emails, users, label, time} from LINK_RESOURCE_IDENTITY rows."""
    out: dict[str, dict] = {}
    for a in ds.activity:
        if a.event_type != "LINK_RESOURCE_IDENTITY":
            continue
        m = LINK_LABEL.search(a.details)
        label = (m.group(1) or m.group(2)) if m else ""
        out[a.resource_id] = {
            "emails": {norm_email(e) for e in EMAIL_RE.findall(a.details)},
            "users": set(USER_RE.findall(a.details)),
            "label": label,
            "time": a.event_time,
            "system": a.target_system,
            "activity_id": a.activity_id,
        }
    return out


@dataclass
class ActivityIndex:
    by_resource: dict[str, list[Activity]] = field(default_factory=lambda: defaultdict(list))
    all: list[Activity] = field(default_factory=list)

    @classmethod
    def build(cls, ds: Dataset) -> "ActivityIndex":
        idx = cls(all=list(ds.activity))
        for a in ds.activity:
            idx.by_resource[a.resource_id].append(a)
        return idx

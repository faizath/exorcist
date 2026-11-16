"""Turn reconstructed resource states into ordered audit steps."""
from __future__ import annotations

import json
from dataclasses import dataclass

PHASE_ORDER = ["FINDING", "REMEDIATION", "VERIFICATION"]
OP_ORDER = {
    "FINDING": ["REPORT_REMAINING_RECORD", "REPORT_EXPOSED_PII", "REPORT_ACTIVE_DATA_FLOW", "REPORT_RESTORE_RISK"],
    "REMEDIATION": ["DISABLE_DATA_FLOW", "BLOCK_RESTORE", "DELETE_RECORD", "REDACT_RECORD", "ANONYMIZE_RECORD"],
    "VERIFICATION": ["VERIFY_RECORD_ABSENT", "VERIFY_RECORD_PRESENT", "VERIFY_RECORD_REDACTED",
                     "VERIFY_RECORD_ANONYMIZED", "VERIFY_DATA_FLOW_DISABLED", "VERIFY_RESTORE_BLOCKED"],
}
OP_STATE = {
    "REPORT_REMAINING_RECORD": "PRESENT", "REPORT_EXPOSED_PII": "PRESENT",
    "REPORT_ACTIVE_DATA_FLOW": "ACTIVE", "REPORT_RESTORE_RISK": "ACTIVE",
    "DISABLE_DATA_FLOW": "DISABLED", "BLOCK_RESTORE": "BLOCKED", "DELETE_RECORD": "ABSENT",
    "REDACT_RECORD": "REDACTED", "ANONYMIZE_RECORD": "ANONYMIZED",
    "VERIFY_RECORD_ABSENT": "ABSENT", "VERIFY_RECORD_PRESENT": "PRESENT",
    "VERIFY_RECORD_REDACTED": "REDACTED", "VERIFY_RECORD_ANONYMIZED": "ANONYMIZED",
    "VERIFY_DATA_FLOW_DISABLED": "DISABLED", "VERIFY_RESTORE_BLOCKED": "BLOCKED",
}
OP_PHASE = {op: ph for ph, ops in OP_ORDER.items() for op in ops}
FIELDS = ["step_no", "phase", "system_id", "resource_id", "operation", "state", "evidence_id"]

# kind -> (finding op, remediation op, verification op when clean/after fix)
POLICY = {
    "delete": ("REPORT_REMAINING_RECORD", "DELETE_RECORD", "VERIFY_RECORD_ABSENT"),
    "redact": ("REPORT_EXPOSED_PII", "REDACT_RECORD", "VERIFY_RECORD_REDACTED"),
    "anonymize": ("REPORT_EXPOSED_PII", "ANONYMIZE_RECORD", "VERIFY_RECORD_ANONYMIZED"),
    "disable": ("REPORT_ACTIVE_DATA_FLOW", "DISABLE_DATA_FLOW", "VERIFY_DATA_FLOW_DISABLED"),
    "block": ("REPORT_RESTORE_RISK", "BLOCK_RESTORE", "VERIFY_RESTORE_BLOCKED"),
    "retain": (None, None, "VERIFY_RECORD_PRESENT"),
}
KIND_POLICY = {
    "account": "delete", "search": "delete", "export": "delete", "marketing": "delete",
    "support_attachment": "delete", "object": "delete", "cache": "delete",
    "support_message": "redact", "email_log": "redact", "tombstone": "redact",
    "analytics": "anonymize", "connector": "disable", "backup": "block",
    "audit": "retain", "legal": "retain",
}


@dataclass
class Item:
    """One resource with its audited condition."""
    system_id: str
    resource_id: str
    kind: str
    needs_fix: bool          # a finding exists (record present / PII exposed / flow active / restorable)
    evidence_id: str
    retained: bool = True    # for retain kinds: still validly retained


def build_steps(items: list[Item]) -> list[dict]:
    raw: list[tuple] = []
    for it in items:
        pol = POLICY[KIND_POLICY[it.kind]]
        f_op, r_op, v_op = pol
        if it.kind in ("audit", "legal"):
            if it.retained:
                raw.append(("VERIFICATION", v_op, it.system_id, it.resource_id, it.evidence_id))
            continue
        if it.needs_fix:
            raw.append(("FINDING", f_op, it.system_id, it.resource_id, it.evidence_id))
            raw.append(("REMEDIATION", r_op, it.system_id, it.resource_id, ""))
            raw.append(("VERIFICATION", v_op, it.system_id, it.resource_id, ""))
        else:
            raw.append(("VERIFICATION", v_op, it.system_id, it.resource_id, it.evidence_id))
    if any(r[0] == "FINDING" for r in raw):
        # once a finding exists the verification is the planned post-fix state,
        # not something observed in an evidence file
        raw = [(p, o, s, r, "" if p == "VERIFICATION" else e) for p, o, s, r, e in raw]
    raw = sorted(set(raw), key=lambda r: (PHASE_ORDER.index(r[0]), OP_ORDER[r[0]].index(r[1]), r[2], r[3]))
    steps = []
    for i, (phase, op, sysid, rid, ev) in enumerate(raw, 1):
        steps.append({"step_no": i, "phase": phase, "system_id": sysid, "resource_id": rid,
                      "operation": op, "state": OP_STATE[op], "evidence_id": ev})
    return steps


def has_finding(steps: list[dict]) -> bool:
    return any(s["phase"] == "FINDING" for s in steps)


def dumps(steps: list[dict]) -> str:
    return json.dumps(steps, separators=(",", ":"), ensure_ascii=False)

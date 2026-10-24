"""Schema checks for the output file (also usable as ``python -m ghost_audit.validate``)."""
from __future__ import annotations

import csv
import json
import sys

from .steps import FIELDS, OP_ORDER, OP_PHASE, OP_STATE, PHASE_ORDER

STATUSES = {"COMPLETE", "INCOMPLETE", "NOT_APPLICABLE"}


def validate_rows(rows) -> list[str]:
    errs: list[str] = []
    for cid, status, steps_json in rows:
        if status not in STATUSES:
            errs.append(f"{cid}: bad status {status!r}")
        try:
            steps = json.loads(steps_json)
        except ValueError as exc:
            errs.append(f"{cid}: invalid JSON ({exc})")
            continue
        if status == "NOT_APPLICABLE" and steps:
            errs.append(f"{cid}: NOT_APPLICABLE must have no steps")
        last = (-1, -1, "", "")
        phases = set()
        for i, s in enumerate(steps, 1):
            if list(s.keys()) != FIELDS and set(s) != set(FIELDS):
                errs.append(f"{cid}: step {i} has wrong keys {sorted(s)}")
                continue
            if s["step_no"] != i:
                errs.append(f"{cid}: step_no {s['step_no']} != {i}")
            op = s["operation"]
            if op not in OP_PHASE or OP_PHASE[op] != s["phase"] or OP_STATE[op] != s["state"]:
                errs.append(f"{cid}: step {i} inconsistent op/phase/state")
                continue
            phases.add(s["phase"])
            key = (PHASE_ORDER.index(s["phase"]), OP_ORDER[s["phase"]].index(op), s["system_id"], s["resource_id"])
            if key < last:
                errs.append(f"{cid}: step {i} out of order")
            last = key
            if s["phase"] == "FINDING" and not s["evidence_id"]:
                errs.append(f"{cid}: finding without evidence_id")
            if s["phase"] == "REMEDIATION" and s["evidence_id"]:
                errs.append(f"{cid}: remediation with evidence_id")
            if status == "COMPLETE" and (s["phase"] != "VERIFICATION" or not s["evidence_id"]):
                errs.append(f"{cid}: COMPLETE step {i} must be evidenced verification")
            if status == "INCOMPLETE" and s["phase"] == "VERIFICATION" and s["evidence_id"]:
                errs.append(f"{cid}: INCOMPLETE verification with evidence_id")
        if status == "INCOMPLETE" and "FINDING" not in phases:
            errs.append(f"{cid}: INCOMPLETE without finding")
    ids = [r[0] for r in rows]
    if len(set(ids)) != len(ids):
        errs.append("duplicate case ids")
    return errs


def main(argv=None) -> int:
    path = (argv or sys.argv[1:] or ["output.csv"])[0]
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        rows = [(r["case_id"], r["deletion_status"], r["steps_json"]) for r in reader]
    errs = validate_rows(rows)
    print(f"{len(rows)} rows, {len(errs)} problems")
    for e in errs[:20]:
        print(" ", e)
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())

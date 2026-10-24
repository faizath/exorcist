"""Evaluate the audit agent against dataset/sample_output.csv.

Usage: python code/evaluation/main.py [--dataset DIR] [--extra DIR] [--verbose]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from ghost_audit.solver import Context, solve_all  # noqa: E402
from ghost_audit.loaders import load_dataset  # noqa: E402
from ghost_audit.steps import FIELDS  # noqa: E402


def key(s):
    return (s["phase"], s["operation"], s["system_id"], s["resource_id"])


def compare(exp_steps, got_steps):
    """Return (steps matched, fields matched, field total, sequence equal)."""
    exp = {key(s): s for s in exp_steps}
    got = {key(s): s for s in got_steps}
    matched = [k for k in exp if k in got]
    fields_ok = sum(1 for k in matched for f in FIELDS if exp[k].get(f) == got[k].get(f))
    seq_ok = [key(s) for s in exp_steps] == [key(s) for s in got_steps]
    return len(matched), fields_ok, seq_ok


def evaluate(pred: dict, expected: dict, verbose=False):
    n = len(expected)
    status_ok = 0
    exp_total = got_total = matched_total = field_ok = field_total = seq_ok = full_ok = 0
    failures = []
    for cid, (est, esteps) in expected.items():
        gst, gsteps = pred.get(cid, ("MISSING", []))
        status_ok += est == gst
        m, fo, sq = compare(esteps, gsteps)
        exp_total += len(esteps)
        got_total += len(gsteps)
        matched_total += m
        field_ok += fo
        field_total += len(esteps) * len(FIELDS)
        seq_ok += sq
        exact = est == gst and esteps == gsteps
        full_ok += exact
        if not exact:
            failures.append((cid, est, gst, esteps, gsteps))
    prec = matched_total / got_total if got_total else 1.0
    rec = matched_total / exp_total if exp_total else 1.0
    res = {
        "cases": n,
        "status_accuracy": status_ok / n,
        "step_precision": prec,
        "step_recall": rec,
        "step_f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
        "field_accuracy": field_ok / field_total if field_total else 1.0,
        "sequence_accuracy": seq_ok / n,
        "exact_case_accuracy": full_ok / n,
    }
    if verbose:
        for cid, est, gst, esteps, gsteps in failures:
            print(f"--- {cid}: expected {est} got {gst}")
            ek = {key(s): s for s in esteps}
            gk = {key(s): s for s in gsteps}
            for k in ek:
                if k not in gk:
                    print("   MISSING", k, ek[k]["evidence_id"])
                elif ek[k] != {**gk[k], "step_no": ek[k]["step_no"]} and any(ek[k][f] != gk[k][f] for f in FIELDS if f != "step_no"):
                    print("   DIFF   ", k, {f: (ek[k][f], gk[k][f]) for f in FIELDS if ek[k][f] != gk[k][f]})
            for k in gk:
                if k not in ek:
                    print("   EXTRA  ", k, gk[k]["evidence_id"])
    return res


def read_expected(path: Path):
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[r["case_id"]] = (r["deletion_status"], json.loads(r["steps_json"]))
    return out


def run_requests(ds_root: Path, requests_csv: Path):
    ds = load_dataset(ds_root, requests_csv)
    ctx = Context.build(ds)
    return solve_all(ctx, ds.requests)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(ROOT / "dataset"))
    ap.add_argument("--extra", default=str(Path(__file__).parent / "extra_cases"))
    ap.add_argument("--verbose", "-v", action="store_true")
    a = ap.parse_args(argv)
    ds_root = Path(a.dataset)
    pred = run_requests(ds_root, ds_root / "sample_deletion_requests.csv")
    expected = read_expected(ds_root / "sample_output.csv")
    print("== sample set (dataset/sample_deletion_requests.csv)")
    res = evaluate(pred, expected, a.verbose)
    for k, v in res.items():
        print(f"{k:22s} {v:.4f}" if isinstance(v, float) else f"{k:22s} {v}")
    extra = Path(a.extra)
    if (extra / "requests.csv").exists():
        pred2 = run_requests(ds_root, extra / "requests.csv")
        exp2 = read_expected(extra / "expected_output.csv")
        print("== extra hand-made cases")
        res2 = evaluate(pred2, exp2, a.verbose)
        for k, v in res2.items():
            print(f"{k:22s} {v:.4f}" if isinstance(v, float) else f"{k:22s} {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

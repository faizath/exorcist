"""Command line interface: ``python code/main.py [--dataset DIR] [--output FILE]``."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

from .loaders import load_dataset
from .solver import Context, solve_all
from .steps import dumps
from .validate import validate_rows

REPO = Path(__file__).resolve().parents[2]


def case_sort_key(case_id: str):
    head, _, tail = case_id.rpartition("_")
    return (head, int(tail)) if tail.isdigit() else (case_id, 0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Exorcist: ghost-data deletion-audit agent")
    p.add_argument("--dataset", type=Path, default=REPO / "dataset")
    p.add_argument("--requests", type=Path, default=None,
                   help="requests CSV (default: <dataset>/deletion_requests.csv)")
    p.add_argument("--output", type=Path, default=REPO / "output.csv")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ds = load_dataset(args.dataset, args.requests)
    ctx = Context.build(ds)
    results = solve_all(ctx, ds.requests)
    rows = [(cid, st, dumps(steps)) for cid, (st, steps) in
            sorted(results.items(), key=lambda kv: case_sort_key(kv[0]))]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "deletion_status", "steps_json"])
        w.writerows(rows)
    problems = validate_rows(rows)
    print(f"wrote {len(rows)} rows to {args.output}")
    print("status distribution:", dict(Counter(r[1] for r in rows)))
    if problems:
        print(f"{len(problems)} schema problems, first: {problems[:3]}")
        return 1
    return 0

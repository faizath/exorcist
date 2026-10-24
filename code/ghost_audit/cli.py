"""Command line interface (filled in as the pipeline grows)."""
from __future__ import annotations

import argparse
from pathlib import Path

from .loaders import load_dataset

REPO = Path(__file__).resolve().parents[2]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Ghost Data deletion-audit agent")
    p.add_argument("--dataset", type=Path, default=REPO / "dataset")
    p.add_argument("--requests", type=Path, default=None,
                   help="requests CSV (default: <dataset>/deletion_requests.csv)")
    p.add_argument("--output", type=Path, default=REPO / "output.csv")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ds = load_dataset(args.dataset, args.requests)
    print(f"loaded {len(ds.requests)} requests, {len(ds.activity)} activity rows, "
          f"{len(ds.evidence)} evidence files")
    return 0

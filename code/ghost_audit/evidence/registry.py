"""Load the whole evidence folder into per-file observation lists."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..loaders import Dataset, EvidenceFile
from .docs import image_text, parse_doc_text, pdf_text
from .logs import parse_log_file
from .model import Obs
from .records import parse_json_file, parse_sql_file, parse_text_ledger


@dataclass
class LoadedFile:
    meta: EvidenceFile
    obs: list[Obs] = field(default_factory=list)
    systems: set[str] = field(default_factory=set)   # systems whose state this file covers


def covered_systems(obs: list[Obs], path: Path) -> set[str]:
    return {o.system_id for o in obs}


def load_evidence(ds: Dataset, links: dict | None = None) -> dict[str, LoadedFile]:
    out: dict[str, LoadedFile] = {}
    links = links or {}
    known = {i.email.lower() for i in ds.identities}
    for meta in ds.evidence:
        path = ds.root / meta.file_path
        lf = LoadedFile(meta=meta)
        if not path.exists():
            out[meta.file_id] = lf
            continue
        suffix = path.suffix.lower()
        try:
            if suffix == ".log":
                lf.obs = parse_log_file(path, meta.file_id, meta.captured_at)
            elif suffix == ".json":
                lf.obs = parse_json_file(path, meta.file_id, meta.captured_at)
            elif suffix == ".sql":
                lf.obs = parse_sql_file(path, meta.file_id, meta.captured_at)
            elif suffix == ".txt":
                lf.obs = parse_text_ledger(path, meta.file_id, meta.captured_at)
            elif suffix == ".pdf":
                lf.obs = parse_doc_text(meta.file_id, pdf_text(path), meta.captured_at, links, is_pdf=True, known_emails=known)
            elif suffix in (".png", ".jpg", ".jpeg"):
                lf.obs = parse_doc_text(meta.file_id, image_text(path), meta.captured_at, links, is_pdf=False, known_emails=known)
        except Exception as exc:  # keep going; one bad file must not sink the run
            print(f"warning: failed to parse {meta.file_path}: {exc}")
        for o in lf.obs:
            if o.observed_at is None:
                o.observed_at = meta.captured_at
        lf.systems = covered_systems(lf.obs, path)
        out[meta.file_id] = lf
    return out

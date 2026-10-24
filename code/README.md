# Exorcist: ghost-data deletion-audit agent

Deterministic, rule-based agent that audits whether deleted users' data really
disappeared. It makes **no LLM calls** and needs no API keys.

## Setup

- Python 3.10+ (developed on 3.13). The core uses only the standard library.
- `pdftotext` (poppler-utils) is used to read the PDF evidence.
- OCR of the PNG evidence uses RapidOCR. The OCR text of every image shipped in
  the dataset is cached in `code/cache/ocr/`, so the pipeline runs without it.
  Install it only for new or changed images:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r code/requirements.txt
```

## Run

From the repository root:

```bash
python code/main.py                 # reads dataset/, writes output.csv (518 rows)
python code/main.py --dataset dataset --output output.csv
python -m ghost_audit.validate output.csv   # run from code/: schema check
python code/evaluation/main.py      # sample accuracy + hand-made extra cases
python code/evaluation/main.py -v   # also list every differing step
```

## How it works

1. `loaders.py` / `identity.py`: read the CSVs and resolve the subject's current
   and historical identifiers (email, user id, phone, email hash).
2. `evidence/`: normalise logs, JSON, SQL, ledgers, PDFs and screenshots into
   observations of resources (`Obs`). Only files captured at or before `audit_at`
   count.
3. `solver.py`: pick the evidence file that describes the subject (the
   *carrier*), link records without an identifier through the activity-log
   time lattice (`lattice.py`), then derive the state of each resource (`states.py`).
4. `steps.py`: apply `deletion_rules.csv` (delete / redact / anonymize / retain /
   block restore) and emit FINDING, REMEDIATION and VERIFICATION steps in the
   required order.
5. `intent.py`: multilingual, negation-aware check that a deletion was requested;
   otherwise the case is `NOT_APPLICABLE` with `[]`.
6. `validate.py`: schema and ordering check of the output file.

Rows are written in numeric `case_id` order, with compact JSON in `steps_json`.
Nothing is hardcoded per case; organizer-only files are not used.

See `code/evaluation/evaluation_report.md` and `usage_report.md`.

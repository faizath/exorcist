# Evaluation report

Run with `python code/evaluation/main.py` (add `-v` for per-step diffs).
A step is matched on (phase, operation, system_id, resource_id); field accuracy
also compares `state` and `evidence_id`; sequence accuracy requires the exact
ordered step list.

## Sample set (`dataset/sample_deletion_requests.csv`, 32 cases)

| Metric | Value |
| --- | --- |
| Status accuracy | 1.0000 |
| Step precision | 1.0000 |
| Step recall | 0.9793 |
| Step F1 | 0.9895 |
| Field accuracy | 0.9763 |
| Sequence accuracy | 0.9063 |
| Exact-case accuracy | 0.9063 |

## Extra hand-made cases (`code/evaluation/extra_cases/`)

| Case | Idea | Expected |
| --- | --- | --- |
| extra_01 | German request for the subject of sample case_08 | same steps as case_08 |
| extra_02 | Japanese request for the subject of sample case_06 | same steps as case_06 |
| extra_03 | Portuguese request for the subject of sample case_11 (14 steps) | same steps as case_11 |
| extra_04 | "update my display name, do not delete anything" for a subject with no deletion trail | `NOT_APPLICABLE`, `[]` |

Result: 4/4 exact (status, step, field and sequence accuracy all 1.0). They show
the verdict does not depend on the language and that negated deletion wording
is not acted on.

## Failures found on the sample

- case_18 `audit_record_6645` and case_20 `audit_record_5569`: the retained audit
  records appear nowhere in any evidence file, so they cannot be derived.
- case_04 `account_004` / `analytics_901`: a hand-made case with no activity
  anchor and no identifier in the evidence.

## Improvements made while testing

- Page text without ids now uses the data-catalog link rows to find resources.
- NOT_FOUND ledger rows are treated as absent.
- Log traces propagate lookup keys to the "completed" line that holds the
  resource id.
- Only the newest evidence file about a subject is used (stale files had added
  false resources, case_17).
- Tokenless records are linked by the deterministic timing of the activity log
  and assigned globally, scored by what the evidence confirms.
- Retention records are linked by subject reference from any log event at or
  before `audit_at`; citing an evidence file captured after `audit_at` is avoided.
- Support records that only had a DELETE_RECORD event are attachments (delete,
  not redact).
- Screenshots whose persona is not a known user no longer override the catalog
  link (e.g. `marketing_001`).
- Non-deletion requests are detected from wording plus the deletion trail.

## Full dataset (518 cases)

358 INCOMPLETE, 150 COMPLETE, 10 NOT_APPLICABLE (case_533..case_542, the ten
cases with CLASSIFY_REQUEST "non-deletion" rows). `python -m ghost_audit.validate
output.csv` (run from `code/`) reports 0 problems. No ground truth is available
for these rows, so they are not scored locally.

## Known weak spots

Screenshot and PDF cases depend on OCR text; some records are linked by timing
only; "expired" exports and legal-hold registers without ids are not modelled.

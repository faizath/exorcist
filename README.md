<div align="center">

<img src="assets/logo.png" alt="Exorcist logo" width="100%">

# 👻 Exorcist

**Deterministic ghost-data deletion-audit agent**

Audits user deletion requests across logs, JSON exports, SQL dumps, PDFs, and screenshots with zero LLM calls and strict point-in-time cutoffs.

[![Demo](https://img.shields.io/badge/Demo-Google_Drive-4285F4?style=for-the-badge&logo=googledrive&logoColor=white)](https://drive.google.com/file/d/1ITIh1hID6hCznoljjddKqDb5Y576ZuN-/preview)

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-In--Memory-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![RapidOCR](https://img.shields.io/badge/RapidOCR-ONNX_Cache-005CED?style=for-the-badge&logo=onnx&logoColor=white)
![JSON](https://img.shields.io/badge/JSON-Ordered_Steps-24292F?style=for-the-badge&logo=json&logoColor=white)
![Zero LLM](https://img.shields.io/badge/Zero_LLM-Offline_Stdlib-6366F1?style=for-the-badge)

</div>

---

## 🎬 Demo

<div align="center">
  <a href="https://drive.google.com/file/d/1ITIh1hID6hCznoljjddKqDb5Y576ZuN-/preview">
    <img src="assets/exorcist.webp" alt="Exorcist demo" width="100%">
  </a>
  <br>
  <sub>▶ Click to watch the full demo on Google Drive</sub>
</div>

---

## 🔍 What is Exorcist?

**Exorcist** is a deterministic, rule-based deletion-audit agent that verifies whether deleted
users' personal data actually disappeared across downstream systems instead of trusting internal
workflow statuses. Point `main.py` at a dataset of deletion requests, identity tables, operational
activity logs, policy rules, and multi-format evidence files, and it emits one audited row per
request in `output.csv` — classifying each case as `COMPLETE`, `INCOMPLETE`, or `NOT_APPLICABLE`
with canonically ordered `FINDING`, `REMEDIATION`, and `VERIFICATION` steps.

Underneath, Exorcist runs entirely offline on the Python 3.10+ standard library with zero LLM calls
and zero API keys (`pdftotext` extracts PDF text and hash-cached RapidOCR outputs in `cache/ocr/`
cover UI screenshots). It resolves each subject's current and historical identifiers (`user_id`,
emails, phones, and SHA-256 email hashes) strictly at or before `audit_at`, screens out
non-deletion and marketing-only messages with a multilingual negation-aware filter, normalizes
service logs, JSON snapshots, SQLite-executed `.sql` dumps, ledgers, PDFs, and screenshots into
unified resource observations, links tokenless records through a deterministic activity-log time
lattice, and validates every emitted step against the output schema in about one second for all 518
cases.

### 🎯 Built for

**[HackerRank Orchestrate — October 2026](https://www.hackerrank.com/contests/hackerrank-orchestrate-october26/challenges/ghost-data-still-exists/leaderboard)** is a global 24-hour individual AI-agent hackathon organized by HackerRank as part of its monthly Orchestrate series. Participants independently design, build, and submit an autonomous agent and evaluator for a real-world engineering brief — in the October 2026 edition, **Ghost Data Still Exists** — followed by a 30-minute voice-based AI interview, with submissions evaluated across four weighted signals: **Code ZIP (30%)**, **Output CSV (30%)**, **AI Interview (30%)**, and **AI Chat Transcript (10%)**.

Exorcist was built for this hackathon under the *Ghost Data Still Exists* challenge — combining point-in-time identity resolution, multi-format evidence extraction, a deterministic activity-log time lattice, and policy-driven step validation to audit 518 user deletion requests without trusting self-reported workflow statuses.

---

## 🏆 Achievement

### 🥉 Bronze Medalist (#570 / 4,094 · Top 14%) — [HackerRank Orchestrate October 2026](https://www.hackerrank.com/contests/hackerrank-orchestrate-october26/challenges/ghost-data-still-exists/leaderboard)

Placed **#570 out of 4,094 participants** (Bronze Medalist, Top 14%) in the October 2026 edition
with a fully deterministic, zero-LLM pipeline — achieving **100.0% status accuracy**, **1.0000 step
precision**, and **0.9895 step F1** on the 32 worked sample cases, **4 / 4 exact matches** across
German, Japanese, Portuguese, and negated-English test cases, and **518 / 518** schema-valid rows
in ~1 second with zero API cost.

<div align="center">
  <img src="assets/orchestrate-oct26.png" alt="Exorcist at HackerRank Orchestrate October 2026" width="600">
  <p><em>HackerRank Orchestrate October 2026 verified achievement certificate — Final Rank #570 / 4,094</em></p>
</div>

---

## ❓ Problem → 💡 Solution

| ❓ Problem | 💡 How Exorcist solves it |
|---|---|
| **Untrusted workflow claims and post-cutoff leakage** — Internal dashboards report deletions as `COMPLETE` while PII persists in secondary stores, and naive queries leak evidence or identity edits recorded after `audit_at`. | **Cutoff-enforced identity and carrier selection** — `identity.py` resolves current and historical emails, phones, `user_id`s, and SHA-256 email hashes strictly `<= audit_at`, while `solver.py` selects only observations captured at or before `audit_at`. |
| **Fragmented evidence across 6 formats and split log traces** — Residual records hide across service logs, JSON snapshots, SQL dumps, ledgers, PDFs, and screenshots, with lookup identifiers often separated from resource IDs across log lines. | **Unified observation normalizers** — `evidence/logs.py` parses 6 log dialects and propagates tokens across matching `trace_id`s, `evidence/records.py` loads `.sql` snapshots into in-memory SQLite, and `evidence/docs.py` combines `pdftotext`, hash-cached RapidOCR (`cache/ocr/`), and `LINK_RESOURCE_IDENTITY` catalog links. |
| **Tokenless records invisible to identifier search** — Absent accounts and properly anonymized analytics profiles carry no email or `user_id`, and `system_activity.csv` has no `case_id` column. | **Deterministic activity-log time lattice** — `lattice.py` reconstructs fast ("success") and slow ("failure") pipeline schedules anchored on account `DELETE_RECORD` events, and `solver.py` performs global greedy margin-based 1-to-1 anchor assignment. |
| **Multilingual non-deletions and strict remediation ordering** — Requests arrive in multiple languages, include negated non-deletion wording, and require policy-specific actions (`delete`, `redact`, `anonymize`, `disable`, `block`, `retain`) in canonical order. | **Negation-aware intent filter and schema validator** — `intent.py` routes non-deletion and marketing-only requests to `NOT_APPLICABLE` (`[]`), `steps.py` emits canonically ordered `FINDING`, `REMEDIATION`, and `VERIFICATION` steps across 14 resource kinds, and `validate.py` verifies all schema and `evidence_id` invariants. |

---

## 📸 Screenshots

<table>
<tr>
<td width="50%" align="center"><b>Full 518-case audit &amp; schema validation</b><br><br><img src="assets/screenshots/1.webp" alt="Terminal output running main.py on 518 deletion requests (358 INCOMPLETE, 150 COMPLETE, 10 NOT_APPLICABLE), passing ghost_audit.validate with 0 problems, and summarizing multi-system case coverage" width="100%"></td>
<td width="50%" align="center"><b>Sample &amp; multilingual evaluation run</b><br><br><img src="assets/screenshots/2.webp" alt="Verbose output of evaluation/main.py -v showing 1.0000 status accuracy, 1.0000 step precision, and 0.9895 step F1 across 32 sample cases plus 4 of 4 exact matches on multilingual and negation extra cases" width="100%"></td>
</tr>
<tr>
<td width="50%" align="center"><b>Evaluation &amp; deletion-audit scorecard</b><br><br><img src="assets/screenshots/3.webp" alt="Evaluation report card summarizing 100.0% status accuracy, 0.9895 step F1, 90.63% exact-case match on 32 samples, 4 of 4 German, Japanese, Portuguese, and negated-English cases, and 0 errors across 518 cases" width="100%"></td>
<td width="50%" align="center"><b>Zero-LLM runtime &amp; emitted audit steps</b><br><br><img src="assets/screenshots/4.webp" alt="Split card pairing Exorcist's zero-LLM, $0 USD, ~1 second offline runtime table with real FINDING, REMEDIATION, and VERIFICATION steps_json output for case_33" width="100%"></td>
</tr>
</table>

---

## 📦 Repository

| Repository | Description | Tech Stack | Deployment |
|---|---|---|---|
| [**exorcist**](https://github.com/faizath/exorcist) | Deterministic, zero-LLM ghost-data deletion-audit agent with multi-format evidence parsers, activity-log time lattice, multilingual intent filter, and schema validator. | Python · SQLite · RapidOCR · Poppler · JSON | — |

---

<div align="center">
<sub>© 2026 Faiz Atharrahman</sub>
</div>

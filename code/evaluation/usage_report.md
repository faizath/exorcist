# Usage report

| Item | Value |
| --- | --- |
| LLM calls | 0 |
| LLM providers / models | none |
| Input / output tokens | 0 / 0 |
| API cost | 0 USD |
| API keys required | none |

The agent is fully deterministic: regular expressions, a rule table and a time
lattice over the activity log. There is no network access at run time.

Non-LLM tooling:

- `pdftotext` (poppler-utils) extracts text from PDF evidence.
- RapidOCR (`rapidocr-onnxruntime`, local ONNX models) read the 11 PNG
  screenshots. The recognised text is cached in `code/cache/ocr/` so a run does
  not need the OCR package.

Wall time: about 1 second for the 518 requests with the cache populated.

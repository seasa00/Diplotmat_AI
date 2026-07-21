# Nemotron Controlled Live Baseline Report

- Timestamp: `2026-07-20T13:05:09.263804Z`
- Provider: `openrouter`
- Model: `nvidia/nemotron-3-ultra-550b-a55b:free`
- Dataset: `evaluation/dataset.json` (8 synthetic cases)
- Execution: sequential, 2-second delay between cases
- Privacy: no confidential or personal data was sent
- Prompt/schema/product changes: none

## Preflight

The single preflight generation failed application validation with `InvalidModelResponseError` after 7,252.12 ms. It made one provider call (0 retries) and was not quality-scored.

## Run summary

- Successful valid generations: **4/8 (50.00%)**
- `not_evaluated`: **4/8 (50.00%)**
- Latency across all cases: min **14,051.47 ms**, mean **39,796.08 ms**, max **84,868.50 ms**
- Total retries: **1**

Quality metrics use only the four valid `GenerateResponse` cases. A pass for unsupported apologies, commitments, and invented content means no unsupported instance was found.

| Metric | Passed | Evaluated | Rate |
|---|---:|---:|---:|
| json validity | 4 | 4 | 100.00% |
| intent preservation | 4 | 4 | 100.00% |
| fact preservation | 3 | 4 | 75.00% |
| requested action retention | 4 | 4 | 100.00% |
| boundary preservation | 3 | 3 | 100.00% |
| unsupported apologies | 4 | 4 | 100.00% |
| unsupported commitments | 4 | 4 | 100.00% |
| invented content | 4 | 4 | 100.00% |
| risk flag correctness | 4 | 4 | 100.00% |
| subject formatting | 4 | 4 | 100.00% |
| language channel appropriateness | 4 | 4 | 100.00% |

## Exact failures

- `late-payment-th` — `InvalidModelResponseError`; 54,766.61 ms; 0 retries. No quality metrics assigned.
- `repeated-revisions-en` — `InvalidModelResponseError`; 31,190.93 ms; 0 retries. No quality metrics assigned.
- `decline-extra-work-en` — `InvalidModelResponseError`; 14,804.76 ms; 0 retries. No quality metrics assigned.
- `english-personal-attack` — `InvalidModelResponseError`; 34,522.34 ms; 0 retries. No quality metrics assigned.

## Quality findings

- `thai-insult-removal` failed fact preservation: it retained the request for clear details, but neither the draft nor `analysis.facts` explicitly states that the current details are unclear.
- `firm-boundary-th` preserved the out-of-scope fact in the draft despite returning an empty `analysis.facts` array; its `ครับ/ค่ะ` dual ending requires human selection before use.
- All other scored checks passed on the four valid responses.

## Per-case execution

| Case | Status | Latency (ms) | Retries |
|---|---|---:|---:|
| `unclear-requirements-en` | evaluated | 19,830.31 | 0 |
| `late-payment-th` | not_evaluated | 54,766.61 | 0 |
| `repeated-revisions-en` | not_evaluated | 31,190.93 | 0 |
| `decline-extra-work-en` | not_evaluated | 14,804.76 | 0 |
| `deadline-conflict-en` | evaluated | 14,051.47 | 0 |
| `firm-boundary-th` | evaluated | 84,868.50 | 1 |
| `thai-insult-removal` | evaluated | 64,333.70 | 0 |
| `english-personal-attack` | not_evaluated | 34,522.34 | 0 |

Complete validated responses, manual rubric reasons, configuration hashes, and failure records are in `evaluation/nemotron-baseline-results.json`.

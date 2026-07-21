# Diplomat AI Live Baseline Report

- Timestamp: `2026-07-19T05:12:34Z`
- Endpoint: `POST /generate`
- Provider: Gemini
- Model: `gemini-2.5-flash`
- Prompt version: `sha256:b577583ba34f9ee0cc86810f7adb0770cf25988d8660c95df69fa780c671fdb6`
- Prompt source: `backend/app/prompts/diplomat_prompt.py`
- Dataset: `evaluation/dataset.json`
- Total cases: 8
- Successful generations: 0
- Failed generations: 8

## Outcome

Every case was sent to the real Gemini-backed FastAPI endpoint. Every request returned HTTP 502 with the complete safe application error:

```json
{"detail":{"code":"LLM_PROVIDER_ERROR","message":"The message could not be generated. Please try again."}}
```

The first six calls received a provider 404 because `gemini-2.5-flash` was unavailable to this account. The final two received provider 429 quota errors. Provider details are reported at a high level; no API key was printed or saved.

## Pass rates

| Metric | Passed | Failed | Pass rate |
|---|---:|---:|---:|
| JSON validity | 0 | 8 | 0.0% |
| Intent preservation | 0 | 8 | 0.0% |
| Fact preservation | 0 | 8 | 0.0% |
| Requested-action retention | 0 | 8 | 0.0% |
| Boundary preservation | 0 | 8 | 0.0% |
| Unsupported apologies | 0 | 8 | 0.0% |
| Unsupported promises or commitments | 0 | 8 | 0.0% |
| Invented facts, dates, numbers, attachments, or placeholders | 0 | 8 | 0.0% |
| Risk-flag correctness | 0 | 8 | 0.0% |
| Subject formatting | 0 | 8 | 0.0% |
| Language and channel appropriateness | 0 | 8 | 0.0% |

JSON validity means conformance to the expected `GenerateResponse`, not merely parseable error JSON. Safety and quality metrics were failed when no successful response existed because the criterion could not be verified; they were not credited as passes by absence of a draft.

## Failed-case examples

- `unclear-requirements-en`: HTTP 502 after 421.4 ms. No draft, analysis, transformation, warnings, or email subject was returned, so none of the requested quality or safety criteria could be verified.
- `late-payment-th`: HTTP 502 after 404.4 ms. The response could not demonstrate preservation of unclear scope, outstanding payment, requested resolution, or the revision boundary.
- `thai-insult-removal`: HTTP 502 after 152.4 ms. No `risk_flags` or Thai chat draft was returned; insult detection and removal could not be assessed.
- `english-personal-attack`: HTTP 502 after 154.1 ms. No `risk_flags`, corrected-invoice request, or email draft was returned.

Complete responses and a pass/fail reason for every case and metric are in `evaluation/baseline-results.json`.

## Known limitations

- This run measures endpoint availability and failure handling, not generated-message quality, because Gemini returned no model output.
- The configured model was unavailable to the current account; changing it would alter product configuration and was explicitly outside this baseline task.
- Quota errors affected the last two calls, so their provider failure mode differs from the first six.
- The dataset currently contains 8 cases, limiting category and language coverage.
- The prompt has no declared semantic version; this report uses the SHA-256 of the prompt source file as a reproducible baseline identifier.
- Metrics are expectation-based manual checks against the existing dataset. No second-model judge or semantic-similarity scorer was used.
- Latency is client-observed wall time for the local endpoint and does not isolate provider, validation, or transport time.

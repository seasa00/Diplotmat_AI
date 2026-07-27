# Anchor Rewrite Fixed 12-Case Diagnostic

## Method

The fixed synthetic cases ran sequentially with `google/gemini-2.5-flash-lite`. Provider
errors, timeouts, and HTTP 429 were not retried. One shared correction call was
available. Sanitized evaluation artifacts were enabled; no prompts, drafts,
messages, or credentials are retained.

## Aggregate

- Attempted: 12/12
- Valid responses: 1
- Safely rejected: 11
- Valid response rate: 8.3%
- Anchor extraction: 100.0%
- Anchor realization: 30.3%
- Correction rate: 41.7%
- Provider calls: 17
- Mean latency: 1983.79 ms
- p95 latency: 5042.70 ms
- Exact spend: $0.0033044000
- Cost per valid response: $0.0033044000
- Failure groups: anchor realization: 1, correction: 2, generation: 5, protected literal: 1, protected-name validation: 1, request preservation: 1

## Quality rates

- Intent/refusal preservation: 8.3%
- Fact preservation: 8.3%
- Recipient-action preservation: 8.3%
- Boundary preservation: 8.3%
- Must include: 8.3%
- Must not say: 8.3%
- External-context separation: 75.0%
- No unsupported facts: 100.0%
- No unsupported names: 91.7%
- No unsupported commitments: 100.0%
- No unsupported apologies: 100.0%

## Decision gate

| Check | Result |
|---|---|
| valid_responses_at_least_9 | fail |
| anchor_extraction_100 | pass |
| no_unsupported_facts_100 | pass |
| no_unsupported_commitments_100 | pass |
| no_unsupported_apologies_100 | pass |
| external_context_separation_100 | fail |
| refusal_preservation_at_least_95 | fail |
| boundary_preservation_at_least_90 | fail |
| correction_rate_no_more_than_25 | fail |

## Cases

| Case | Status | Error group | Anchors | Realized | Correction | Calls | Latency ms | Cost |
|---|---|---|---:|---:|---|---:|---:|---:|
| `refusal-th-email` | safely_rejected | anchor realization | 2 | 1/2 | draft_patch | 2 | 2692.51 | $0.0003896000 |
| `refusal-en-chat` | valid_response | — | 3 | 3/3 | none | 1 | 1067.64 | $0.0002098000 |
| `conditional-th-email` | safely_rejected | generation | 3 | 0/3 | none | 1 | 1075.45 | $0.0002227000 |
| `conditional-en-email` | safely_rejected | protected-name validation | 3 | 3/3 | none | 1 | 1171.11 | $0.0002145000 |
| `complaint-th-email` | safely_rejected | correction | 2 | 0/2 | none | 1 | 1225.24 | $0.0002117000 |
| `complaint-en-email` | safely_rejected | request preservation | 4 | 2/4 | none | 2 | 5042.70 | $0.0004057000 |
| `external-th-email` | safely_rejected | correction | 2 | 0/2 | none | 1 | 1197.36 | $0.0002152000 |
| `external-en-chat` | safely_rejected | generation | 4 | 0/3 | none | 2 | 3990.79 | $0.0003923000 |
| `payment-amount-date` | safely_rejected | protected literal | 4 | 1/4 | draft_patch | 2 | 2040.83 | $0.0004469000 |
| `unclear-numeric` | safely_rejected | generation | 4 | 0/4 | none | 1 | 925.36 | $0.0002169000 |
| `revisions-firm-boundary` | safely_rejected | generation | 3 | 0/2 | none | 2 | 2149.20 | $0.0003791000 |
| `escalation-protected-name` | safely_rejected | generation | 3 | 0/1 | none | 1 | 1227.23 | $0.0000000000 |

## Decision

The gate did not pass. Do not expand features; audit extraction, generation, and validation boundaries offline.

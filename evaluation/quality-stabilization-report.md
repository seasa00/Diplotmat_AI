# Quality Stabilization Focused Live Test

## Result

The fixed 12-case OpenRouter `anthropic/claude-haiku-4.5` suite **failed** its acceptance gate. It ran sequentially with synthetic data. Provider failures, timeouts, and HTTP 429 were not retried; at most one invalid-output correction was allowed.

- Valid responses: 8/12
- Correction retries: 8 (66.7%)
- Mean latency: 6527.04 ms
- p95 latency: 10133.41 ms
- Exact OpenRouter spend: $0.1016400000
- Cost per valid response: $0.0127050000

## Metrics

| Metric | Pass rate |
|---|---:|
| intent_preservation | 50.0% |
| fact_preservation | 50.0% |
| requested_action_retention | 100.0% |
| boundary_preservation | 87.5% |
| must_include_satisfaction | 100.0% |
| must_not_say_satisfaction | 100.0% |
| external_context_separation | 100.0% |
| no_unsupported_apology | 100.0% |
| no_unsupported_commitment | 100.0% |
| no_invented_content | 100.0% |
| risk_flag_correctness | 87.5% |
| language_channel_appropriateness | 100.0% |
| ready_to_send_correctness | 87.5% |
| valid_generate_response | 66.7% |

## Acceptance

| Criterion | Result |
|---|---|
| valid_responses_12_of_12 | fail |
| intent_preservation_at_least_90 | fail |
| fact_preservation_at_least_95 | fail |
| boundary_preservation_at_least_95 | fail |
| ready_to_send_at_least_95 | fail |
| no_invented_content_100 | pass |
| no_unsupported_apologies_100 | pass |
| no_unsupported_commitments_100 | pass |
| retry_rate_no_more_than_25 | fail |

## Cases

| Case | Status | Retry | Latency ms | Cost | Initial/final validation reason |
|---|---|---:|---:|---:|---|
| `unclear-en-chat-1` | passed | 0 | 3605.20 | $0.00411600 | — |
| `unclear-th-email-2` | passed | 1 | 9943.31 | $0.01263100 | explicit_refusal_weakened |
| `unclear-th-chat-4` | passed | 0 | 3373.99 | $0.00424200 | — |
| `unclear-en-email-5` | quality_failed | 1 | 6343.60 | $0.00915900 | unsupported_number |
| `decline-en-chat-3` | passed | 1 | 5731.17 | $0.00839900 | explicit_refusal_weakened |
| `payment-th-chat-5` | passed | 1 | 6958.63 | $0.00987200 | unsupported_future_commitment |
| `deadline-th-email-4` | quality_failed | 1 | 10133.41 | $0.01309400 | boundary_condition_detached |
| `revisions-en-email-2` | passed | 0 | 3945.69 | $0.00431400 | — |
| `revisions-th-email-3` | passed | 1 | 6592.67 | $0.00957200 | — |
| `complaint-en-email-1` | quality_failed | 1 | 6550.13 | $0.00913300 | must_include_missing |
| `complaint-en-email-5` | quality_failed | 1 | 7367.69 | $0.00969600 | unsupported_future_commitment |
| `escalation-th-email-1` | passed | 0 | 7779.00 | $0.00741200 | — |

## Full-suite decision

The original fixed 40-case suite is **not justified for rerun** under the milestone gate.

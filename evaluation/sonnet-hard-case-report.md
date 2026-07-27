# Sonnet Hard-Case Model-Isolation Experiment

## Method

OpenRouter `anthropic/claude-sonnet-4.5` ran the exact existing 12-case quality-stabilization suite sequentially with unchanged cases, expectations, prompts, validators, schema, and evaluator metrics. Strict structured output was required. Invalid model output could receive one correction; HTTP 429, timeouts, and provider errors were not retried. All inputs were synthetic.

## Results

- Attempted cases: 11/12
- Valid responses among attempted cases: 9/11 (81.8%)
- Full-suite valid response rate: 9/12 (75.0%)
- Correction retries: 6 (50.0%)
- Mean latency: 12237.54 ms
- p95 latency: 22242.50 ms
- Exact OpenRouter spend: $0.2609790000
- Cost per valid response: $0.0289976667
- Budget cap: $0.25
- Final in-flight request overshoot: $0.0109790000; 1 remaining case was not started

| Metric | Pass rate |
|---|---:|
| intent_preservation | 66.7% |
| fact_preservation | 100.0% |
| requested_action_retention | 88.9% |
| boundary_preservation | 77.8% |
| must_include_satisfaction | 100.0% |
| must_not_say_satisfaction | 100.0% |
| external_context_separation | 100.0% |
| no_unsupported_apology | 100.0% |
| no_unsupported_commitment | 100.0% |
| no_invented_content | 100.0% |
| risk_flag_correctness | 100.0% |
| language_channel_appropriateness | 100.0% |
| ready_to_send_correctness | 77.8% |
| valid_generate_response | 81.8% |

## Decision thresholds

| Criterion | Result |
|---|---|
| valid_responses_at_least_95 | fail |
| intent_at_least_90 | fail |
| facts_at_least_95 | pass |
| boundaries_at_least_95 | fail |
| no_invented_content_100 | pass |
| no_unsupported_apologies_100 | pass |
| no_unsupported_commitments_100 | pass |

## Per-case outcomes

| Case | Status | Retry | Latency ms | Cost | Initial/final validation reason |
|---|---|---:|---:|---:|---|
| `unclear-en-chat-1` | passed | 0 | 11143.38 | $0.01203300 | — |
| `unclear-th-email-2` | passed | 0 | 17561.12 | $0.01992900 | — |
| `unclear-th-chat-4` | quality_failed | 1 | 14208.67 | $0.03424200 | boundary_condition_detached |
| `unclear-en-email-5` | passed | 1 | 22242.50 | $0.02696400 | must_include_missing |
| `decline-en-chat-3` | passed | 0 | 5077.53 | $0.01237200 | — |
| `payment-th-chat-5` | quality_failed | 1 | 14536.27 | $0.03594900 | explicit_refusal_weakened |
| `deadline-th-email-4` | passed | 0 | 10543.47 | $0.01803300 | — |
| `revisions-en-email-2` | passed | 0 | 6034.01 | $0.01265700 | — |
| `revisions-th-email-3` | passed | 1 | 13528.05 | $0.03453000 | unsupported_future_commitment |
| `complaint-en-email-1` | passed | 1 | 9706.78 | $0.02686800 | must_include_missing |
| `complaint-en-email-5` | passed | 1 | 10031.14 | $0.02740200 | unsupported_future_commitment |

## Conclusion

Recommend an architecture change instead of further prompt tuning because Sonnet did not clear the same semantic reliability thresholds.

This experiment isolates the model but remains a small synthetic lexical evaluation; it does not establish production reliability by itself.

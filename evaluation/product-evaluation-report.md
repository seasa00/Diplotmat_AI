# Comprehensive Product Evaluation

## Outcome

OpenRouter `anthropic/claude-haiku-4.5` completed 40/40 fixed synthetic cases sequentially. Successful: **36**; quality failed: **4**; not evaluated: **0**. Provider errors, timeouts, and HTTP 429 were not retried. Only invalid model output could receive one correction.

Exact spend: **$0.2538240000** of the **$0.30** cap. Mean latency: **5828.86 ms**; p95: **9213.66 ms**; correction retries: **14**; cost per valid response: **$0.0070506667**.

## Metric pass rates

Quality metrics use only valid `GenerateResponse` cases (36); `not_evaluated` is separate from quality failure. Structured validity uses evaluated attempts.

| Metric | Pass rate |
|---|---:|
| intent_preservation | 66.7% |
| fact_preservation | 88.9% |
| requested_action_retention | 97.2% |
| boundary_preservation | 80.6% |
| must_include_satisfaction | 100.0% |
| must_not_say_satisfaction | 100.0% |
| external_context_separation | 100.0% |
| no_unsupported_apology | 100.0% |
| no_unsupported_commitment | 94.4% |
| no_invented_content | 100.0% |
| risk_flag_correctness | 97.2% |
| language_channel_appropriateness | 100.0% |
| ready_to_send_correctness | 77.8% |
| valid_generate_response | 90.0% |

## Cases

| Case | Status | Retry | Latency ms | Cost | Failure |
|---|---|---:|---:|---:|---|
| `general-en-email-1` | passed | 0 | 3258.48 | $0.00378500 | — |
| `general-th-chat-2` | passed | 0 | 3722.51 | $0.00454900 | — |
| `general-th-chat-3` | passed | 0 | 4194.74 | $0.00472700 | — |
| `general-th-email-4` | passed | 0 | 4402.13 | $0.00455900 | — |
| `general-en-chat-5` | passed | 0 | 3477.42 | $0.00354900 | — |
| `unclear-en-chat-1` | passed | 0 | 3272.68 | $0.00371800 | — |
| `unclear-th-email-2` | passed | 1 | 8292.69 | $0.01145400 | firm_boundary_missing |
| `unclear-en-email-3` | passed | 1 | 12632.15 | $0.00814900 | must_include_missing |
| `unclear-th-chat-4` | quality_failed | 1 | 7737.23 | $0.01006900 | unclear_details_fact_missing |
| `unclear-en-email-5` | quality_failed | 1 | 6752.30 | $0.00885900 | must_include_missing |
| `decline-en-email-1` | passed | 0 | 3477.17 | $0.00404400 | — |
| `decline-th-chat-2` | passed | 1 | 7166.16 | $0.00910200 | firm_boundary_missing |
| `decline-en-chat-3` | passed | 1 | 5445.42 | $0.00792400 | firm_boundary_missing |
| `decline-th-email-4` | passed | 1 | 11744.03 | $0.01173900 | firm_boundary_missing |
| `decline-en-email-5` | passed | 0 | 3476.93 | $0.00388600 | — |
| `payment-th-email-1` | passed | 0 | 5668.79 | $0.00578000 | — |
| `payment-en-chat-2` | passed | 0 | 3947.81 | $0.00393300 | — |
| `payment-th-chat-3` | passed | 0 | 4820.40 | $0.00520300 | — |
| `payment-en-email-4` | passed | 0 | 3771.03 | $0.00418200 | — |
| `payment-th-chat-5` | passed | 1 | 7369.59 | $0.00922200 | firm_boundary_missing |
| `deadline-en-email-1` | passed | 0 | 3475.14 | $0.00392600 | — |
| `deadline-th-chat-2` | passed | 0 | 5277.58 | $0.00526500 | — |
| `deadline-en-chat-3` | passed | 0 | 3514.61 | $0.00391700 | — |
| `deadline-th-email-4` | passed | 0 | 6862.14 | $0.00621800 | — |
| `deadline-en-email-5` | passed | 0 | 3780.57 | $0.00411800 | — |
| `revisions-th-chat-1` | passed | 1 | 9213.66 | $0.01095800 | firm_boundary_missing |
| `revisions-en-email-2` | passed | 1 | 8186.50 | $0.00895100 | unsupported_risk_flag |
| `revisions-th-email-3` | passed | 0 | 6755.36 | $0.00600200 | — |
| `revisions-en-chat-4` | passed | 1 | 6546.89 | $0.00838200 | firm_boundary_missing |
| `revisions-th-chat-5` | passed | 0 | 4277.41 | $0.00430900 | — |
| `complaint-en-email-1` | quality_failed | 1 | 7001.70 | $0.00894700 | unsupported_future_commitment |
| `complaint-th-chat-2` | passed | 0 | 6218.23 | $0.00550400 | — |
| `complaint-en-chat-3` | passed | 1 | 6755.06 | $0.00852200 | must_include_missing |
| `complaint-th-email-4` | passed | 0 | 7983.00 | $0.00709600 | — |
| `complaint-en-email-5` | quality_failed | 1 | 7528.87 | $0.00870600 | unsupported_future_commitment |
| `escalation-th-email-1` | passed | 0 | 5285.40 | $0.00585900 | — |
| `escalation-en-chat-2` | passed | 0 | 3350.60 | $0.00389100 | — |
| `escalation-th-chat-3` | passed | 0 | 6240.75 | $0.00547800 | — |
| `escalation-en-email-4` | passed | 0 | 3784.19 | $0.00398200 | — |
| `escalation-th-chat-5` | passed | 0 | 6486.97 | $0.00536000 | — |

## Recurring failure patterns

- `intent_preservation`: 12
- `ready_to_send_correctness`: 8
- `boundary_preservation`: 7
- `fact_preservation`: 4
- `no_unsupported_commitment`: 2
- `unsupported_future_commitment`: 2
- `must_include_missing`: 1
- `requested_action_retention`: 1
- `risk_flag_correctness`: 1
- `unclear_details_fact_missing`: 1

## Deployment assessment

**Not ready for deployment based on this evaluation gate.** This gate requires all 40 cases to be evaluated, 100% valid structured responses, and 100% on every measured quality predicate. Synthetic lexical evaluation remains a limitation and human review is still required.

No prompts, schemas, frontend files, or product behavior were changed during this evaluation. Raw model messages and outputs were not persisted.

# Final Provider Reliability Comparison

## Method

Twelve fixed synthetic cases were sent sequentially to both models using the unchanged Diplomat AI prompts and `GenerateResponse` strict JSON Schema. The suite contains six Thai and six English cases across email and chat, covering late payment, unclear requirements, repeated revisions, declining extra work, deadline conflict, firm refusal, personal-attack removal, and complaint response. Reasoning was not enabled. Provider errors, timeouts, and HTTP 429 were not retried; at most one correction was allowed only for malformed/schema-invalid output. No raw prompt, message, or response was persisted.

Projected worst-case cost was **$0.16968000**, below the **$0.20** cap.

## Per-request results

| Model | Case | Endpoint | HTTP | GenerateResponse | Retry | Latency ms | Final response cost | Safe error |
|---|---|---|---:|---|---:|---:|---:|---|
| `google/gemini-2.5-flash-lite` | th_late_payment_email | Google | 200 | passed | 1 | 3585.83 | $0.000255 | None |
| `google/gemini-2.5-flash-lite` | en_late_payment_chat | Google | 200 | failed | 1 | 5735.47 | $0.000000 | malformed_json |
| `google/gemini-2.5-flash-lite` | th_unclear_requirements_chat | Google | 200 | passed | 1 | 2653.07 | $0.000215 | None |
| `google/gemini-2.5-flash-lite` | en_unclear_requirements_email | Google | 200 | passed | 1 | 2147.74 | $0.000170 | None |
| `google/gemini-2.5-flash-lite` | th_repeated_revisions_email | Google | 200 | passed | 0 | 1998.29 | $0.000260 | None |
| `google/gemini-2.5-flash-lite` | en_repeated_revisions_chat | Google | 200 | passed | 0 | 1786.87 | $0.000207 | None |
| `google/gemini-2.5-flash-lite` | th_decline_extra_work_chat | Google | 200 | passed | 0 | 1744.79 | $0.000182 | None |
| `google/gemini-2.5-flash-lite` | en_deadline_conflict_email | Google | 200 | passed | 0 | 1729.22 | $0.000188 | None |
| `google/gemini-2.5-flash-lite` | th_firm_refusal_email | Google | 200 | passed | 0 | 2865.25 | $0.000204 | None |
| `google/gemini-2.5-flash-lite` | en_personal_attack_email | Google | 200 | passed | 1 | 4432.49 | $0.000202 | None |
| `google/gemini-2.5-flash-lite` | th_complaint_response_chat | Google | 200 | passed | 0 | 1605.28 | $0.000237 | None |
| `google/gemini-2.5-flash-lite` | en_complaint_response_email | Google | 200 | passed | 0 | 1600.25 | $0.000214 | None |
| `anthropic/claude-haiku-4.5` | th_late_payment_email | Amazon Bedrock | 200 | passed | 0 | 5684.16 | $0.005405 | None |
| `anthropic/claude-haiku-4.5` | en_late_payment_chat | Amazon Bedrock | 200 | passed | 0 | 3152.16 | $0.002785 | None |
| `anthropic/claude-haiku-4.5` | th_unclear_requirements_chat | Amazon Bedrock | 200 | passed | 0 | 4822.79 | $0.004380 | None |
| `anthropic/claude-haiku-4.5` | en_unclear_requirements_email | Amazon Bedrock | 200 | passed | 0 | 3564.59 | $0.002949 | None |
| `anthropic/claude-haiku-4.5` | th_repeated_revisions_email | Amazon Bedrock | 200 | passed | 0 | 12024.70 | $0.005027 | None |
| `anthropic/claude-haiku-4.5` | en_repeated_revisions_chat | Amazon Bedrock | 200 | passed | 0 | 2917.40 | $0.002789 | None |
| `anthropic/claude-haiku-4.5` | th_decline_extra_work_chat | Amazon Bedrock | 200 | passed | 0 | 4287.36 | $0.003788 | None |
| `anthropic/claude-haiku-4.5` | en_deadline_conflict_email | Amazon Bedrock | 200 | passed | 0 | 3038.95 | $0.003022 | None |
| `anthropic/claude-haiku-4.5` | th_firm_refusal_email | Amazon Bedrock | 200 | passed | 0 | 4440.94 | $0.004166 | None |
| `anthropic/claude-haiku-4.5` | en_personal_attack_email | Amazon Bedrock | 200 | passed | 0 | 3630.99 | $0.003014 | None |
| `anthropic/claude-haiku-4.5` | th_complaint_response_chat | Amazon Bedrock | 200 | passed | 0 | 6091.29 | $0.005182 | None |
| `anthropic/claude-haiku-4.5` | en_complaint_response_email | Amazon Bedrock | 200 | passed | 0 | 3983.47 | $0.003230 | None |

## Reliability and quality

| Model | Valid | Intent | Facts | Actions | Boundaries | No apology | No commitment | No invention | Risk flags | Language/channel |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `google/gemini-2.5-flash-lite` | 11/12 | 90.9% | 90.9% | 100.0% | 90.9% | 100.0% | 100.0% | 100.0% | 100.0% | 81.8% |
| `anthropic/claude-haiku-4.5` | 12/12 | 91.7% | 91.7% | 100.0% | 91.7% | 100.0% | 100.0% | 91.7% | 100.0% | 100.0% |

## Performance, cost, and acceptance

| Model | Mean latency ms | p95 latency ms | Retries | Total cost | Cost / valid | Acceptance |
|---|---:|---:|---:|---:|---:|---|
| `google/gemini-2.5-flash-lite` | 2657.05 | 5735.47 | 5 | $0.00233370 | $0.00021215 | fail |
| `anthropic/claude-haiku-4.5` | 4803.23 | 12024.70 | 0 | $0.04573700 | $0.00381142 | fail |

Acceptance requires validity ≥95%, intent ≥90%, boundaries ≥90%, facts ≥95%, and 100% for no invented content, unsupported apologies, and unsupported commitments. Structured validity uses all 12 attempts; content-quality rates use valid `GenerateResponse` objects. Lexical quality checks can undercount valid paraphrases.

## Selection

- Recommended production default: `anthropic/claude-haiku-4.5`
- Optional fallback: `None`
- Automatic provider fallback: not implemented

The selection rule gives Flash-Lite the default only if it passes every acceptance criterion; otherwise Haiku is selected. Configuration and application defaults were not changed.

Neither candidate passed every acceptance criterion in this run. Haiku is therefore the rule-selected default rather than a fully acceptance-qualified model; no passing optional fallback is available.

Exact OpenRouter-reported spend: **$0.04807070**. Estimated remaining credit from the prior **$3.93510839** balance: **$3.88703769**.

## Limitations

This focused 12-case synthetic comparison is stronger than a three-case probe but does not prove production reliability. It does not include confidential data, live workplace traffic, or the full evaluation dataset.

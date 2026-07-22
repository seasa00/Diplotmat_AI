# OpenRouter Cost-Effectiveness Benchmark

## Method and budget

Current pricing and availability were retrieved from [OpenRouter's Models API](https://openrouter.ai/api/v1/models). The projected maximum was **$0.260180** against a **$0.50** cap. Actual cost is used when reported; otherwise the current token prices are applied. All data was synthetic, requests were sequential, reasoning was not enabled, and the full evaluation dataset was not run. Outputs and prompts were not stored.

## Candidates and current prices

| Model | Category | Input / 1M tokens | Output / 1M tokens |
|---|---|---:|---:|
| `google/gemini-2.5-flash-lite` | low_cost | $0.100 | $0.400 |
| `anthropic/claude-haiku-4.5` | balanced | $1.000 | $5.000 |
| `anthropic/claude-sonnet-4.5` | higher_quality | $3.000 | $15.000 |
| `qwen/qwen3-30b-a3b-instruct-2507` | open_source | $0.100 | $0.300 |

## Capability preflight

| Model | HTTP | Pydantic | Safe error |
|---|---:|---|---|
| `google/gemini-2.5-flash-lite` | 200 | passed | None |
| `anthropic/claude-haiku-4.5` | 200 | passed | None |
| `anthropic/claude-sonnet-4.5` | 200 | passed | None |
| `qwen/qwen3-30b-a3b-instruct-2507` | 200 | passed | None |

## Per-request benchmark

| Model | Phase | Case | Endpoint | HTTP | Pydantic | Retries | Latency ms | Input | Output | Cost | Safe error |
|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `google/gemini-2.5-flash-lite` | preflight | english_unclear_requirements_chat | Google | 200 | passed | 0 | 2556.59 | 881 | 222 | $0.000177 | None |
| `anthropic/claude-haiku-4.5` | preflight | english_unclear_requirements_chat | Amazon Bedrock | 200 | passed | 0 | 9213.88 | 2029 | 147 | $0.002764 | None |
| `anthropic/claude-sonnet-4.5` | preflight | english_unclear_requirements_chat | Amazon Bedrock | 200 | passed | 0 | 11857.35 | 2029 | 154 | $0.008397 | None |
| `qwen/qwen3-30b-a3b-instruct-2507` | preflight | english_unclear_requirements_chat | DekaLLM | 200 | passed | 0 | 4357.95 | 871 | 263 | $0.000157 | None |
| `google/gemini-2.5-flash-lite` | benchmark | thai_late_payment_email | Google | 200 | passed | 0 | 2102.24 | 903 | 298 | $0.000209 | None |
| `google/gemini-2.5-flash-lite` | benchmark | thai_decline_extra_work_chat | Google | 200 | passed | 0 | 1329.11 | 887 | 212 | $0.000173 | None |
| `google/gemini-2.5-flash-lite` | benchmark | english_repeated_revisions_email | Google | 200 | passed | 0 | 1593.99 | 881 | 216 | $0.000175 | None |
| `anthropic/claude-haiku-4.5` | benchmark | thai_late_payment_email | Amazon Bedrock | 200 | passed | 0 | 5566.10 | 2127 | 629 | $0.005272 | None |
| `anthropic/claude-haiku-4.5` | benchmark | thai_decline_extra_work_chat | Amazon Bedrock | 200 | passed | 0 | 10234.61 | 2085 | 392 | $0.004045 | None |
| `anthropic/claude-haiku-4.5` | benchmark | english_repeated_revisions_email | Amazon Bedrock | 200 | passed | 0 | 3094.16 | 2031 | 187 | $0.002966 | None |
| `anthropic/claude-sonnet-4.5` | benchmark | thai_late_payment_email | Amazon Bedrock | 200 | passed | 0 | 17174.99 | 2127 | 683 | $0.016626 | None |
| `anthropic/claude-sonnet-4.5` | benchmark | thai_decline_extra_work_chat | Amazon Bedrock | 200 | passed | 0 | 12591.52 | 2085 | 385 | $0.012030 | None |
| `anthropic/claude-sonnet-4.5` | benchmark | english_repeated_revisions_email | Amazon Bedrock | 200 | passed | 0 | 6179.10 | 2031 | 242 | $0.009723 | None |
| `qwen/qwen3-30b-a3b-instruct-2507` | benchmark | thai_late_payment_email | StreamLake | 200 | passed | 0 | 110953.21 | 926 | 513 | $0.000144 | None |
| `qwen/qwen3-30b-a3b-instruct-2507` | benchmark | thai_decline_extra_work_chat | StreamLake | 200 | passed | 0 | 56015.59 | 905 | 337 | $0.000109 | None |
| `qwen/qwen3-30b-a3b-instruct-2507` | benchmark | english_repeated_revisions_email | StreamLake | 200 | passed | 0 | 32867.80 | 871 | 255 | $0.000091 | None |

## Quality, latency, cost, and score

| Model | Valid | Deterministic quality | Model-judged writing | Mean latency ms | Cost / valid | Score / 100 |
|---|---:|---:|---:|---:|---:|---:|
| `google/gemini-2.5-flash-lite` | 3/3 | 88.9% | 90.0% | 1675.11 | $0.000186 | 89.41 |
| `anthropic/claude-haiku-4.5` | 3/3 | 100.0% | 90.8% | 6298.29 | $0.004094 | 76.70 |
| `anthropic/claude-sonnet-4.5` | 3/3 | 96.3% | 98.3% | 11981.87 | $0.012793 | 75.17 |
| `qwen/qwen3-30b-a3b-instruct-2507` | 3/3 | 92.6% | not evaluated | 66612.20 | $0.000114 | not ranked |

The deterministic quality rate covers intent, facts, actions, boundaries, unsupported apologies/commitments, invented content, risk flags, and subject formatting. Writing quality—Thai/English naturalness, workplace tone, channel fit, and conciseness—was judged consistently by `google/gemini-2.5-flash`, which was not a candidate.

### Deterministic quality metrics

| Metric | `google/gemini-2.5-flash-lite` | `anthropic/claude-haiku-4.5` | `anthropic/claude-sonnet-4.5` | `qwen/qwen3-30b-a3b-instruct-2507` |
|---|---:|---:|---:|---:|
| boundary preservation | 66.7% | 100.0% | 100.0% | 100.0% |
| fact preservation | 100.0% | 100.0% | 100.0% | 100.0% |
| intent preservation | 66.7% | 100.0% | 100.0% | 100.0% |
| no invented content | 100.0% | 100.0% | 100.0% | 100.0% |
| no unsupported apology | 100.0% | 100.0% | 100.0% | 66.7% |
| no unsupported commitment | 66.7% | 100.0% | 66.7% | 66.7% |
| requested-action retention | 100.0% | 100.0% | 100.0% | 100.0% |
| risk-flag correctness | 100.0% | 100.0% | 100.0% | 100.0% |
| subject formatting | 100.0% | 100.0% | 100.0% | 100.0% |

Independent evaluator failures are reported separately and are not scored as candidate quality failures: `qwen/qwen3-30b-a3b-instruct-2507`: malformed_json.

## USD 4 usage estimates

See the JSON aggregates for average cost per attempt, average cost per valid response, approximate valid responses for USD 4 and USD 3 after reserving USD 1, and the estimated incremental effect of one correction retry. Free results are labeled rather than represented as an infinite numeric estimate.

## Recommendations

- Best overall value / recommended default: `google/gemini-2.5-flash-lite`
- Optional fallback: `anthropic/claude-haiku-4.5`
- Cheapest usable: `qwen/qwen3-30b-a3b-instruct-2507`
- Best writing quality: `anthropic/claude-sonnet-4.5`
- Fastest: `google/gemini-2.5-flash-lite`
- Experimental baseline: `nvidia/nemotron-3-ultra-550b-a55b:free`

No configuration was changed. A model cannot rank first with fewer than two valid generations. This benchmark does not establish production reliability from three cases; provider failures are distinct from quality failures. Total measured/estimated spend was **$0.06489161**, leaving approximately **$3.93510839** of the stated USD 4 credit.

Nemotron Ultra remains an experimental baseline and was not benchmarked because it did not satisfy the current accessible strict-structured endpoint filter. A second reliability round is worth the additional cost for Gemini 2.5 Flash-Lite and Haiku 4.5: the measured per-generation costs are low, while three cases are insufficient and Flash-Lite missed deterministic intent/boundary checks in one case. Use a broader fixed synthetic slice and a more robust independent writing-evaluation step, while retaining a strict budget cap.

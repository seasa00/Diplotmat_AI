# M9.11B.1 answer key

Open after reviewing the [blinded drafts](m911-pilot-blinded-review.md). Gemini rows use the same five cases from the recorded M9.10.2 run. Editorial judgments are recorded separately from schema and validator results.

| Model | Accepted | Mean latency | Median latency | Input tokens | Output tokens | Cost (USD) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| google/gemini-2.5-flash-lite | 3/5 | 1.149 s | 1.139 s | 4644 | 272 | 0.000573200 |
| openai/gpt-4.1-mini | 4/5 | 1.920 s | 2.029 s | 5238 | 238 | 0.002476000 |
| qwen/qwen3.5-flash-02-23 | 3/5 | 1.160 s | 1.253 s | 4437 | 252 | 0.000353925 |

## Case results

| Case | Label | Model | Validation | Latency | Cost (USD) |
| --- | --- | --- | --- | ---: | ---: |
| requirements-balanced | A | qwen/qwen3.5-flash-02-23 | accepted | 1.539 s | 0.000075985 |
| requirements-balanced | B | openai/gpt-4.1-mini | accepted | 2.153 s | 0.000531600 |
| requirements-balanced | C | google/gemini-2.5-flash-lite | accepted | 1.272 s | 0.000120600 |
| invoice | A | google/gemini-2.5-flash-lite | accepted | 1.339 s | 0.000121300 |
| invoice | B | openai/gpt-4.1-mini | accepted | 1.532 s | 0.000504400 |
| invoice | C | qwen/qwen3.5-flash-02-23 | accepted | 1.253 s | 0.000073515 |
| hours | A | google/gemini-2.5-flash-lite | accepted | 1.139 s | 0.000108000 |
| hours | B | qwen/qwen3.5-flash-02-23 | rejected · `schema_validation_failed` | 0.868 s | 0.000064285 |
| hours | C | openai/gpt-4.1-mini | accepted | 2.676 s | 0.000468800 |
| customer | A | google/gemini-2.5-flash-lite | rejected · `direct_speaker_changed` | 1.003 s | 0.000117100 |
| customer | B | qwen/qwen3.5-flash-02-23 | accepted | 1.281 s | 0.000073515 |
| customer | C | openai/gpt-4.1-mini | accepted | 2.029 s | 0.000524000 |
| english | A | google/gemini-2.5-flash-lite | rejected · `direct_refusal_missing` | 0.992 s | 0.000106200 |
| english | B | openai/gpt-4.1-mini | rejected · `direct_refusal_missing` | 1.209 s | 0.000447200 |
| english | C | qwen/qwen3.5-flash-02-23 | rejected · `direct_refusal_missing` | 0.857 s | 0.000066625 |

## Editorial comparison

- Requirements email. GPT-4.1 Mini and Gemini retained the four revisions, the clarification request, and the pause in natural Thai. Qwen made the request conditional on further changes and recast the refusal as inability, despite passing validation.
- Payment email. Qwen and Gemini preserved the unpaid 15,000 baht and the boundary on new work. GPT-4.1 Mini kept those points in the body, but its subject implied a new clarification request.
- Working-hours chat. Gemini retained the original boundary in concise Thai. Qwen retained it in readable text but returned subject and body outside the required draft wrapper. GPT-4.1 Mini passed validation while narrowing outside-hours to after-hours and implying that work was already underway.
- Customer email. GPT-4.1 Mini and Qwen retained ผม, while Gemini changed the sender’s register. GPT-4.1 Mini added fixing the issue to the stated inability. Qwen implied that the order number had already been sent.
- English workload. All three returned identical wording that preserves both inability and refusal. All three received the same false-positive refusal rejection.

## Monitored spend

Ten sequential live requests completed with one attempt each. The two candidate models cost **$0.002829925** against the **$0.04** monitored target. The historical Gemini rows are excluded from new spend. Before each dispatch, the estimate priced all 512 output tokens plus the largest of three input estimates: compact UTF-8 request bytes plus 512, twice the matched historical input count, or twice the largest prior input count on that model. The largest single projection was $0.00354320. This was a monitored estimate.

The [raw results](m911-pilot-results.json) include the response envelopes, every raw choice, validation outcomes, original latency, and the per-request spend ledger. Reuse the same file with the full comparison’s `--responses` option to schedule only the remaining 34 pairs.

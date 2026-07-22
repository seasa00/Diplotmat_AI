# OpenRouter Model Capability Report

Checked at: 2026-07-21T17:10:49.652313+00:00

## Method

Each candidate advertised `structured_outputs` in [OpenRouter model metadata](https://openrouter.ai/api/v1/models) at the time of the run. Exactly one synthetic, non-confidential completion request was sent to each model with `response_format=json_schema`, `strict=true`, `provider.require_parameters=true`, and `GenerateResponse.model_json_schema()`, following [OpenRouter's structured-output guidance](https://openrouter.ai/docs/guides/features/structured-outputs). No retries or full-dataset evaluation were performed. Response bodies and credentials were not recorded.

“Structured output” means an HTTP 200 response whose `message.content` parsed as one JSON value. Pydantic validation separately records whether that value conformed to `GenerateResponse`.

## Results

| Model ID | HTTP status | Latency (ms) | Structured output | Pydantic validation | Safe provider error |
|---|---:|---:|---|---|---|
| `openai/gpt-4.1-mini` | 400 | 1004.37 | no | not_run | OpenRouter rejected the capability request. |
| `google/gemini-2.5-flash` | 200 | 2291.65 | no | failed | OpenRouter returned an unreadable structured response. |
| `anthropic/claude-sonnet-4.5` | 200 | 42866.01 | yes | passed | None |

## Recommendation

`anthropic/claude-sonnet-4.5` is the strongest candidate from this narrow capability probe: it returned a schema-conforming response and had the lowest observed latency among successful candidates. One request per model is not enough to establish production reliability; run a repeated, budgeted evaluation before changing the default.

Nemotron Ultra remains experimental. The configured default model was not changed.

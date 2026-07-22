# Diplomat AI

Diplomat AI converts emotionally charged workplace text into a professional draft while preserving the user's facts, requests, conditions, and boundaries. Generated content is a draft for human review and is never sent automatically.

## Controlled communication workflow

`POST /generate` accepts `raw_response`, an optional external `received_message`, a workplace `scenario`, and `must_include` / `must_not_say` control lists. External received text is context only and is not treated as confirmed user-authored facts. The response includes server-verified `ready_to_send` checks for actions, boundaries, required points, forbidden statements, unsupported facts, and unsupported commitments.

For migration, legacy clients may continue sending `message`; the backend validates it as an alias for required `raw_response`. New clients should send `raw_response`. Supplying neither field returns HTTP 422. Generation mode remains an internal server setting and is not exposed in the request.

## LLM provider configuration

The backend selects an implementation of `LLMProvider` through `LLM_PROVIDER`:

- `mock`: deterministic local/test provider; no API key required.
- `gemini`: uses `GEMINI_API_KEY` and defaults to `gemini-2.5-flash`.
- `openrouter`: uses `OPENROUTER_API_KEY` and the OpenAI-compatible chat completions API at `OPENROUTER_BASE_URL`.

To use the requested OpenRouter model:

```env
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=your-server-side-key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
LLM_TIMEOUT_SECONDS=30
LLM_MAX_RETRIES=1
GENERATION_MODE=single_stage
```

OpenRouter requests validate returned message content with the strict `GenerateResponse` Pydantic schema and then apply the existing intent-preservation checks. Keep keys server-side; do not put confidential or personal workplace content into development smoke tests.

## Generation modes

`GENERATION_MODE` is an internal server setting and is not part of the public `POST /generate` request or response.

- `single_stage` is the MVP default. It makes one structured generation call, validates the unchanged `GenerateResponse` schema with Pydantic, applies `ResponseValidator`, and permits at most one correction retry.
- `two_stage` is an experimental high-assurance pipeline. It first extracts a strict atomic fact ledger and then asks a second generation to realize the same subject–relation–object–qualifier relationships. Each stage permits at most one correction retry. A two-stage validation failure is returned safely; the service never silently falls back to single-stage.

The focused `en_personal_attack_email` experiment measured three LLM calls, **31,918.84 ms** total latency, and **$0.011018** OpenRouter cost. It safely rejected the output because Stage 2 changed the number of realized atomic facts even after its correction. This demonstrates the current atomic-fact realization limitation; it does not establish that the experimental mode is more reliable than the MVP default.

Select the experiment only through server configuration:

```env
GENERATION_MODE=two_stage
```

### Experimental Nemotron integration

Diplomat AI includes an experimental OpenRouter integration for `nvidia/nemotron-3-ultra-550b-a55b:free`. Native strict JSON Schema output was unavailable on the selected endpoint, so the integration requests JSON through prompt instructions and validates every response application-side with Pydantic. A response that fails validation receives one correction retry containing sanitized validation details; the schema is not relaxed.

Live evaluation showed intermittent `INVALID_MODEL_RESPONSE` failures, with typical observed latency of approximately 30–40 seconds. The fact-preservation guardrails also detected unsupported claims implying that the parties had reached a prior agreement. These observations do not establish a measured reliability improvement. Nemotron should therefore remain an experimental provider rather than the default production provider.

## Local checks

```bash
.venv/bin/pytest backend/tests
.venv/bin/python -m compileall -q backend evaluation
cd frontend && npm test
cd frontend && npm run typecheck
cd frontend && npm run lint
cd frontend && npm run build
```

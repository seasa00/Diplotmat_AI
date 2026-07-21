# Diplomat AI

Diplomat AI converts emotionally charged workplace text into a professional draft while preserving the user's facts, requests, conditions, and boundaries. Generated content is a draft for human review and is never sent automatically.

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
```

OpenRouter requests validate returned message content with the strict `GenerateResponse` Pydantic schema and then apply the existing intent-preservation checks. Keep keys server-side; do not put confidential or personal workplace content into development smoke tests.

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

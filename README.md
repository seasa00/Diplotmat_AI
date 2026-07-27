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
- `verified_plan_draft` is frozen experimental research. It is not deployment-ready, is disabled by default, and is retained with its regression tests for comparison only. Its plan extraction, retrieval, ranking, and semantic-verifier architecture will not be repaired during the anchor-rewrite milestone.
- `anchor_rewrite` is an opt-in source-grounded experiment. It deterministically extracts protected literals and reliable anchors, uses one bounded classification call only for unresolved source spans, generates one rewrite by default, and performs bidirectional server validation. It does not use retrieval, RAG, multiple initial candidates, or an LLM semantic verifier, and it never falls back to another generation mode.

Approved-example retrieval is retrieval-augmented in-context styling, not general knowledge RAG. The MVP repository is the local `evaluation/approved-examples.json` file, and only records with `approval_status=approved` are eligible. Metadata filtering occurs before deterministic similarity ranking. Examples cannot override the current plan and must not contribute names, facts, numbers, recipients, commitments, or boundaries.

Semantic metadata comes only from the validated `CommunicationPlan`. Candidate generation writes only the public draft and transformation summary; it cannot regenerate facts, intent, actions, boundaries, risk flags, or readiness. The application calculates the final analysis and `ready_to_send` fields after deterministic validation and bidirectional semantic verification. Verification uses `pass`, `fail`, and `ambiguous`: proven relational contradictions fail, while lexical differences without a proven contradiction remain unresolved and cannot be selected. A live LLM semantic verifier is wired but disabled by default; when enabled, it receives only bounded sanitized claim pairs and may resolve at most three ambiguous checks. Sanitized evaluation diagnostics are opt-in and never retain complete inputs, prompts, unrestricted generated content, or credentials.

The default two draft candidates increase provider cost and latency: normal verified execution uses one plan call plus two independent candidate calls. One additional targeted correction is allowed only when every candidate fails; plan extraction may separately use at most one correction. Candidate count is internally constrained to 1–3.

The focused `en_personal_attack_email` experiment measured three LLM calls, **31,918.84 ms** total latency, and **$0.011018** OpenRouter cost. It safely rejected the output because Stage 2 changed the number of realized atomic facts even after its correction. This demonstrates the current atomic-fact realization limitation; it does not establish that the experimental mode is more reliable than the MVP default.

Select the experiment only through server configuration:

```env
GENERATION_MODE=two_stage
```

For the verified plan/draft experiment:

```env
GENERATION_MODE=verified_plan_draft
DRAFT_CANDIDATE_COUNT=2
ENABLE_APPROVED_EXAMPLE_RETRIEVAL=false
APPROVED_EXAMPLES_PATH=evaluation/approved-examples.json
ENABLE_LLM_SEMANTIC_VERIFIER=true
SEMANTIC_VERIFIER_MODEL=google/gemini-2.5-flash-lite
SEMANTIC_VERIFIER_MAX_CHECKS=3
ENABLE_SANITIZED_EVALUATION_ARTIFACTS=false
```

The next isolated four-case experiment disables approved-example retrieval and enables the bounded semantic verifier only for deterministic ambiguities. The verifier receives structured, sanitized relation components—not complete source messages or drafts—and cannot override hard deterministic failures. Retrieval remains implemented and tested, but is isolated because it has not yet demonstrated a measurable quality benefit.

The prepared four-case offline-defined smoke runner is `evaluation/verified_plan_draft_smoke.py`. It supports `OPENROUTER_MODEL=google/gemini-2.5-flash-lite` and `OPENROUTER_MODEL=anthropic/claude-haiku-4.5`; it is not part of normal tests and must be run only as an explicitly authorized live evaluation.

For the anchor-preserving rewrite experiment:

```env
GENERATION_MODE=anchor_rewrite
ANCHOR_REWRITE_CANDIDATE_COUNT=1
```

`ANCHOR_REWRITE_CANDIDATE_COUNT` accepts 1–2, but the first implementation
generates one initial candidate. Normal execution uses one rewrite call when
extraction is fully deterministic or one bounded classification call plus one
rewrite call. A failed classification or rewrite may use at most one targeted
correction; all corrected output is fully revalidated. The resilient live
runner is `evaluation/anchor_rewrite_smoke.py`; it persists partial cost and
case results after every case and must not be run as part of offline checks.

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

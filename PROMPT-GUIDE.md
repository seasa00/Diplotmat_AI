# Diplomat AI Codex Prompt Guide

## Recommended prompt formula

Use this five-part structure:

1. **Context** — Tell Codex to read `AGENTS.md` and inspect the repository.
2. **Task** — Specify exactly one feature, bug, or evaluation task.
3. **Constraints** — State files, architecture, or behavior that must be preserved.
4. **Definition of done** — Describe observable completion criteria.
5. **Verification** — Tell Codex which relevant tests/checks to discover and run.

## First prompt: inspect only

```text
Read AGENTS.md and inspect the current repository.
Do not edit files yet.

Summarize:
1. the current frontend and backend structure,
2. what already works,
3. missing requirements for Phase 1,
4. the exact next smallest vertical slice,
5. the commands available for tests, linting, type checking, and running the app.

Base the answer only on files that actually exist.
```

## Phase 1A: backend contracts and mock endpoint

```text
Read AGENTS.md and use $diplomat-ai-feature-workflow.

Implement the first backend vertical slice for POST /generate.

Scope:
- Add typed Pydantic request and response models.
- Add the POST /generate route.
- Use a deterministic MockLLMProvider for now.
- Return a schema-valid sample draft and analysis.
- Add API tests for success, invalid enum values, an empty message, and an oversized message.

Constraints:
- Keep routes thin.
- Put generation logic in a service.
- Do not integrate Gemini yet.
- Do not modify the frontend.

Definition of done:
- The endpoint returns the agreed schema.
- Invalid input returns FastAPI validation errors.
- Tests pass.

Inspect project commands before running them. Report changed files and exact verification results.
```

## Phase 1B: Gemini provider

```text
Read AGENTS.md and use $diplomat-ai-feature-workflow.

Implement GeminiProvider behind the existing LLMProvider interface.

Requirements:
- Default model: gemini-2.5-flash.
- Read configuration from environment variables.
- Use structured output matching GenerateResponse.
- Map timeouts, provider failures, and invalid model output to application errors.
- Keep MockLLMProvider for tests.
- Update .env.example.

Constraints:
- Do not call Gemini from the API route.
- Do not expose raw provider exceptions or API keys.
- Do not require a live API key in the normal test suite.

Definition of done:
- Provider selection works through configuration.
- Unit tests cover successful parsing, timeout mapping, and malformed output.
- Existing API tests remain passing.

Run relevant tests and static checks, then report verified results and limitations.
```

## Phase 1C: frontend integration

```text
Read AGENTS.md and use $diplomat-ai-feature-workflow.

Connect the Next.js form to POST /generate.

Required fields:
- message
- channel
- tone
- goal
- recipient
- language

Required states:
- validation errors
- loading
- success
- API failure
- copy to clipboard

Display:
- email subject when present
- draft body
- preserved points
- removed elements
- warnings

Constraints:
- Use the existing UI system.
- Keep API logic outside presentational components.
- Do not redesign unrelated screens.
- Do not add automatic sending.

Definition of done:
- A user can submit valid input and see the complete response.
- Duplicate submission is prevented while loading.
- Input remains available after an error.
- Relevant frontend tests and build checks pass.
```

## Prompt-change example

```text
Read AGENTS.md and use $diplomat-ai-feature-workflow.

Fix the model behavior where firm messages are softened until the user's boundary disappears.

Before editing:
- Inspect the prompt builder, response schema, validation logic, and evaluation dataset.
- Identify the current root cause.

Required behavior:
- Remove insults and aggression.
- Preserve explicit refusal, conditions, and required actions.
- Do not add an apology unless requested.

Add at least five Thai and English regression cases covering firm boundaries.
Do not claim improvement unless the evaluation is executed.
Report the before/after failures, commands run, and measured results.
```

## Bug-fix example

```text
Read AGENTS.md and use $diplomat-ai-feature-workflow.

Investigate why POST /generate sometimes returns HTTP 500 when the provider wraps JSON in Markdown fences.

Reproduce the issue, identify the root cause, add a regression test, and apply the smallest correct fix.
Do not weaken schema validation and do not silently accept arbitrary text.
Run targeted backend tests and relevant static checks.
```

## Review prompt

```text
Read AGENTS.md and review the current implementation without editing files.

Check:
- architecture violations,
- request/response schema mismatches,
- unsafe logging,
- leaked secrets,
- direct Gemini coupling,
- missing error states,
- intent-preservation risks,
- test coverage gaps.

Rank findings by severity and cite exact files and lines. Do not list speculative issues without evidence.
```

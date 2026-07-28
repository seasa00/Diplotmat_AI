# Current Milestone

## M7 — Repeated `edit_rewrite` reliability evaluation

Status: implemented; acceptance run pending.

The M7 runner executes the existing fixed 12-case `edit_rewrite` suite exactly
five times for 60 case attempts, without changing cases or application
behavior. Separate sanitized JSON and Markdown artifacts aggregate completed
and accepted runs, valid responses, provider structured-output parse categories,
semantic validator reasons, acceptance and valid-response rates, exact provider
calls and spend, plus mean and nearest-rank p95 latency. Its gate requires 5/5
completed and accepted runs, 60/60 valid responses, zero structured-output and
semantic failures, zero unsupported additions, and one provider call per case.
Focused offline tests cover the five-run aggregation and failure grouping. No
live provider or M7 reliability batch was run.

## M6 — Fixed `edit_rewrite` coverage evaluation

Status: implemented; acceptance run pending.

The evaluation runner now defines exactly 12 fixed Thai and English cases for
standalone profanity/personal attacks, mixed substantive insults, complaints,
requests, refusals, boundaries, conditions, deadlines, protected names/dates/
identifiers/numbers, two professional KEEP-only controls, and unsupported-action
traps. Its acceptance gate requires a completed run, twelve valid responses,
removal of unprofessional wording, preservation of protected meaning and
modality, zero unsupported additions, and exactly one provider call per case.
JSON and Markdown artifacts remain sanitized measurements only: no prompts,
complete source text, drafts, provider bodies, or credentials are persisted.
Focused offline runner tests cover the fixed suite, partial/preflight behavior,
diagnostic bounds, percentile calculation, and provider-only failures. No live
provider or 12-case evaluation was run for this milestone.

## M5.5 — `edit_rewrite` structured-output reliability audit

Status: complete.

The OpenRouter path uses strict `json_schema` response formatting for normal
models: `type: json_schema`, `name: generate_response`, `strict: true`, and
the `EditPlan` Pydantic JSON schema, with `provider.require_parameters: true`.
The provider now attaches bounded, content-free rejection metadata for empty,
non-JSON, truncated, missing-field, enum, and provider-error payloads; the
`edit_rewrite` service records it without changing calls, retries, parsing,
schemas, validators, prompts, or model selection. Operation-count mismatches
remain a post-Pydantic edit-plan validator failure with the observed count.
Focused offline regressions cover each category; no live provider was run.

## M5.4 — Thai payment-status recipient-action normalization

Status: complete.

The `edit_rewrite` plan-level recipient-action comparison now evaluates the
assembled body and raw user source consistently. This prevents Thai NFKC
decomposition from incorrectly treating an existing request to confirm payment
status as a new action, while retaining rejection of a changed request to make
or settle payment. Focused offline GenerationService regressions verify the
normalized `DELETE`/`KEEP` plan, one provider call, and assembled output.

## M5.3 — Deterministic `edit_rewrite` operation normalization

Status: complete.

After source-span, operation-count, ID, and order validation, the server now
creates an authoritative normalized plan: standalone unprofessional spans are
`DELETE`, clean substantive spans are `KEEP`, and mixed
substantive/unprofessional spans remain non-empty `REPLACE` operations for the
existing semantic and safety validators. Generation, assembly, response data,
and sanitized operation counts all consume that normalized plan without extra
provider calls or generated replacement wording.

## M5.2 — Narrow `edit_rewrite` prompt alignment

Status: complete.

The `edit_rewrite` prompt now directs standalone profanity, insults, and
personal attacks with no substantive content to `DELETE`, while requiring
mixed substantive/unprofessional spans to use `REPLACE`. Mixed-span
replacements must preserve the statement and request modality exactly, remove
only unprofessional wording, and may not introduce recipient actions, facts,
causes, apologies, commitments, or explanations. Focused regression tests
assert these operation-selection and meaning-preservation instructions.

## M5.1 — Bounded diagnostics for `edit_rewrite` rejections

Status: complete.

`edit_rewrite` now records only bounded failure metadata for safely rejected
plans: the validation stage/category, span and operation metadata, replacement
presence, and expected/observed operation counts. The evaluation runner adds
the case ID without persisting source text, replacement text, prompts, drafts,
or credentials. Historical M5 artifacts contain only the prior generic error,
so their three rejection stages cannot be determined retrospectively.

The latency p95 uses nearest-rank percentile calculation; the six-case M5
artifact is corrected to 2247.08 ms.

## M4 — Four-case live `edit_rewrite` smoke runner

Status: complete.

Changed files:

- `evaluation/edit_rewrite_smoke.py`
- `backend/tests/test_edit_rewrite_smoke.py`
- `docs/CURRENT_MILESTONE.md`

The runner reuses the four fixed synthetic cases, executes sequentially, records
sanitized measurements and exact OpenRouter usage cost after every case, and
continues after individual failures. It makes no application behavior changes.

Live smoke result: 4/4 valid responses, four provider calls, $0.0008257000
exact OpenRouter spend, and all acceptance-gate safety counters at zero.

# Current Milestone

## M9.4.2E — Server-authoritative Thai style rewrite activation

Status: implemented and verified locally without live providers.

Clean Thai edit spans now receive a bounded server-derived rewrite requirement
before the one-call EditPlan prompt is built. Rigid Soft/Balanced wording is
`rewrite_required`, while professional controls and Firm wording remain
`rewrite_not_needed`; the prompt makes KEEP unsuccessful for required spans.
Required spans can return a primary and conservative model-authored replacement;
both use the existing strict semantic and safety validation, with a safe KEEP
fallback only when clean candidates cannot preserve protected meaning. Hostile
or mixed-hostile spans remain on the strict sanitization path and cannot use the
clean-style fallback. Sanitized accounting and the Thai naturalness gate now
separate required cases, activation, conservative use, and fallback counts,
requiring 70% required activation with zero meaning/safety regressions. Focused
pytest, Python compilation, and `git diff --check` pass; no live provider was run.

## M9.4.2D — Email/Chat channel contract audit and repair

Status: implemented and verified locally without live providers.

The controlled request mapping and frontend values remain `email`/`chat`; the
edit-rewrite final assembly now keeps Email subjects deterministic and Chat
subjects null. A clearly Thai raw response cannot fall back to the English
generic subject when the language selector remains at its default, while English
general fallback remains `Workplace message`. The edit-plan prompt now carries
channel metadata and prohibits channel-only Subject prefixes, greetings, and
sign-offs; the UI likewise hides and excludes an old Email subject when switched
to Chat. Invalid channel input is a local 422 with zero provider calls, while
provider and invalid-model failures retain bounded 502 handling. Focused channel
tests, frontend Vitest, TypeScript checking, Python compilation, and `git diff
--check` pass; no live provider was run. Existing unrelated Thai semantic
regression failures remain outside this audit.

## M9.4.2C — Safe Thai style-rewrite fallback and activation accounting

Status: implemented and verified locally without live providers.

For clean Thai Soft/Balanced optional style replacements only, actor,
protected-content, negation, or condition semantic failures now safely downgrade
that operation to `KEEP`; hostile/mixed spans, deletes, malformed plans, provider
errors, and unsupported additions still reject. Sanitized metrics and Thai
naturalness artifacts now record style request/activation/fallback fields and
separate reliability, safety, and style-quality gates; a fallback alone cannot
claim naturalness acceptance. The Thai prompt now explicitly protects actors
(including implicit subjects), negation, conditions, identifiers, and substantive
meaning, directing the model to `KEEP` when it cannot preserve them. Focused
offline tests, Python compilation, and `git diff --check` pass; no live suite was run.

## M9.4.2B — Reliable Thai delivery-style activation

Status: implemented and verified locally without live providers.

The Thai edit-plan prompt now tells Soft and Balanced to select model-authored
`REPLACE` operations for clean substantive wording that is rigid, blunt,
confrontational, overly direct, or unnatural, rather than defaulting to `KEEP`.
It retains discretion for already natural wording. Firm continues to prefer
`KEEP` for clear professional text and permits replacement only for hostility or
clearly unnatural wording. Prompt and replacement validation now preserve the
explicit Thai actor identities `ฉัน`, `ผม`, `ดิฉัน`, `เรา`, `คุณ`, `ทีม`, and
`ผู้รับ`, and prevent actor additions to implicit-subject source text. No
provider calls, retries, API contracts, schemas, frontend, or evaluation cases
were changed. Focused edit-rewrite tests, Python compilation, and `git diff
--check` pass; no live provider was run.

## M9.4.2A.1 — OpenRouter provider-error classification hardening

Status: implemented and verified locally without live providers.

OpenRouter now detects `finish_reason=error`, explicit provider error metadata,
and malformed/missing choices before structured parsing, maps these boundedly to
the existing provider error, and records only sanitized response metadata. JSON
is classified as `truncated_json` only for an incomplete JSON document from a
normal generation finish; successful structured responses now retain the same
bounded finish, usage, format, and content-shape metadata for probe comparison.
The targeted Thai probe records provider failures separately without persisting
provider response content. Focused provider, edit-rewrite, and probe tests plus
`git diff --check` pass; no provider calls, retries, prompts, validators,
normalization, schemas, cases, or models were changed.

## M9.4.2A — Targeted Thai structured-output reliability probe

Status: implemented offline; live probe not run.

A separate module entry-point runner now targets only the three historical
`truncated_json` Thai cases, exactly three sequential attempts each (nine total).
It persists separate JSON and Markdown artifacts containing only sanitized
attempt metadata and aggregate completion, valid-response, truncation,
finish-reason, exact-call/spend, and latency measurements. Focused offline
tests verify the fixed nine-attempt schedule, truncation aggregation, and
artifact field bounds. No production behavior, prompt, validator, provider,
model selection, or existing 13-case suite was changed.

## M9.4 — Thai naturalness and delivery-style calibration

Status: implemented; verified locally without live providers.

The Thai naturalness evaluator now has a sanitized live runner for the fixed
13-case set. It maps each case's raw message, delivery style, and channel into
the existing controlled `GenerateRequest`, runs `edit_rewrite` sequentially
against the configured OpenRouter model, and permits exactly one provider call
per case. Its JSON and Markdown artifacts contain only case IDs, styles,
channels, booleans, counts, exact cost, latency, and bounded diagnostics—never
source or draft text, prompts, replacements, credentials, or provider bodies.
Focused offline runner tests cover successful aggregation and sanitized failure
diagnostics; the live suite was not run.

Thai `edit_rewrite` output now permits model-authored replacements for clean
substantive spans in Soft and Balanced styles while retaining the existing
semantic and safety validation path. Firm still prefers deterministic `KEEP`
for already-professional substantive wording. Thai request, refusal, condition,
complaint, protected-name, recipient-action, and semantic concept detection is
broader and canonicalized so natural synonyms can be validated without allowing
new actions or facts. Standalone attacks remain deterministic `DELETE`, mixed
substantive attacks still require `REPLACE`, and assembly now restores source
boundary whitespace while removing deletion/replacement spacing artifacts.
Style-specific Thai prompt rules distinguish cooperative Soft, concise natural
Balanced, and explicit professional Firm without weakening refusals, deadlines,
conditions, or boundaries. A fixed 13-case offline Thai set covers the required
workplace situations, both channels, and all three styles. Focused backend,
prompt, API, service, and smoke tests plus `git diff --check` pass; the public API,
frontend design, provider-call count, and live-provider behavior are unchanged.

### M9.4.1 — Thai naturalness failure audit

Status: audited offline; no provider calls and no generation-policy repair in this
audit. The prior three `truncated_json` rejections cannot be attributed
retrospectively because their sanitized artifact retained only parse category and
content length. Future rejected structured responses now retain only bounded
completion metadata: finish reasons, requested maximum tokens, usage counts,
response-format type, provider, model, and content length. The request does not
set `max_tokens`, uses strict `json_schema`, and the parser classifies incomplete
JSON before any extraction fallback; this leaves provider behavior, schema output
generation, and prompt length unproven until a later live audit.

Offline exact-case checks show a soft Thai deadline rewrite can retain the
protected deadline and impossibility meaning, while adding an explicit first
person to the original impersonal Thai statement is rejected by actor safety.
The firm mixed-criticism case accepts removal of the insult when the second-person
actor and incomplete-information criticism remain; removing that actor is a real
protected-meaning change, not a detector false positive. Prompt payload and
normalization already carry the delivery style and permit Thai Soft/Balanced
`REPLACE`; therefore the eight `transformation_activated=false` outcomes reflect
model `KEEP` plans, not evaluation blindness. Partial-run gates now report zero
unsupported additions among evaluated responses separately from incomplete
quality evaluation. Focused offline tests and `git diff --check` pass; no live
suite was rerun.

## M9.3 — User-friendly progressive-disclosure UX redesign

Status: implemented; verified locally.

The frontend now leads with optional received context, the authoritative user
message, channel, delivery style, and one clear “Make it diplomatic” action.
Scenario, recipient, language, desired outcome, and guardrails are available
from a stateful Advanced options disclosure, preserving the exact existing
request payload and defaults. Results distinguish Ready to send from Needs
review, keep email subjects separate from chat, and present concise
preservation indicators with accessible loading, error, and copy feedback.
The desktop result panel is sticky when space permits and layouts stack without
horizontal overflow on mobile. Focused frontend tests, TypeScript checking, the
production build, and `git diff --check` pass locally. No backend, provider,
prompt, validation, normalization, API, or evaluation behavior was changed.

## M9.2 — Diplomatic delivery styles for `edit_rewrite`

Status: implemented; verified locally.

`edit_rewrite` now accepts exactly three delivery styles through the existing
`tone` field: soft, balanced, and firm. Soft reduces unnecessary confrontation
without weakening protected meaning; balanced is the default professional,
clear delivery; and firm preserves explicit refusals, conditions, modality, and
deadlines while remaining non-threatening. Legacy tone values and requests
without a tone use balanced behavior for this workflow. The prompt, strict
structured edit plan, deterministic normalization, raw-response authority,
received-message context boundary, and one-provider-call flow are unchanged;
replacement validation additionally rejects retained unprofessional wording and
weakened protected modality. Focused mocked backend tests, frontend tests,
TypeScript checking, the production build, and `git diff --check` pass; no live
provider was run.

## M9.1 — Minimal cozy frontend UI refinement

Status: implemented; verified locally.

The frontend retains the controlled rewrite flow and request behavior while
refining its visual hierarchy into a calm, warm-neutral workspace. Form steps
now have clearer visual rhythm, grounded Must include guidance, and accessible
loading feedback. The generated-draft experience separates the draft, checks,
warnings, and transformation summary; email subjects remain separate and chat
drafts never render an empty subject. Mobile layouts remain single-column and
overflow-safe. No backend, provider, prompt, validation, normalization, API,
or evaluation behavior was changed. `npm test -- --run`, `npm run typecheck`,
`npm run build`, and `git diff --check` pass locally.

## M9 — Production-quality frontend UI/UX and responsive polish

Status: implemented; verification pending.

The frontend now presents the controlled rewrite flow as five clear steps,
with explicit required/optional labels, concise field guidance, and a visible
primary action. Results separate email subjects from readable draft bodies,
omit empty chat subjects, show ready-to-send checks, warnings and
transformation data, and give accessible copy feedback. Loading, safe generic
errors, and the scoped Must include 422 error remain user-controlled and
preserve submitted values. Responsive CSS now stacks layouts at narrower
widths, protects long text from overflow, and provides keyboard focus and live
status support. No backend, provider, prompt, validation, normalization, API,
or evaluation behavior was changed.

## M8.1 — `must_include` provenance validation and safe UX errors

Status: implemented; focused tests passing.

Before provider generation begins, `/generate` now verifies every non-empty
`must_include` value against `raw_response` with Unicode NFC normalization,
case-insensitive comparison, and normalized whitespace. Missing values return a
safe 422 with only the public missing item names, and the frontend shows that
error directly beside Must include. Provider/server failures retain the existing
generic public error. Focused mocked tests cover English and Thai matching,
multiple missing values, and zero provider calls on rejection; no live provider
was run.

## M8 — `edit_rewrite` frontend/backend integration

Status: implemented; focused tests passing.

The frontend submits the controlled `edit_rewrite` workflow fields through the
existing `/api/generate` rewrite to `POST /generate`, including received context,
raw response, scenario, required points, and prohibited statements. It renders
email and chat drafts, warnings, ready-to-send checks, and transformation data;
submission is disabled while pending, errors are bounded to public text, and the
draft can be copied. Focused frontend and mocked-backend integration tests cover
the controlled email/chat flow without a live provider.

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

# Current Milestone

## M9.13 — Conservative Baseline Comparison

On the 16 reused M9.12B cases, EditPlan accepted 15 drafts and delivered 6 jointly usable responses. Recorded Direct Rewrite accepted 10 and delivered 3 jointly usable responses. EditPlan accepted 9 material errors and 1 unsupported addition. Direct Rewrite accepted 5 of each. Neither engine passed either tone group. The 16 new calls cost $0.00301681. One EditPlan reached the 512-token limit and failed parsing. [Comparison report](../evaluation/m913-comparison-report.md) · [Case review](../evaluation/m913-baseline-review.md) · [Raw candidates and validation outcomes](../evaluation/m913-baseline-results.json)

## M9.12B — Independent Holdout Evaluation

Completed one Gemini 2.5 Flash-Lite run with the calibrated experimental Direct
Rewrite engine. The prototype failed the frozen acceptance gate. All 16 cases
were schema-valid, 10 passed automated validation, and 3 were jointly usable
after editorial review. Five validator-accepted drafts had material errors, and
five contained unsupported additions. Neither Thai tone group met the combined
differentiation and fidelity criterion.

The run made 16 calls, one per case, with a 512-token completion limit and zero
retries or fallbacks. Provider-reported spend was **$0.0020789** against the
**$0.01** monitored target. Production continues to use its existing defaults.
The prompts and calibrated validator used their pre-holdout versions.

See the [frozen protocol](../evaluation/m912-holdout-protocol.json),
[raw results](../evaluation/m912-holdout-results.json),
[editorial review](../evaluation/m912-holdout-review.md), and
[holdout report](../evaluation/m912-holdout-report.md).

## M9.12A — Offline Validator Calibration

Complete. Gemini 2.5 Flash-Lite is the selected prototype candidate. Production
defaults stay in place until integration. Calibration applies to the opt-in
Direct Rewrite validator.

The offline replay parsed all 66 recorded outputs with the original model-specific
schemas. It uses the recorded M9.11 decisions as the baseline and joins the
blinded editorial judgments to models through the answer key. A positive means
the validator rejected a material meaning change or retained hostility. A negative
means it accepted a faithful, professionally usable draft. The nine editorial
gray-area drafts and one schema failure count toward acceptance totals and sit
outside the semantic confusion counts.

| Model | Accepted before → after | True positives | True negatives | False positives | Material false negatives |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gemini 2.5 Flash-Lite | 14/22 → 15/22 | 6 → 6 | 12 → 13 | 1 → 0 | 0 → 0 |
| Qwen3.5 Flash | 16/22 → 12/22 | 4 → 7 | 10 → 11 | 1 → 0 | 3 → 0 |
| GPT-4.1 Mini | 14/22 → 11/22 | 5 → 10 | 8 → 9 | 1 → 0 | 5 → 0 |
| Total | 44/66 → 38/66 | 15 → 23 | 30 → 33 | 3 → 0 | 8 → 0 |

The shared-subject English refusal now passes for every model. Thai refusal
recognition separates deliberate refusal, inability, and factual negation.
The vendor Balanced drafts still fail because they recast recipient non-sending
as sender non-receipt. The checks also detect retained rhetorical hostility,
material omissions, changed actors, expanded actions, moved timing, and
changed prerequisites in recognized constructions. Existing unsupported-content
checks remain active.

Five accepted drafts still need editorial review. They are Gemini's
`unseen-th` reply-thread subject and `english-customer` implication of prior
investigation, Qwen's `customer` implication of a previous submission, and
GPT's `invoice` subject implying a new request and `english-customer` implicit
missing-number fact. Qwen's `hours` response still fails its original schema.
The semantic rules cover observed constructions and tested paraphrases.
Their performance on unseen language remains unmeasured.

Run `python -m evaluation.m912a_validator_replay` to reproduce the counts and
list changed decisions and remaining accepted issues. The focused tests passed
(55), the complete backend suite passed (484), and `git diff --check` passed.
The replay made zero live LLM requests.

## M9.11B.2 — Full Model Comparison

Completed under the approved monitored budget policy. The existing
`--responses` resume option reused all 10 pilot responses and scheduled only
the remaining 34 pairs. Every call reported usage and cost. Combined candidate
spend was **$0.012695425**, including **$0.002829925** from the pilot, against
the **$0.04** target. The evaluator kept the 512-token completion cap, one
sequential attempt per pair, and disabled retries and fallbacks.

Qwen3.5 Flash produced 21/22 schema-valid drafts and 16/22 validator
acceptances. GPT-4.1 Mini and historical Gemini Flash-Lite both produced 22/22
schema-valid drafts and 14/22 acceptances. In this sample Qwen had the lowest
cost per accepted response, and Gemini had the most natural Thai drafts. All
three received the same false-positive English refusal rejection. The review
also identifies material false negatives in the candidate runs.

See the [comparison report](../evaluation/m911-full-report.md),
[raw results](../evaluation/m911-full-results.json),
[blinded review](../evaluation/m911-full-blinded-review.md), and
[answer key](../evaluation/m911-full-answer-key.md).

## M9.11B.1 — Live Pilot Evaluation

Status: completed under product-owner-approved monitored budget mode. The five
prepared cases ran once per candidate, sequentially, with a 512-token
completion cap and zero retries or fallbacks. Every call reported usage and
cost. OpenRouter billed **$0.002829925** for 10 calls against the **$0.04**
target. Each dispatch checked the remaining target against the price of the
full completion allowance and an input estimate with explicit headroom.

| Model | Validator acceptance | Mean latency | Cost for five cases |
| --- | --- | --- | --- |
| Qwen3.5 Flash | 3/5 | 1.160 s | $0.000353925 |
| GPT-4.1 Mini | 4/5 | 1.920 s | $0.002476000 |
| Gemini Flash-Lite, historical | 3/5 | 1.149 s | $0.000573200 |

All three models preserved the English refusal in identical wording, and the
validator rejected all three. Qwen returned a readable working-hours draft
outside the required JSON wrapper. Qwen and GPT-4.1 Mini retained the speaker
in the customer email, but each added an unsupported implication. The pilot
is too small to establish a general editorial preference.

The [blinded editorial review](../evaluation/m911-pilot-blinded-review.md) is
paired with a separate [answer key](../evaluation/m911-pilot-answer-key.md).
The [raw results](../evaluation/m911-pilot-results.json) preserve every
candidate and the original spend and timing for replay. Pass the raw results
to the full offline comparison with `--responses` to reuse all 10 pairs and
prepare the other 34. The monitored target has $0.037170075 left after this
pilot, with the historical Gemini cost accounted for separately.

## M9.11B.1 — Small Pilot Evaluation

Prepared offline with five existing M9.10.2 cases. Each case has one request
per candidate model, for 10 total, with the M9.11A.1 prompts, schemas,
validators, pinned prices, and 512-token completion cap.

| Case | Coverage |
| --- | --- |
| `requirements-balanced` | Thai professional reframing |
| `hours` | Conditional refusal |
| `invoice` | Payment and preservation of 15,000 baht |
| `customer` | Speaker attribution |
| `english` | English inability and separate refusal |

The verified reservation uses Alibaba's 991,808-token prompt ceiling and the
OpenAI route's 1,047,576-token context ceiling as its input bound. The
worst-case text-token reservation is **$2.42225120** for the pilot and
**$10.65790528** for the full comparison. Even the lower single-request
reservation, $0.06460064 for Qwen, exceeds the $0.04 cap. The maximum request
count under guaranteed-cap mode was **0**. OpenRouter provides native token counts after
generation, so the historical Gemini counts cannot establish a tighter
guaranteed input bound for either candidate. The preparation step ran offline.
[Alibaba endpoint](https://openrouter.ai/api/v1/models/qwen/qwen3.5-flash-02-23/endpoints) · [OpenAI endpoint](https://openrouter.ai/api/v1/models/openai/gpt-4.1-mini/endpoints) · [OpenRouter token accounting](https://openrouter.ai/docs/api_reference/overview)

Generate the pilot plan with
`python -m evaluation.m911a_model_comparison /path/to/new-pilot-dir --pilot`.
When a pilot can run, keep its response fixtures, including rejected candidates
and original timings. Pass the same `--responses` file to the full offline
comparison without `--pilot`. It matches results by case and model, replays
them through the same validators, and leaves those pairs out of the pending
request manifest. All 10 recorded pilot responses leave 34 pending. Budget
preflight continues to account for the full 44-request experiment.

## M9.11A.1 — Preflight Repair

Status: verified offline. Live generation remains blocked at preflight.

The M9.10.2 launch trace dated 2026-12-23 records the temporary
`diplomat-m9102-single-20261223/run.py` wrapper and its live invocation.
That wrapper set `max_tokens: 512` in the outbound body before delegating
to the HTTP transport. It also disabled provider fallbacks and capped input
and output rates at $0.10 and $0.40 per million tokens. The workspace runner
and saved response usage omit the outbound override. The earlier M9.11A
description of the historical run as uncapped was incorrect.

Both candidate requests now carry `max_tokens: 512`. The pinned Alibaba and
OpenAI endpoints advertise support for that parameter. Routing requires
parameter support, fixes one provider per model, disables fallback, and caps
input/output rates at the table below with a zero per-request fee.
[Alibaba endpoint](https://openrouter.ai/api/v1/models/qwen/qwen3.5-flash-02-23/endpoints) · [OpenAI endpoint](https://openrouter.ai/api/v1/models/openai/gpt-4.1-mini/endpoints) · [OpenRouter routing limits](https://openrouter.ai/docs/guides/routing/provider-selection#max-price)

The experimental GPT-4.1 Mini schema requires `draft.subject` and permits
`null`. It retains the original nonempty string constraint. Offline replay
rejects a missing subject at schema parsing and uses the existing channel
validator to require a nonempty email subject and a null chat subject.
The adapter checks the emitted strict schema before dispatch. Compatibility
was checked against the documented strict mode rules and mock responses.
[OpenAI strict schema rules](https://developers.openai.com/api/docs/guides/structured-outputs#all-fields-must-be-required)

At the recorded Gemini input volume and the full 512-token output allowance,
the 44-request estimate is $0.03051795. That input volume is an estimate for
the new endpoints. OpenRouter has no pre-request native token count, so the
conservative reservation uses the published prompt or context ceilings and
the pinned rates. Text token costs alone reserve $10.65790528 for the full
batch. The $0.04 cap cannot be established with the available input evidence,
and the adapter exposes only offline preparation and replay.
[OpenRouter token accounting](https://openrouter.ai/docs/api_reference/overview) · [OpenRouter budget guidance](https://openrouter.ai/blog/llm-cost-per-customer/)

## M9.11A — Controlled Model Comparison preparation

Status: prepared offline, with preflight revised in M9.11A.1. The comparison uses the
22 recorded M9.10.2 cases, the existing Gemini Flash-Lite outputs, and the same
Direct Rewrite prompts, validators, and sampling settings.
The plan contains one request per case for each candidate, 44 total, with
provider and model fallback disabled and zero retries.

| OpenRouter model | Pinned provider | USD per million input / output | Structured output |
| --- | --- | --- | --- |
| `qwen/qwen3.5-flash-02-23` | Alibaba | $0.065 / $0.26 | Advertised. Optional reasoning is disabled in the request. [Endpoint metadata](https://openrouter.ai/api/v1/models/qwen/qwen3.5-flash-02-23/endpoints) |
| `openai/gpt-4.1-mini` | OpenAI | $0.40 / $1.60 | Advertised. The endpoint lists no reasoning parameter. [Endpoint metadata](https://openrouter.ai/api/v1/models/openai/gpt-4.1-mini/endpoints) |

Applying the listed endpoint prices to the historical input and output token
counts estimates $0.01193841 for both candidates.

Run `python -m evaluation.m911a_model_comparison /path/to/new-output-dir`
to generate the mock-only request manifest, budget preflight, blinded review
template, and separate answer key. The optional `--responses` flag replays
recorded HTTP fixtures locally and writes raw results, including rejected
choices captured before parsing and validation. Include `case`, `model`,
`http_status`, `payload`, and any original elapsed `seconds` per fixture.
The template includes the historical
drafts and empty slots for the two candidates. Score complete drafts with
per-case randomized labels, then review Soft/Balanced/Firm tracks across
matched inputs. Use the answer key after editorial scoring to compare
validation acceptance, latency, and provider-reported spend. Account for
channel differences in the requirements style group.

## M9.10.2 — Diplomatic Reframing v1.2

Status: one live evaluation completed. Experimental language quality remains mixed, with both substantive failures and validator false positives.

[Writing style specification](WRITING_STYLE_SPEC.md) defines Soft, Balanced, and Firm. The Direct Rewrite prompt applies these styles to natural workplace Thai, removes rhetorical hostility, and preserves source-authorized meaning. The Balanced reference illustrates the order of facts, prerequisites, and authorized next steps. A conditional refusal alone gives no authorization to promise future work.

The live evaluation used the 16 recorded M9.10 inputs with their original settings plus two unseen Thai inputs in all three styles. It made 22 OpenRouter requests with `google/gemini-2.5-flash-lite`, one per case, with zero retries. All 22 raw candidates were captured before parsing and validation. Provider-reported cost was $0.0025674, with 20,574 input and 1,275 output tokens. Mean latency was 1.249 seconds, with a median of 1.1445 seconds.

The validator accepted 14/22. Editorial review found that candidates consistently removed rhetorical hostility, but some weakened refusals, altered speaker or recipient attribution, or introduced unsupported wording. The English workload rejection was a clear false positive. The unseen vendor email showed distinct styles with uneven fidelity, while Balanced and Firm were closer in the unseen handoff chat.

The [raw results](../evaluation/m9102-diplomatic-results.json), [case-by-case review](../evaluation/m9102-diplomatic-review.md), and [style comparison](../evaluation/m9102-style-comparison.md) record inputs, outputs, and findings. The earlier focused offline verification passed 191 tests, including candidate capture for accepted, rejected, and malformed responses.

## M9.10 — Natural Rewrite Quality Recovery

Status: experimental implementation and 16 live Flash-Lite requests complete; product-owner language decision pending. The isolated Direct Rewrite engine now uses an explicit speaker, source-authority, output-language and delivery-style prompt with four small quality references, and requests only a structured subject/body draft in one call without retries. The default generation mode, public API and frontend are unchanged.

The run captured every raw structured draft before validation. Live validation accepted 14/16; after a focused offline correction to a false-positive commitment check, replay still accepted 14/16, with a different rejected case. The coworker draft omitted an explicit refusal, the English workload draft weakened a refusal, and one accepted customer draft added unsupported resolution language. Thai language and channel contracts held in this 16-case sample, but several drafts remained mechanical or generic. Total actual OpenRouter cost was $0.0016734 for 12,994 input and 935 output tokens; mean latency was 1.192 seconds. Focused offline tests passed (24 cases), and `git diff --check` passed. See `evaluation/m910-natural-results.json` for complete per-case raw outputs and measurements and `evaluation/m910-natural-review.md` for side-by-side language review and findings. Do not migrate the engine or declare product acceptance without owner review. If quality remains inadequate, compare application models under the same controlled rubric.

## M9.9.1 — Raw language quality evaluation

Status: 12/12 live Direct Rewrite requests completed; paired blinded review and answer key prepared.

The updated runner captured all 12 raw structured drafts before validation. All input/settings match M9.9 EditPlan records and were reused. Direct Rewrite had 1/12 accepted, 11/12 rejected by existing validation. No prompts, validators, production routing, or frontend were changed. See docs/M9_9_1_BLINDED_REVIEW.md, docs/M9_9_1_ANSWER_KEY.md, and evaluation/m99-direct-raw-results.json. Rejection labels and evidence are provisional where semantic review is required. Do not select an architecture before owner review.

## M9.9 — Natural language rewrite experiment

Status: implementation and 24 live calls complete; human A/B preference review blocked by missing rejected candidate capture in the initial run. EditPlan accepted 12/12; experimental direct rewriting accepted 0/12 under reused validation. This does not establish language superiority. See docs/M9_9_REWRITE_EXPERIMENT.md and evaluation/direct-rewrite-ab-results.json for actual outputs, rejection reasons, costs, validation limitations and migration guidance. Production engine remains selected. The runner now captures rejected synthetic candidates for a future budgeted run. Full backend verification passed, 434 tests.

## M9.7 — Architecture review and prototype recovery

Status: seven-case live acceptance run successful; broader reliability and browser smoke verification pending.

### Diagnosis and bounded recovery

The configured runtime used OpenRouter, google/gemini-2.5-flash-lite, and
edit_rewrite. Two initial live requests returned valid EditPlans but failed
semantic validation with edit_unsupported_cause and
edit_plan_mixed_span_requires_replace. The historical manual 502 has no
captured diagnostics and cannot be attributed retrospectively.
An intermediate seven-case run additionally exposed edit_replace_refusal_weakened,
edit_unsupported_fact for a faithful Thai inability paraphrase, and
edit_plan_unexpected_replacement_text for unused conservative KEEP text.

The edit flow previously inherited a long system prompt asking for draft,
analysis, warnings and readiness fields absent from EditPlan. Its user prompt
also marked hostile spans rewrite_not_needed and offered a general KEEP escape.
The recovery supplies an EditPlan-specific system prompt, explicit source-derived
sanitization metadata and minimal-edit instructions. Existing Thai meaning
equivalence now recognizes ทำไม่ทัน and ทำเพิ่มไม่ทัน alongside formal
inability wording. Forced KEEP/DELETE normalization clears both unused
replacement fields. Semantic rejection of changed refusal or invented cause
remains enforced. No additional model call or retry was introduced.

### Architecture decision

A targeted EditPlan repair offers the smallest migration risk and retains
existing intent, number, deadline, actor and hostility checks. This is selected
with a bounded prompt simplification. B, a broader EditPlan simplification,
could reduce duplicated rules and maintenance burden but needs measured
false-rejection coverage before removing checks. C, direct structured rewriting,
could improve Thai/English fluency and reduce span-copy tokens, but its
intent, hostility and unsupported-addition reliability is unmeasured here.
It would require a new evaluation baseline, migration and rollback approval.
No evidence justifies a fourth architecture.

Current weaknesses include lexical English restrictions, bounded Thai meaning
patterns, missed hostility outside recognized patterns, punctuation-based
segmentation, duplicate source spans in model output, and a long user prompt.
These limit naturalness and can reject valid paraphrases. Essential deterministic
checks also cannot prove complete semantic fidelity. Direct rewriting would
reduce implementation complexity but move more preservation responsibility to
the model. Neither approach establishes deployment readiness by itself.

### Actual verification

The final acceptance run exercised POST /generate through FastAPI ASGI transport
with the real configured OpenRouter provider and no mocked model responses.
Balanced delivery was used throughout, with Thai or English selected explicitly.
All seven returned HTTP 200 with one provider call each.

| Case | Channel | Observed preservation | Seconds | Provider cost USD |
| --- | --- | --- | --- | --- |
| Thai workload refusal | Chat | Unfinished work, tomorrow, actor and explicit refusal retained; hostile opener removed | 2.01 | 0.00019670 |
| Thai revision complaint | Email | 8 rounds, unresolved work and inability today retained; profanity removed | 1.64 | 0.00011639 |
| Thai working-hours boundary | Chat | Original condition and refusal retained | 1.60 | 0.00016790 |
| Thai payment condition | Email | Delivered work, unpaid 15000 and payment condition retained | 1.51 | 0.00017370 |
| English workload refusal | Chat | Both substantive statements and tonight retained; opener deleted | 1.78 | 0.00015339 |
| Unseen Thai file/payment condition | Chat | Actor, file refusal, 2500 and payment condition retained; profanity removed | 1.51 | 0.00018750 |
| Unseen English report/revision refusal | Email | Report deadline tomorrow and refusal retained; profanity deleted | 1.68 | 0.00015419 |

Human inspection of these synthetic outputs found no invented promises,
apologies, agreements or commitments. Thai transformed outputs were understandable
and professional. Clean KEEP outputs retained their original conversational style.
Email subjects were present and Chat subjects null. The existing stale-result
component regression passed. A browser-level live clipboard check was not run.

The final run consumed 10238 tokens, cost USD 0.00114977, and averaged 1.68 seconds.
The complete session used 16 live requests and cost USD 0.00335839, including
diagnosis and unsuccessful intermediate requests. Sanitized usage and rejection
metadata are recorded in evaluation/m97-recovery-results.json.
429 backend tests and 10 frontend tests passed. TypeScript checking, production
build and git diff --check passed. The backend retains one Starlette deprecation
warning. No deployment was performed. Next verification should exercise the
running browser and repeat the synthetic acceptance suite across multiple runs.


## M9.6.2A — Preservation verification

Status: verified offline.

Mocked EditPlans exercise successful Thai mixed-hostility replacements and English opener deletion through generation, normalization, validation, and response assembly. Regression controls reject changed or missing numbers, changed deadlines and actors, missing refusals, unsupported commitments or apologies, retained hostility, and hostile KEEP operations. Each case verifies one provider call. Live provider verification remains pending.

## M9.6.2 — Transformation engine repair

Status: implemented; offline verification complete.

Expanded shared hostility detection, enforced sanitization during normalization and final assembly, cleared prior drafts on submission, and changed the Thai-first form default language to Thai. Offline regressions cover the reported examples and stale results. Live provider verification remains pending.

## M9.5 — Satirical Workplace UI/UX Redesign

Status: implemented; local verification complete, browser smoke check pending.

Reworked the frontend into a Thai-first, single-page workplace utility with a
minimal `diplomat.` identity, compact hero, six synthetic scenario chips, and
accessible segmented Chat/Email and Soft/Balanced/Firm controls. Examples fill
the existing received-message and raw-response fields without generating; when
the form has user edits, an explicit confirmation is required before an
example replaces the message or scenario values.
Advanced scenario, recipient, language, desired outcome, must-include, and
must-not-say settings remain available and collapsed by default. The focused
result keeps the channel-appropriate draft, copy action, review reminder, and
user-facing warnings, with preservation details tucked away; internal
readiness diagnostics are no longer shown. Provider errors now use concise
Thai guidance, input is retained on failure, and the footer reflects external
AI processing and cautions against confidential content. The API payload,
frontend/backend integration, validations, and delivery-style enum values are
unchanged. Frontend unit tests, TypeScript type checking, production build, and
`git diff --check` pass. Browser-based visual/responsive verification is pending.

M9.4.2E live verification remains pending. Thai style optimization is deferred.
Next milestone: M9.6 Prototype Smoke Test.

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

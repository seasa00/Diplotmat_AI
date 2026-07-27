# Verified Plan/Draft Four-Case Smoke Report

## Outcome

The suite was invoked exactly once with the two requested Flash-Lite model
overrides after loading the repository-root `.env` in the same shell.
`OPENROUTER_API_KEY` was confirmed present without printing its value.

The existing runner aborted during the first fixed case. It propagated the safe
`INVALID_MODEL_RESPONSE` error instead of recording that rejection and
continuing through the remaining cases. No code, prompts, validators, schemas,
cases, ranking logic, or expectations were changed.

## Results

| Metric | Observed result |
| --- | ---: |
| Valid responses | 0 |
| Safely rejected responses | 1 |
| Valid plans | 0 |
| Successful PlanPatch repairs | 0 |
| Deterministic semantic passes/failures/ambiguities | 0 / 0 / 0 |
| Bounded verifier calls | 0 |
| Verifier verdicts | None |
| Ambiguity resolution rate | Not measurable |
| Correction usage | 0 |
| Unsupported commitments | 0 observed; 0 cases reached draft evaluation |
| Provider calls: plan extraction | 2 |
| Provider calls: PlanPatch | 0 |
| Provider calls: candidate generation | 0 |
| Provider calls: semantic verification | 0 |
| Provider calls: candidate correction | 0 |
| Total provider calls | 2 |
| Mean latency | Not measurable |
| p95 latency | Not measurable |
| Exact OpenRouter spend | Not recoverable from emitted output |

The two plan-extraction provider calls comprise the initial call and its one
safe structured-output retry. Because that retry had already occurred,
`GenerationService` re-raised the subsequent plan-validation failure rather
than attempting PlanPatch.

## Per-case root cause

- `explicit-refusal`: safely rejected at communication-plan validation with
  `recipient_action_relationship_evidence_mismatch`. A recipient-action
  relationship component was not an exact normalized substring of the
  authorized source. Candidate generation, semantic verification, and
  correction were not reached.
- `conditional-boundary-timing`: not started because the runner aborted on the
  preceding safe rejection.
- `complaint-no-commitment`: not started because the runner aborted on the
  preceding safe rejection.
- `external-allegation-separation`: not started because the runner aborted on
  the preceding safe rejection.

## Configuration note

The runner itself hard-codes `verified_plan_draft` and two candidates, and its
defaults disable approved-example retrieval, enable the LLM semantic verifier,
and bound it to three checks. The corresponding repository `.env` variables
were not set to the expected literal values. The runner does not consume
`ENABLE_SANITIZED_EVALUATION_ARTIFACTS`; this report and JSON retain no raw
message or credential.

## Decision

The observed result falls in the `0–1/4 valid` decision bucket, although the
denominator is incomplete because only one case started. Freeze
`verified_plan_draft` and recommend an anchor-preserving rewrite before another
live suite. The 12-case Flash-Lite suite is not justified by this run.

## Measurement limitations

The exception path closed the recording client and exited before the runner
printed its accumulated result. Consequently, it emitted neither latency nor
exact OpenRouter cost, and those values cannot be reconstructed honestly from
the captured output. The three unstarted case outcomes are not inferred.

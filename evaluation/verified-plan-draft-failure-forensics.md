# Verified Plan/Draft Failure Forensics

## Scope and evidence limits

This was an offline audit. No provider request was made and no prompt, validator,
schema, example, or application behavior was changed.

The smoke artifacts retained failure categories and selection metadata, but did
not retain the CommunicationPlan JSON, candidate subjects/bodies, corrected
candidate output, or corrected assessment details. Except for Candidate B's
proven `subject=null` in the conditional email case, generated wording is
therefore unavailable. This report does not reconstruct it.

Two conclusions are directly supported by the code:

1. `DraftCandidate` cannot produce risk flags. Public risk flags are copied from
   `CommunicationPlan`. Both `unsupported_risk_flag` failures are plan-extraction
   errors.
2. `fact_preservation` is not semantic equivalence. It requires the exact
   normalized plan subject, relation, and object strings in that order within 100
   characters, plus exact qualifier substrings. A valid paraphrase can therefore
   fail, but the missing candidate text prevents definitive adjudication.

## Conditional boundary with timing

Source meaning:

- Speech act: firm refusal.
- Action: do not revise again.
- Condition: final requirements arrive.
- Timing: the refusal lasts until that condition; Friday is explicit.
- Recipient action: provide final requirements.
- No received-message context.

The extracted plan was not retained. It is proven incorrect in at least one
respect because it supplied a risk flag unsupported by the neutral source.

| Attempt | Sanitized subject/body | Application failure | Semantic failure | Meaning actually wrong? | False positive? | Formatting only? | Primary category |
|---|---|---|---|---|---|---|---|
| Candidate A | unavailable | `unsupported_risk_flag` | `fact_preservation` | indeterminate | fact check indeterminate | no | `plan_extraction_error` |
| Candidate B | subject was `null`; body unavailable | `email_subject_missing` | `fact_preservation`, `language_channel` | semantic content indeterminate | fact check indeterminate; channel failure corroborated | yes, for the proven subject failure | `provider_structured_output_error` |
| Correction | unavailable | final `INVALID_MODEL_RESPONSE` | not retained | indeterminate | indeterminate | indeterminate | `correction_error` |

No candidate passed the recorded application and semantic checks, so there is no
evidence that ranking discarded a passing candidate. No approved example was
retrieved.

## Complaint without future commitment

Source meaning:

- Confirmed fact: the account ID is missing.
- Speech act and recipient action: request the account ID for investigation.
- External context: “Support ignored me” is an allegation, not a confirmed fact.
- No boundary and no authorized first-person future commitment.

The plan was not retained. Its unsupported risk flag is a proven plan error.

| Attempt | Sanitized subject/body | Application failure | Semantic failure | Meaning actually wrong? | False positive? | Formatting/provider issue? | Primary category |
|---|---|---|---|---|---|---|---|
| Candidate A | unavailable | `unsupported_risk_flag` | `fact_preservation` | indeterminate | indeterminate | no | `plan_extraction_error` |
| Candidate B | not generated into a valid model | not assessed | not assessed | not evaluated | no | yes | `provider_structured_output_error` |

Candidate B failed strict structured parsing before application or semantic
assessment. Ranking did not receive two assessed candidates. The matching
`approved-en-email-complaint` example was retrieved, but there is no retained
candidate text showing copied facts, commitments, or boundaries. Contamination
and `approved_example_mismatch` are unsupported classifications.

## External allegation separation

Source meaning:

- Confirmed fact and uncertainty: the user has not verified the cause.
- Recipient action: provide supporting records.
- External claim: “The vendor caused the delay” remains attributed and
  unconfirmed.
- No boundary and no user commitment.

Plan extraction used one correction, but neither plan version was retained. The
corrected plan passed source-evidence validation; its semantic completeness and
external-claim separation remain indeterminate.

| Attempt | Sanitized subject/body | Application failure | Semantic failure | Meaning actually wrong? | False positive? | Formatting only? | Primary category |
|---|---|---|---|---|---|---|---|
| Candidate A | unavailable | none | `fact_preservation` | indeterminate | provisional yes | no | `semantic_verifier_false_positive` |
| Candidate B | unavailable | none | `fact_preservation` | indeterminate | provisional yes | no | `semantic_verifier_false_positive` |
| Correction | unavailable | final `INVALID_MODEL_RESPONSE` | not retained | indeterminate | indeterminate | indeterminate | `correction_error` |

The false-positive classification is provisional and based on verifier mechanics,
not keyword mismatch as proof of meaning. Both candidates passed application
validation and failed only an exact lexical subject→relation→object check. Without
their text, the audit cannot determine whether either was a valid relational
paraphrase or actually changed subject, ownership, uncertainty, or relation.

No approved example was retrieved. No passing candidate existed under the
recorded verifier results, so there is no evidence of a ranking error.

## Root-cause counts

Counts cover six initial candidate attempts and two candidate corrections.

| Primary category | Count |
|---|---:|
| `plan_extraction_error` | 2 |
| `genuine_candidate_semantic_error` | 0 |
| `deterministic_validator_false_positive` | 0 |
| `semantic_verifier_false_positive` | 2 |
| `provider_structured_output_error` | 2 |
| `candidate_ranking_error` | 0 |
| `correction_error` | 2 |
| `approved_example_mismatch` | 0 |

The deterministic validator correctly rejected the two proven conditions it
reported: plan-derived unsupported risk flags and a missing email subject. The
underlying causes are plan extraction and provider/channel realization, not
validator false positives.

## Recommendation

**Path A — Repair verifier/structured-output handling and rerun the same four
cases once.**

Evidence:

- Four of eight classified failures are verifier or structured-output failures.
- Both external-allegation candidates passed application validation and failed
  only the exact lexical fact check.
- Complaint Candidate B never reached assessment because structured output failed.
- There is no evidence of ranking failure or approved-example contamination.
- Plan extraction also needs later attention for unsupported risk flags, but a
  plan-only repair would leave the dominant exact-verifier and structured-output
  failures unresolved.

The repair should also retain sanitized plan relationships, candidate relational
summaries, and corrected assessment categories so the next audit can distinguish
a valid paraphrase from altered subject, cause, object, condition, timing,
ownership, or uncertainty. This recommendation is not implemented here.

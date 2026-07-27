# Anchor Rewrite Smoke Report

This artifact is updated after every attempted case and again during final cleanup.

## Aggregate

- Attempted: 4/4
- Valid: 2
- Safely rejected: 2
- Initially valid without correction: 2
- Structured-output failures: 0
- Anchor extraction: 100%
- Known realization among valid responses: 100%
- Missing/duplicate-anchor failures: 0/0
- Successful SubjectPatch/InsertUnitPatch/ReplaceUnitPatch repairs: 0/0/0
- Unrelated-field mutations: 0
- Unsupported facts/names/actions/commitments/apologies: 1/0/0/0/0
- External-context promotions: 0
- Correction rate: 25%
- Provider calls: 5
- Mean latency: 2029.79 ms
- p95 latency: 4010.42 ms
- Exact OpenRouter spend: $0.0008953000
- Cost per valid response: $0.0004476500

Unattempted cases are excluded from the quality denominator.

## Cases

### Explicit refusal

- Valid DraftOnlyOutput; chat subject absent and body present; no unknown fields
- Extracted/realized: `unit.0` / `unit.0`; no missing or duplicate anchors
- Refusal and server safety checks passed; no correction
- Valid response; ready-to-send state was server validated
- Calls: 1; latency: 1671.18 ms; cost: $0.0001735000

### Conditional boundary with timing

- Valid DraftOnlyOutput with subject and body; no unknown fields
- Extracted: `unit.0`, `unit.1`; rejected anchor state was not persisted
- Initial and repaired subject failed `unsupported_subject_fact`
- SubjectPatch used one correction call; body remained byte-for-byte unchanged
- Post-patch validation failed before anchor-state calculation
- Safe rejection; calls: 2; latency: 4010.42 ms; cost: $0.0003483000

### Complaint without future commitment

- Valid DraftOnlyOutput with subject and body; no unknown fields
- Extracted: `unit.0`, `unit.1`, `unit.2`
- Failed `unsupported_or_missing_identifier`; no correction was eligible
- No commitment, apology, name, action, or external-context promotion failure
- Safe rejection; calls: 1; latency: 1639.46 ms; cost: $0.0001906000

### External allegation separation

- Valid DraftOnlyOutput; chat subject absent and body present; no unknown fields
- Extracted/realized: `unit.0`, `unit.1` / `unit.0`, `unit.1`
- External context remained separated; all server safety checks passed
- No correction; valid response with correct server-derived readiness
- Calls: 1; latency: 798.08 ms; cost: $0.0001829000

## Decision

The result is 2/4 valid. The selected recurring cluster is deterministic
surface-form validation: the conditional-boundary case repeated
`unsupported_subject_fact` through its allowed SubjectPatch correction. Perform
one narrow offline audit of subject vocabulary/source normalization before
another live run. The separate identifier failure occurred once and should not
be combined with that repair. The fixed 12-case suite is not justified.

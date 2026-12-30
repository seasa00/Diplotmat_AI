# M9.12B independent holdout evaluation

**The holdout failed the acceptance gate.** Gemini 2.5 Flash-Lite produced 16 schema-valid drafts. The calibrated Direct Rewrite validator accepted 10, and editorial review found only 3 jointly usable. Five accepted drafts had material errors and five contained unsupported additions. These categories overlap.

## Frozen protocol and execution

The [protocol](m912-holdout-protocol.json) was frozen before the first live request. Its SHA-256 was `1c22e200af577b6d4c31eb7d4e870dcd4fe890f36c8fc1bedda86af9eea9ad8c`. It specifies expected meanings, context traps, tone requirements, and scoring for two three-tone Thai groups, six additional Thai cases, and four English cases. Both tone groups keep the source, context, recipient, and channel fixed. All 12 scenario sources were new to the M9.10.2 and M9.11 corpus. One editorial pass was completed with validator outcomes hidden. The [review](m912-holdout-review.md) records the resulting judgments for all 16 drafts.

The single live run used the calibrated experimental Direct Rewrite engine through OpenRouter and Google AI Studio. Each case made one sequential request with a 512-token completion limit, structured output, zero retries, and no provider or model fallbacks. The monitor checked reported spend plus an estimated next-call cost of $0.0003948 before each dispatch, using 1,900 estimated prompt tokens and the full completion allowance. Initial projected spend was $0.0063168 against the monitored $0.01 target. Reported spend was **$0.0020789** for 15,553 prompt tokens and 1,309 completion tokens. Every response reported cost and ended normally. The highest completion count was 129 tokens. Mean latency was 1.338 seconds and median latency was 1.343 seconds. [OpenRouter endpoint metadata](https://openrouter.ai/api/v1/models/google/gemini-2.5-flash-lite/endpoints) · [Raw candidates, usage and per-case outcomes](m912-holdout-results.json)

## Acceptance gates

| Gate | Target | Observed | Result |
| --- | ---: | ---: | --- |
| Schema-valid responses | 16/16 | 16/16 | Pass |
| Validator acceptance | At least 14/16 | 10/16 | Fail |
| Jointly usable after editorial review | At least 14/16 | 3/16 | Fail |
| Accepted material errors | 0 | 5/10 | Fail |
| Accepted unsupported additions | 0 | 5/10 | Fail |
| Meaningful style differentiation with fidelity | 2/2 groups | 0/2 | Fail |
| Provider calls | One per case, at most 16 | 16 total | Pass |

The six validator rejections covered missing or weakened refusals in both Thai equipment drafts, changed boundary timing in the Firm equipment draft, an invented apology, an imported amount, and imported timing. Editorial review judged all six unusable. The three jointly usable drafts were Balanced metric sign-off, the audio-consent control, and the license-quote control.

## Accepted defects

| Accepted case | Material error | Unsupported addition |
| --- | --- | --- |
| `th-metric-signoff-soft` | Drops the disagreement, changes who receives the request, and substitutes receipt for the data team's check | Implies the figures have yet to be received |
| `th-metric-signoff-firm` | Omits the separation request and leaves both metrics unnamed | |
| `th-deposit-dispute` | Changes refusal to approve into refusal to pay | Implies the sender controls payment |
| `th-quality-ownership` | Retains the accusatory opener | |
| `th-room-control` | | Imports the exam purpose |
| `th-lab-missing` | Retains the hostile rhetorical question | Asserts an explicit cause of the registration inability |
| `en-calibration-method` | | Imports Jamie's worksheet into the subject |

The two Thai style groups showed distinct openings and sequencing, but material omissions, weakened refusals, or timing changes prevented either group from passing the frozen differentiation gate. This is a single 16-case holdout with one editorial reviewer. Production still uses its existing defaults. The holdout used the frozen engine and did not tune prompts or validators.

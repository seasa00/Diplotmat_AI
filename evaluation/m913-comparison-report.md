# M9.13 conservative baseline comparison

EditPlan delivered six jointly usable drafts on the 16 previously evaluated cases. Direct Rewrite delivered three. EditPlan preserved the four professional controls, but its validator accepted seven drafts with hostile openings. The comparison reuses the M9.12B cases and recorded Direct Rewrite judgments. It provides paired descriptive evidence from one output per engine per case.

| Measure | EditPlan, M9.13 | Direct Rewrite, recorded M9.12B |
| --- | ---: | ---: |
| Schema-valid | 15/16 | 16/16 |
| Validator accepted | 15/16 | 10/16 |
| Jointly usable | 6/16 | 3/16 |
| Accepted material errors | 9/15 | 5/10 |
| Accepted unsupported additions | 1/15 | 5/10 |
| Tone groups meeting fidelity and differentiation criteria | 0/2 | 0/2 |
| Mean / median latency, seconds | 1.977 / 1.914 | 1.338 / 1.343 |
| Provider-reported cost, USD | 0.00301681 | 0.00207890 |

Two drafts were jointly usable from both engines. EditPlan alone produced usable Balanced equipment training, room confirmation, lab registration and calibration-method drafts. Direct Rewrite alone produced usable Balanced metric sign-off. Material errors and additions can overlap. EditPlan's one accepted addition was a claim of inability to teach where the sender had refused. The other semantic failure omitted the actor responsible for checking both metrics.

Both runs used Gemini 2.5 Flash-Lite through Google AI Studio on OpenRouter, the same 16 request inputs, and the same 512-token completion allowance. M9.13 made 16 sequential calls with zero retries or provider/model fallbacks. The budget monitor checked spend plus $0.0005548 per next call against a $0.01 target. Each response supplied raw content and cost. EditPlan's purchase-order case exhausted the output allowance and failed schema parsing. The shared cap therefore affected delivered coverage. Latency and cost come from separate live runs.

Editorial scores use the original frozen rubric and the final user-visible drafts. On this sample higher validator acceptance coexisted with more accepted material errors. Neither engine reached 14 usable drafts or passed either three-tone comparison. [Case-by-case editorial evidence](m913-baseline-review.md) · [M9.13 results](m913-baseline-results.json) · [M9.12B results](m912-holdout-results.json)

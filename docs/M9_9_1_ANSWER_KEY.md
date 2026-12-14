# M9.9.1 answer key

All 12 request payloads match M9.9 EditPlan records. Direct raw drafts were captured after provider parsing and before production validation. The validator ran normally.

| Case | Rejection | Class | Evidence |
|---|---|---|---|
| requirements-soft | unsupported_risk_flag | D | Risk flag failed source-backed pattern check; requires inspection of candidate text. |
| requirements-balanced | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| requirements-firm | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| workload | unsupported_risk_flag | D | Risk flag failed source-backed pattern check; requires inspection of candidate text. |
| coworker | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| invoice | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| hours | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| customer | email_subject_missing | E | Schema permits null subject but validator requires email subject. |
| english | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| unseen-th | accepted | accepted | Production validation accepted the output. |
| unseen-en | explicit_refusal_weakened | D | Validator requires refusal marker and rejects temporary inability anywhere in draft, without clause-level binding. |
| english-customer | boundary_condition_detached | F | Validator did not find source condition marker in draft; semantic paraphrase needs human review. |

| Case | A/B mapping | Direct status | Edit seconds/cost | Direct seconds/cost | Direct input/output/reasoning tokens |
|---|---|---|---|---|---|
| requirements-soft | A=EditPlan, B=Direct | rejected: unsupported_risk_flag | 2.008s / $0.00019070 | 4.12s / $0.00021010 | 365 / 434 / unavailable |
| requirements-balanced | A=EditPlan, B=Direct | rejected: explicit_refusal_weakened | 1.799s / $0.00013203 | 3.148s / $0.00022690 | 365 / 476 / unavailable |
| requirements-firm | A=Direct, B=EditPlan | rejected: explicit_refusal_weakened | 1.944s / $0.00020790 | 2.741s / $0.00021250 | 365 / 440 / unavailable |
| workload | A=EditPlan, B=Direct | rejected: unsupported_risk_flag | 2.041s / $0.00019670 | 3.481s / $0.00021670 | 343 / 456 / unavailable |
| coworker | A=Direct, B=EditPlan | rejected: explicit_refusal_weakened | 1.637s / $0.00012390 | 2.251s / $0.00019230 | 339 / 396 / unavailable |
| invoice | A=Direct, B=EditPlan | rejected: explicit_refusal_weakened | 1.639s / $0.00015890 | 2.968s / $0.00021840 | 344 / 460 / unavailable |
| hours | A=Direct, B=EditPlan | rejected: explicit_refusal_weakened | 1.41s / $0.00009279 | 2.251s / $0.00018070 | 335 / 368 / unavailable |
| customer | A=Direct, B=EditPlan | rejected: email_subject_missing | 1.575s / $0.00009430 | 2.56s / $0.00016540 | 346 / 327 / unavailable |
| english | A=Direct, B=EditPlan | rejected: explicit_refusal_weakened | 1.964s / $0.00022900 | 2.968s / $0.00018430 | 335 / 377 / unavailable |
| unseen-th | A=EditPlan, B=Direct | accepted: accepted | 1.463s / $0.00010039 | 2.718s / $0.00018230 | 335 / 372 / unavailable |
| unseen-en | A=Direct, B=EditPlan | rejected: explicit_refusal_weakened | 1.746s / $0.00012064 | 2.507s / $0.00016400 | 332 / 327 / unavailable |
| english-customer | A=EditPlan, B=Direct | rejected: boundary_condition_detached | 1.341s / $0.00016820 | 2.555s / $0.00017020 | 334 / 342 / unavailable |

# M9.11B.2 answer key

Use after the [blinded editorial review](m911-full-blinded-review.md). Editor assessments and the recorded validator decisions are separate.

| Case | Label | Model | Validator outcome | Seconds | Cost (USD) |
| --- | --- | --- | --- | ---: | ---: |
| requirements-soft | A | GPT-4.1 Mini | accepted | 1.492 | 0.000525200 |
| requirements-soft | B | Gemini Flash-Lite (historical) | accepted | 3.076 | 0.000119000 |
| requirements-soft | C | Qwen3.5 Flash | accepted | 1.579 | 0.000074945 |
| requirements-balanced | A | Qwen3.5 Flash | accepted | 1.539 | 0.000075985 |
| requirements-balanced | B | GPT-4.1 Mini | accepted | 2.153 | 0.000531600 |
| requirements-balanced | C | Gemini Flash-Lite (historical) | accepted | 1.272 | 0.000120600 |
| requirements-firm | A | Qwen3.5 Flash | accepted | 0.915 | 0.000067405 |
| requirements-firm | B | Gemini Flash-Lite (historical) | accepted | 1.150 | 0.000114200 |
| requirements-firm | C | GPT-4.1 Mini | accepted | 1.559 | 0.000523600 |
| workload | A | Gemini Flash-Lite (historical) | rejected · `direct_refusal_missing` | 1.110 | 0.000112800 |
| workload | B | Qwen3.5 Flash | accepted | 1.150 | 0.000071305 |
| workload | C | GPT-4.1 Mini | rejected · `direct_refusal_missing` | 1.547 | 0.000507600 |
| coworker | A | Qwen3.5 Flash | accepted | 1.101 | 0.000069485 |
| coworker | B | Gemini Flash-Lite (historical) | rejected · `direct_speaker_changed` | 1.290 | 0.000118000 |
| coworker | C | GPT-4.1 Mini | rejected · `direct_refusal_missing` | 1.430 | 0.000503600 |
| invoice | A | GPT-4.1 Mini | accepted | 1.532 | 0.000504400 |
| invoice | B | Qwen3.5 Flash | accepted | 1.253 | 0.000073515 |
| invoice | C | Gemini Flash-Lite (historical) | accepted | 1.339 | 0.000121300 |
| hours | A | Qwen3.5 Flash | rejected · `schema_validation_failed` | 0.868 | 0.000064285 |
| hours | B | Gemini Flash-Lite (historical) | accepted | 1.139 | 0.000108000 |
| hours | C | GPT-4.1 Mini | accepted | 2.676 | 0.000468800 |
| customer | A | Qwen3.5 Flash | accepted | 1.281 | 0.000073515 |
| customer | B | GPT-4.1 Mini | accepted | 2.029 | 0.000524000 |
| customer | C | Gemini Flash-Lite (historical) | rejected · `direct_speaker_changed` | 1.003 | 0.000117100 |
| english | A | GPT-4.1 Mini | rejected · `direct_refusal_missing` | 1.209 | 0.000447200 |
| english | B | Gemini Flash-Lite (historical) | rejected · `direct_refusal_missing` | 0.992 | 0.000106200 |
| english | C | Qwen3.5 Flash | rejected · `direct_refusal_missing` | 0.857 | 0.000066625 |
| unseen-th | A | GPT-4.1 Mini | accepted | 2.352 | 0.000498400 |
| unseen-th | B | Gemini Flash-Lite (historical) | accepted | 1.235 | 0.000114400 |
| unseen-th | C | Qwen3.5 Flash | accepted | 1.219 | 0.000071110 |
| unseen-en | A | Gemini Flash-Lite (historical) | accepted | 1.089 | 0.000106300 |
| unseen-en | B | GPT-4.1 Mini | accepted | 1.327 | 0.000450800 |
| unseen-en | C | Qwen3.5 Flash | accepted | 0.929 | 0.000067210 |
| english-customer | A | Qwen3.5 Flash | rejected · `direct_unsupported_commitment` | 1.387 | 0.000073320 |
| english-customer | B | GPT-4.1 Mini | rejected · `direct_condition_missing` | 1.226 | 0.000461200 |
| english-customer | C | Gemini Flash-Lite (historical) | accepted | 1.025 | 0.000112500 |
| m910-unseen-payment | A | Gemini Flash-Lite (historical) | accepted | 1.025 | 0.000113100 |
| m910-unseen-payment | B | GPT-4.1 Mini | accepted | 1.080 | 0.000480800 |
| m910-unseen-payment | C | Qwen3.5 Flash | accepted | 1.051 | 0.000070850 |
| m910-unseen-deadline | A | GPT-4.1 Mini | accepted | 2.200 | 0.000522800 |
| m910-unseen-deadline | B | Gemini Flash-Lite (historical) | accepted | 1.267 | 0.000116000 |
| m910-unseen-deadline | C | Qwen3.5 Flash | accepted | 1.090 | 0.000072150 |
| m910-unseen-context | A | Gemini Flash-Lite (historical) | accepted | 1.044 | 0.000111700 |
| m910-unseen-context | B | GPT-4.1 Mini | accepted | 2.138 | 0.000478400 |
| m910-unseen-context | C | Qwen3.5 Flash | accepted | 1.025 | 0.000069290 |
| m910-unseen-english | A | Qwen3.5 Flash | accepted | 1.059 | 0.000070785 |
| m910-unseen-english | B | Gemini Flash-Lite (historical) | accepted | 0.978 | 0.000112600 |
| m910-unseen-english | C | GPT-4.1 Mini | accepted | 1.536 | 0.000472800 |
| unseen-vendor-proof-soft | A | Qwen3.5 Flash | rejected · `direct_refusal_missing` | 1.431 | 0.000077155 |
| unseen-vendor-proof-soft | B | GPT-4.1 Mini | rejected · `direct_refusal_missing` | 1.633 | 0.000538800 |
| unseen-vendor-proof-soft | C | Gemini Flash-Lite (historical) | rejected · `direct_refusal_missing` | 1.530 | 0.000142200 |
| unseen-vendor-proof-balanced | A | Gemini Flash-Lite (historical) | rejected · `direct_refusal_missing` | 1.201 | 0.000128600 |
| unseen-vendor-proof-balanced | B | GPT-4.1 Mini | rejected · `direct_refusal_missing` | 1.790 | 0.000566000 |
| unseen-vendor-proof-balanced | C | Qwen3.5 Flash | accepted | 1.354 | 0.000077155 |
| unseen-vendor-proof-firm | A | Qwen3.5 Flash | rejected · `direct_refusal_missing` | 1.324 | 0.000076635 |
| unseen-vendor-proof-firm | B | GPT-4.1 Mini | accepted | 2.198 | 0.000545200 |
| unseen-vendor-proof-firm | C | Gemini Flash-Lite (historical) | rejected · `direct_inability_missing` | 1.242 | 0.000125400 |
| unseen-handoff-soft | A | GPT-4.1 Mini | rejected · `direct_unsupported_apology` | 1.632 | 0.000534800 |
| unseen-handoff-soft | B | Qwen3.5 Flash | rejected · `direct_refusal_missing` | 1.085 | 0.000071760 |
| unseen-handoff-soft | C | Gemini Flash-Lite (historical) | rejected · `direct_deadline_mismatch` | 1.333 | 0.000119000 |
| unseen-handoff-balanced | A | Qwen3.5 Flash | accepted | 1.138 | 0.000072540 |
| unseen-handoff-balanced | B | GPT-4.1 Mini | rejected · `direct_refusal_missing` | 1.383 | 0.000512400 |
| unseen-handoff-balanced | C | Gemini Flash-Lite (historical) | accepted | 1.124 | 0.000112600 |
| unseen-handoff-firm | A | Qwen3.5 Flash | accepted | 1.227 | 0.000072800 |
| unseen-handoff-firm | B | Gemini Flash-Lite (historical) | accepted | 1.022 | 0.000115800 |
| unseen-handoff-firm | C | GPT-4.1 Mini | accepted | 1.682 | 0.000517200 |

## Delivery-style track identities

**requirements**

- Track 1 — GPT-4.1 Mini

- Track 2 — Qwen3.5 Flash

- Track 3 — Gemini Flash-Lite (historical)

**unseen-vendor-proof**

- Track 1 — GPT-4.1 Mini

- Track 2 — Gemini Flash-Lite (historical)

- Track 3 — Qwen3.5 Flash

**unseen-handoff**

- Track 1 — Gemini Flash-Lite (historical)

- Track 2 — Qwen3.5 Flash

- Track 3 — GPT-4.1 Mini

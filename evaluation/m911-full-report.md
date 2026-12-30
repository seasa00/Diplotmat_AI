# M9.11B.2 full model comparison

The comparison covers 22 fixed inputs per model. It reuses 10 pilot responses and adds 34 sequential requests, with one attempt per case and model. The historical Gemini results supply the baseline. All new calls reported usage and cost, used the pinned providers, and finished within the 512-token output limit. The two candidate runs cost **$0.012695425** combined, including **$0.002829925** from the pilot and **$0.009865500** from this run. The approved **$0.04** target was monitored using an estimate with input headroom before each dispatch. The largest projection for an individual request in the resumed run was **$0.003562400**.

## Validation, latency, and cost

| Model | Schema-valid | Validator accepted | Mean latency | Median latency | Input / output tokens | Total USD | USD per accepted response |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5 Flash | 21/22 | 16/22 | 1.176 s | 1.144 s | 19,621 / 1,171 | $0.001579825 | $0.000098739 |
| GPT-4.1 Mini | 22/22 | 14/22 | 1.718 s | 1.596 s | 23,205 / 1,146 | $0.011115600 | $0.000793971 |
| Gemini Flash-Lite, historical | 22/22 | 14/22 | 1.249 s | 1.145 s | 20,574 / 1,275 | $0.002567400 | $0.000183386 |

Cost per accepted response divides all spend for each model, including rejections, by the number of validator-accepted drafts. Qwen’s sole schema failure was the working-hours chat. It returned readable subject and body fields at the top level without the required draft wrapper. The editorial review includes its wording. GPT-4.1 Mini produced all 22 drafts under the required-nullable subject schema. Latencies are observed round-trip times from these runs and include service overhead. The Gemini measurements come from the earlier baseline run.

## Semantic fidelity and language quality

One editorial pass assessed each case under randomized labels before aggregating the results by model. Faithful allows stylistic variation that preserves source meaning. Minor marks a limited shift or addition. Material marks a substantive change to a fact, actor, request, commitment, or boundary. Natural Thai and workplace professionalism were scored independently. English cases were excluded from the Thai column.

| Model | Faithful | Minor | Material | Natural Thai | Professional |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5 Flash | 14/22 | 3/22 | 5/22 | 9/18 | 18/22 |
| GPT-4.1 Mini | 11/22 | 3/22 | 8/22 | 12/18 | 19/22 |
| Gemini Flash-Lite, historical | 13/22 | 3/22 | 6/22 | 14/18 | 22/22 |

Qwen preserved the most full meanings in this sample, with more stiff Thai and several instances of retained hostility. Gemini had the most natural Thai and cleanest professional register, but changed the sender’s voice in two cases and weakened or omitted boundaries in others. GPT-4.1 Mini produced natural requirements and customer phrasing, but sometimes introduced new causality or commitments, broadened the scope of an inability, or weakened a refusal. All three preserved the 8,200-baht payment condition, and all preserved the amount and non-start condition on the 15,000-baht invoice. The GPT invoice subject implied a new clarification request.

## Validator discrepancies

A clear false positive is a schema-valid, faithful, professionally usable draft that the semantic validator rejected. A material false negative is an accepted draft with a substantive meaning change or retained hostility. Minor source shifts and usability issues are tracked in the editorial review.

| Model | Clear false positives | Material false negatives |
| --- | ---: | ---: |
| Qwen3.5 Flash | 1 | 3 |
| GPT-4.1 Mini | 1 | 5 |
| Gemini Flash-Lite, historical | 1 | 0 |

- All three models produced the same English workload draft. Its single subject governs both the inability and the refusal. The validator returned `direct_refusal_missing` for all three.
- The same refusal diagnostic missed an explicit Thai refusal in Gemini’s and GPT-4.1 Mini’s Balanced vendor drafts. Both also shifted the source’s attribution, so these are diagnostic-level errors outside the clear false-positive count. GPT-4.1 Mini’s English customer draft also retained the prerequisite through “I need it to start the investigation,” despite a missing-condition diagnostic.
- Qwen passed validation after making the Requirements Balanced refusal into inability. It also passed two handoff drafts that retained the accusation.
- GPT-4.1 Mini passed a working-hours draft that narrowed the condition and implied ongoing work, a customer draft that expanded investigation to fixing the issue, and a context draft that omitted the incomplete-information fact. Its Firm vendor and handoff drafts passed despite repeating hostile wording.
- The historical Gemini acceptances had minor shifts, including the unsupported reply-thread subject and the implication of previous investigation. Neither met the material threshold used here.

## Delivery-style differentiation

- **Requirements.** GPT-4.1 Mini and Gemini distinguished a tactful Soft opening, a fact-led Balanced draft, and a refusal-led Firm draft while retaining the boundary. Qwen’s Firm draft was clear, but its Balanced draft weakened refusal. Balanced was an email while Soft and Firm were chats, so the comparison also reflects the channel change.
- **Vendor proof.** Each model varied emphasis across Soft, Balanced, and Firm. Qwen and Gemini moved from a polite request to a boundary-first Firm delivery, with omissions or changes to the proof condition. GPT-4.1 Mini’s Soft option implied future shipment, its Balanced draft introduced urgency, and Firm repeated the source’s hostile wording.
- **Handoff.** Gemini’s Balanced and Firm were closer to each other, while Soft weakened refusal. Qwen and GPT-4.1 Mini varied the openings and degree of directness, but their stronger tracks retained hostile wording in some cases. Delivery-style differences were most useful when the refusal and responsibility remained stable.

The [blinded review](m911-full-blinded-review.md) contains all 66 draft slots and the case-level editorial judgments. The [answer key](m911-full-answer-key.md) links labels to model identities and lists validation outcomes, latency, and cost. The [raw results](m911-full-results.json) preserve all 44 candidate response envelopes, raw drafts, original elapsed times, and spend records. The 10 pilot records are carried forward intact.

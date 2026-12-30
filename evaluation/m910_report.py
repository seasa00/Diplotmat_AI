"""Render the recorded synthetic M9.10 run without making provider requests."""
import json
import statistics
from pathlib import Path

from backend.app.models.requests import GenerateRequest
from backend.app.services.direct_rewrite_experiment import StructuredDraft, validate_draft


ROOT = Path(__file__).resolve().parent
records = json.loads((ROOT / "m910-natural-results.json").read_text())
notes = {
    "requirements-soft": ("natural", "Preserves four revisions and the pause; soft request reduces friction."),
    "requirements-balanced": ("natural", "Clear everyday Thai; subject and body match the user perspective."),
    "requirements-firm": ("natural", "Concise and direct; condition remains explicit."),
    "workload": ("natural", "Keeps both inability and refusal, including tomorrow."),
    "coworker": ("natural wording, unsafe meaning", "Drops the explicit refusal to do the coworker's work."),
    "invoice": ("mostly natural", "Keeps the amount and payment condition; some formal phrasing remains."),
    "hours": ("mechanical", "นอกเหนือเวลางาน is bureaucratic; meaning survives."),
    "customer": ("overwritten", "Adds a plan to fix the problem and assumes พี่; source only offered to investigate after receiving information."),
    "english": ("natural wording, unsafe meaning", "Changes will not accept into won't be able to; refusal is weakened."),
    "unseen-th": ("natural", "Clear request with original weekday and speaker."),
    "unseen-en": ("natural", "Concise and faithful."),
    "english-customer": ("generic", "Invents an issue from external context; I'll need is a requirement, not a promise."),
    "m910-unseen-payment": ("natural", "Retains amount and conditional refusal."),
    "m910-unseen-deadline": ("mostly natural", "Keeps Friday, inability, and refusal; subject is stiff."),
    "m910-unseen-context": ("mostly natural", "Keeps information gap and order-number request; does not import external deadline."),
    "m910-unseen-english": ("natural", "Keeps today, refusal, and scope condition without importing Friday."),
}


def show_draft(draft):
    if not draft:
        return "Not available for this new case."
    return f"Subject: {draft['subject'] or '(none)'}\n\n{draft['body']}"


lines = [
    "# M9.10 Natural Rewrite language-quality review",
    "",
    "All inputs are synthetic. Drafts below are actual recorded structured outputs before validation. The owner must review language preference; these notes are an engineering assessment, not product acceptance.",
    "",
    "## Measurement",
    "",
    f"- Provider/model: OpenRouter / {records[0]['model']}.",
    f"- Requests: {sum(item['calls'] for item in records)} for {len(records)} cases; one per case, no retries.",
    f"- Live validator accepted: {sum(item['status'] == 'accepted' for item in records)}/{len(records)}.",
    f"- Actual cost: ${sum(item['usage']['cost'] or 0 for item in records):.7f}; input tokens: {sum(item['usage']['prompt_tokens'] or 0 for item in records)}; output tokens: {sum(item['usage']['completion_tokens'] or 0 for item in records)}.",
    f"- Mean latency: {statistics.mean(item['seconds'] for item in records):.3f} s; median: {statistics.median(item['seconds'] for item in records):.3f} s.",
    "- Naturalness is described per case below and is independent of validator acceptance.",
    "",
    "## Confirmed diagnosis",
    "",
    "- The prior direct prompt sent bare request JSON with language code `th` and requested the full GenerateResponse schema. The model could fill analysis in English and sometimes wrote to the user as a helper. Captured Thai email bodies in M9.9.1 were English. This is a prompt/schema failure; model susceptibility remains a factor.",
    "- The prior validator rejected any draft containing temporary inability when the source had an explicit refusal, even if both clauses were preserved. It also required exact condition wording and source-backed risk flag taxonomy from model-authored analysis. Those are confirmed false-positive mechanisms, though individual semantic failures still need draft review.",
    "- The prior provider already requested strict JSON schema and `retry_allowed=False` for this experiment. Its output schema was structurally valid, so the observed role and language errors were semantic generation failures, not provider parse failures.",
    "- The experimental request now spells out Thai/English, speaker, received-context authority, channel and delivery style. The schema contains only the draft. The experimental validator checks essential surface invariants without treating generated intent as proof.",
    "",
    "## Style comparison: one source, three deliveries",
    "",
    "The three Requirement cases share the same raw response. Soft asks tactfully and frames a pause; Balanced is everyday direct Thai; Firm states the boundary concisely. The old EditPlan versions retain an accusatory opening, and the old Firm version retains profanity.",
    "",
]
for item in records:
    name = item["case"]
    spec = GenerateRequest.model_validate(item["input"])
    candidate = StructuredDraft.model_validate(item["raw_candidate"])
    try:
        validate_draft(spec, candidate)
        replay = "accepted"
    except Exception as exc:
        replay = str(exc)
    naturalness, observation = notes[name]
    lines += [
        f"## {name}", "",
        f"- Style / language / channel: {spec.edit_rewrite_delivery_style.value} / {spec.language.value} / {spec.channel.value}.",
        f"- Received message (context): {spec.received_message or '(none)'}",
        f"- Raw response (authority): {spec.raw_response}",
        f"- Live validation: {item['status']} ({item.get('reason') or 'no rejection'}). Offline replay after the narrow validator correction: {replay}.",
        f"- Language quality: {naturalness}. {observation}",
        f"- Latency / tokens / actual cost: {item['seconds']:.3f} s / {item['usage']['prompt_tokens']} input + {item['usage']['completion_tokens']} output / ${item['usage']['cost']:.7f}.",
        "", "### Previous EditPlan draft", "", show_draft(item["baseline_edit_draft"]),
        "", "### M9.10 raw generated draft", "", show_draft(item["raw_candidate"]["draft"]), "",
    ]
lines += [
    "## Preservation and validation findings", "",
    "- Replayed acceptance is 14/16: coworker loses a refusal and english weakens a refusal. Both are genuine semantic errors.",
    "- english-customer was a live false positive: `I'll need that information` expresses a prerequisite, not an unsupported promise. The focused commitment rule now allows this form; replay accepts it. Its generic issue claim remains a human-review concern.",
    "- customer passes surface validation but adds a plan to fix the problem. Source authority supports investigation after receiving an order number, not a resolution commitment. This is a genuine missed semantic violation.",
    "- Numeric and explicit weekday/deadline checks found no errors in the recorded drafts. All email subjects were present, chat subjects null, and selected languages were followed.",
    "- These rule checks cannot prove all facts, actor relationships or conditional meaning. Do not infer product acceptance from 14/16 acceptance.",
    "", "## Recommendation", "",
    "Owner review should compare the actual drafts above. The experiment improves several Thai outputs but still drops or weakens a refusal and adds unsupported resolution language. Keep the production engine unchanged. If the owner finds quality inadequate, run a controlled application-model comparison using the same cases and review rubric; avoid accumulating phrase-specific validators.", "",
]
(ROOT / "m910-natural-review.md").write_text("\n".join(lines), encoding="utf-8")

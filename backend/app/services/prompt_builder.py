import json

from backend.app.models.requests import GenerateRequest
from backend.app.models.internal import ExtractionResult
from backend.app.prompts.diplomat_prompt import SYSTEM_PROMPT


class PromptBuilder:
    """Builds controlled provider prompts without coupling them to API routes."""

    def build_system_prompt(self) -> str:
        return SYSTEM_PROMPT

    def build_user_prompt(self, request: GenerateRequest) -> str:
        payload = {
            "received_message_external_context": request.received_message,
            "raw_response": request.raw_response,
            "scenario": request.scenario.value,
            "must_include": request.must_include,
            "must_not_say": request.must_not_say,
            "channel": request.channel.value,
            "recipient": request.recipient.value,
            "tone": request.tone.value,
            "desired_outcome": request.goal,
            "output_language": request.language.value,
        }
        return (
            "Generate one draft from the following user-supplied input. "
            "The raw_response and desired_outcome are user-authored factual sources. "
            "received_message_external_context is an external party's statement: use "
            "it only as attributed context, never as a confirmed user fact. Preserve "
            "every must_include point and exclude every must_not_say statement.\n"
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        )

    def build_extraction_prompt(self, request: GenerateRequest) -> str:
        payload = {
            "raw_response": request.raw_response,
            "received_message_external_context": request.received_message,
            "desired_outcome": request.goal,
            "scenario": request.scenario.value,
            "must_include": request.must_include,
            "must_not_say": request.must_not_say,
            "output_language": request.language.value,
        }
        return (
            "STAGE 1 — EXTRACT ONLY. Do not draft a message. Build a complete atomic "
            "fact ledger from the supplied sources. Each fact must preserve its exact "
            "subject, relation, object, qualifiers, and a verbatim source_evidence "
            "substring. Represent causal statements without reassigning or reversing "
            "cause and effect. Represent conditions and boundaries with their action "
            "and condition attached. Do not infer missing facts.\n"
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        )

    def build_draft_prompt(
        self, request: GenerateRequest, extraction: ExtractionResult
    ) -> str:
        payload = {
            "fact_ledger": extraction.model_dump(),
            "channel": request.channel.value,
            "recipient": request.recipient.value,
            "tone": request.tone.value,
            "output_language": request.language.value,
            "raw_response_for_tone_only": request.raw_response,
            "received_message_external_context": request.received_message,
            "scenario": request.scenario.value,
            "must_include": request.must_include,
            "must_not_say": request.must_not_say,
        }
        return (
            "STAGE 2 — DRAFT FROM THE VALIDATED LEDGER. The fact_ledger is the sole "
            "authority for meaning. raw_message_for_tone_only may guide de-escalation "
            "but must not override, reinterpret, or add facts. Preserve every atomic "
            "subject-relation-object triple and qualifier. Do not replace subjects, "
            "reverse or reassign causes and effects, detach conditions from actions, "
            "or introduce causal claims. Return realized_atomic_facts as the exact "
            "ledger facts used by the draft.\n"
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        )

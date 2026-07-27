import json
import re
from typing import Any

from pydantic import BaseModel

from backend.app.services.llm.base import LLMProvider, T
from backend.app.models.internal import (
    AnchorClassificationBatch,
    CommunicationPlan,
    DraftCandidate,
    DraftOnlyOutput,
    DraftGenerationResult,
    EditPlan,
    ExtractionResult,
    InsertUnitPatch,
    ReplaceUnitPatch,
    SubjectPatch,
)


class MockLLMProvider(LLMProvider):
    """Deterministic provider for local development and automated tests."""

    @property
    def selected_provider(self) -> str:
        return "mock"

    @property
    def selected_model(self) -> None:
        return None

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        retry_allowed: bool = True,
    ) -> T:
        del retry_allowed
        del system_prompt
        request = json.loads(user_prompt.split("\n", maxsplit=1)[-1])
        if response_model is EditPlan:
            return response_model.model_validate({
                "spans": request["edit_plan_spans_authoritative"],
                "operations": [
                    {"span_id": span["id"], "operation": "keep"}
                    for span in request["edit_plan_spans_authoritative"]
                ],
            })
        if response_model is SubjectPatch:
            return response_model.model_validate({
                "subject": "Request",
                "safe_reason": request["safe_reason"],
            })
        if response_model is ReplaceUnitPatch:
            return response_model.model_validate({
                "target_unit_id": request["target_unit"]["id"],
                "replacement_text": request["current_target_span"],
                "operation": "replace",
                "safe_reason": request["safe_reason"],
            })
        if response_model is InsertUnitPatch:
            return response_model.model_validate({
                "operation": "insert",
                "missing_unit_id": request["missing_unit"]["id"],
                "insertion_position": request["allowed_insertion_position"],
                "after_anchor_id": request["allowed_after_anchor_id"],
                "insertion_text": request["missing_unit"]["source_span"],
                "safe_reason": request["safe_reason"],
            })
        if response_model is AnchorClassificationBatch:
            return response_model.model_validate({
                "classifications": [
                    {
                        "source_span": span,
                        "unit_type": "fact",
                        "preservation_mode": "semantic",
                        "actor": None,
                        "action": span,
                        "object": None,
                        "condition": None,
                        "timing": None,
                        "negation": bool(re.search(r"\b(?:not|never|no)\b|ไม่", span, re.I)),
                        "qualifiers": [],
                    }
                    for span in request["source_spans_to_classify"]
                ]
            })
        if response_model is DraftOnlyOutput:
            contract = request["rewrite_contract_authoritative"]
            removable = {
                item["id"] for item in contract["rewrite_units"]
                if item["preservation_mode"] == "removable"
            }
            required = [
                item for item in contract["rewrite_units"]
                if item["id"] not in removable
            ]
            spans: list[str] = []
            for item in sorted(
                required, key=lambda value: len(value["source_span"]), reverse=True
            ):
                span = item["source_span"]
                if not any(span.casefold() in existing.casefold() for existing in spans):
                    spans.append(span)
            body = " ".join(spans)
            return response_model.model_validate({
                "subject": "Request"
                if contract["channel"] == "email" else None,
                "body": body,
            })
        if response_model is CommunicationPlan:
            raw = request["raw_response_authoritative"]
            lowered = raw.casefold()
            action_match = re.search(
                r"\b(?:please|could you|can you)\s+([a-z]+)\s+([^.!?]+)",
                raw,
                re.I,
            )
            action_word = action_match.group(1) if action_match else "request"
            action_object = (
                action_match.group(2) if action_match else request["desired_outcome"]
            )
            speech_act = (
                "refuse" if any(marker in lowered for marker in ("will not", "won't", "จะไม่", "ไม่รับ"))
                else "escalate" if "escalat" in lowered or "ยกระดับ" in lowered
                else "request"
            )
            return response_model.model_validate({
                "language": request["language"], "channel": request["channel"],
                "scenario": request["scenario"], "speech_act": speech_act,
                "tone": request["tone"],
                "confirmed_facts": [{"subject": raw, "relation": "states",
                    "object": raw, "qualifiers": [], "source_evidence": raw}],
                "external_context_claims": [],
                "recipient_action_requirement": "required",
                "recipient_actions": [{
                    "actor": "recipient", "action": action_word,
                    "object": action_object,
                    "condition": None, "timing": None,
                    "source_evidence": request["desired_outcome"],
                    "required_in_draft": True,
                }],
                "boundaries": [], "must_include": request["must_include"],
                "must_not_say": request["must_not_say"],
                "forbidden_commitments": [], "forbidden_apologies": [],
                "risk_flags": [],
            })
        if response_model is DraftCandidate:
            plan = request["communication_plan_authoritative"]
            facts = plan["confirmed_facts"]
            body = " ".join(
                [
                    *[f"{fact['subject']} {fact['relation']} {fact['object']} " + " ".join(fact["qualifiers"]) for fact in facts],
                    *[
                        f"Please {item['action']} {item['object']} "
                        + (item["condition"] or "") + " " + (item["timing"] or "")
                        for item in plan["recipient_actions"]
                    ],
                    *[item["action"] + " " + (item["condition"] or "") + " " + (item["timing"] or "") for item in plan["boundaries"]],
                    *plan["must_include"],
                ]
            ).strip()
            return response_model.model_validate({
                "draft": {"subject": "Workplace message" if plan["channel"] == "email" else None, "body": body},
                "transformation": {
                    "preserved_points": [
                        f"{item['action']} {item['object']}"
                        for item in plan["recipient_actions"]
                    ],
                    "removed_elements": [],
                },
            })
        if response_model is ExtractionResult:
            raw = request["raw_response"]
            return response_model.model_validate({
                "emotions": [],
                "original_intent": request["desired_outcome"],
                "atomic_facts": [{
                    "subject": "user input", "relation": "states", "object": raw,
                    "qualifiers": [], "source_evidence": raw,
                }],
                "requested_actions": [request["desired_outcome"]],
                "boundaries": [], "risk_flags": [],
            })
        if response_model is DraftGenerationResult:
            ledger = request["fact_ledger"]
            sample = {
                "draft": {
                    "subject": "Request for clarification" if request["channel"] == "email" else None,
                    "body": "Please review the request and confirm the next steps: " + ledger["original_intent"],
                },
                "transformation": {"preserved_points": [ledger["original_intent"]], "removed_elements": []},
                "warnings": [],
                "realized_atomic_facts": ledger["atomic_facts"],
                "realized_requested_actions": ledger["requested_actions"],
                "realized_boundaries": ledger["boundaries"],
            }
            return response_model.model_validate(sample)
        sample: dict[str, Any] = {
            "draft": {
                "subject": (
                    "Request for clarification"
                    if request["channel"] == "email"
                    else None
                ),
                "body": (
                    request["raw_response"]
                    + (" " + " ".join(request["must_include"]) if request["must_include"] else "")
                ),
            },
            "analysis": {
                "emotions": [],
                "original_intent": request["desired_outcome"],
                "facts": [],
                "requested_actions": [request["desired_outcome"]],
                "boundaries": [],
                "risk_flags": [],
            },
            "transformation": {
                "preserved_points": [request["desired_outcome"]],
                "removed_elements": [],
            },
            "warnings": [],
            "ready_to_send": {
                "has_clear_action": True,
                "boundaries_preserved": True,
                "must_include_satisfied": True,
                "must_not_say_satisfied": True,
                "unsupported_facts_detected": False,
                "unsupported_commitments_detected": False,
            },
        }
        return response_model.model_validate(sample)

import json
from typing import Any

from pydantic import BaseModel

from backend.app.services.llm.base import LLMProvider, T
from backend.app.models.internal import DraftGenerationResult, ExtractionResult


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

import json
from typing import Any

from pydantic import BaseModel

from backend.app.services.llm.base import LLMProvider, T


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
        sample: dict[str, Any] = {
            "draft": {
                "subject": (
                    "Request for clarification"
                    if request["channel"] == "email"
                    else None
                ),
                "body": (
                    "Please review the following request and confirm the next steps: "
                    f"{request['desired_outcome']}"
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
        }
        return response_model.model_validate(sample)

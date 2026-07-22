import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService
from backend.app.services.response_validator import ResponseValidator


FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "unconfirmed_external_claim.json").read_text()
)


def response(draft: dict[str, str]) -> GenerateResponse:
    return GenerateResponse.model_validate(
        {
            "draft": draft,
            "analysis": {
                "emotions": ["caution"],
                "original_intent": "Request evidence without adopting the allegation",
                "facts": ["The cause has not been verified"],
                "requested_actions": ["Provide the supporting records"],
                "boundaries": ["The cause remains unverified"],
                "risk_flags": [],
            },
            "transformation": {
                "preserved_points": [
                    "The cause has not been verified",
                    "Supporting records are requested",
                ],
                "removed_elements": [],
            },
            "warnings": [],
        }
    )


def test_unconfirmed_external_claim_correction_is_targeted_and_succeeds() -> None:
    request = GenerateRequest.model_validate(FIXTURE["request"])
    invalid = response(FIXTURE["invalid_draft"])
    corrected = response(FIXTURE["corrected_draft"])

    with pytest.raises(InvalidModelResponseError) as captured:
        ResponseValidator().validate(request, invalid.model_copy(deep=True))
    error = captured.value
    assert error.args[0] == FIXTURE["expected_reason"]
    assert error.validation_details == (
        {
            "field_path": FIXTURE["expected_field_path"],
            "error_type": FIXTURE["expected_reason"],
            "evidence": FIXTURE["expected_evidence"],
        },
    )

    provider = type(
        "Provider",
        (),
        {"generate_structured": AsyncMock(side_effect=[invalid, corrected])},
    )()
    result = asyncio.run(GenerationService(provider).generate(request))

    assert result.draft == corrected.draft
    assert provider.generate_structured.await_count == 2
    correction_call = provider.generate_structured.await_args_list[1].kwargs
    correction_prompt = correction_call["user_prompt"]
    assert correction_call["retry_allowed"] is False
    assert FIXTURE["expected_reason"] in correction_prompt
    assert FIXTURE["expected_field_path"] in correction_prompt
    assert FIXTURE["expected_evidence"] in correction_prompt
    assert "unconfirmed external claim" in correction_prompt
    assert "do not replace it with another user promise" in correction_prompt

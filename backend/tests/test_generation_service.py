import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService


def request() -> GenerateRequest:
    return GenerateRequest.model_validate(
        {
            "message": "You never listen. Correct the invoice and send the accurate version.",
            "channel": "email",
            "tone": "professional",
            "goal": "Request a corrected invoice",
            "recipient": "vendor",
            "language": "en",
        }
    )


def response(*, risk_flags: list[str]) -> GenerateResponse:
    return GenerateResponse.model_validate(
        {
            "draft": {
                "subject": "Request for Corrected Invoice",
                "body": "Please correct the invoice and send the accurate version.",
            },
            "analysis": {
                "emotions": ["frustration"],
                "original_intent": "Request a corrected invoice",
                "facts": ["The invoice needs correction"],
                "requested_actions": ["Correct and send the invoice"],
                "boundaries": [],
                "risk_flags": risk_flags,
            },
            "transformation": {
                "preserved_points": ["Request for a corrected invoice"],
                "removed_elements": ["Personal attack"],
            },
            "warnings": [],
        }
    )


def test_retries_validator_rejection_once_with_strict_correction_prompt() -> None:
    provider = type(
        "Provider",
        (),
        {
            "generate_structured": AsyncMock(
                side_effect=[
                    response(risk_flags=["aggressive_tone"]),
                    response(risk_flags=["accusatory_language", "personal_attack"]),
                ]
            )
        },
    )()

    result = asyncio.run(GenerationService(provider).generate(request()))

    assert result.analysis.risk_flags == ["accusatory_language", "personal_attack"]
    assert provider.generate_structured.await_count == 2
    correction = provider.generate_structured.await_args_list[1].kwargs["user_prompt"]
    assert "JSON Schema:" in correction
    assert "Validation error: unsupported_risk_flag" in correction
    assert "corrected JSON only" in correction
    assert provider.generate_structured.await_args_list[1].kwargs["retry_allowed"] is False


def test_second_validator_rejection_returns_invalid_model_response() -> None:
    provider = type(
        "Provider",
        (),
        {
            "generate_structured": AsyncMock(
                return_value=response(risk_flags=["aggressive_tone"])
            )
        },
    )()

    with pytest.raises(InvalidModelResponseError, match="unsupported_risk_flag"):
        asyncio.run(GenerationService(provider).generate(request()))

    assert provider.generate_structured.await_count == 2


def test_does_not_retry_validator_after_provider_used_retry_budget() -> None:
    provider = type(
        "Provider",
        (),
        {
            "last_retry_count": 1,
            "generate_structured": AsyncMock(
                return_value=response(risk_flags=["aggressive_tone"])
            ),
        },
    )()

    with pytest.raises(InvalidModelResponseError, match="unsupported_risk_flag"):
        asyncio.run(GenerationService(provider).generate(request()))

    assert provider.generate_structured.await_count == 1


def test_unsupported_agreement_claim_gets_targeted_retry_guidance() -> None:
    provider = type(
        "Provider",
        (),
        {
            "generate_structured": AsyncMock(
                side_effect=[
                    response(risk_flags=["accusatory_language", "personal_attack"]),
                    response(risk_flags=["accusatory_language", "personal_attack"]),
                ]
            )
        },
    )()
    response_validator = type(
        "Validator",
        (),
        {
            "validate": Mock(
                side_effect=[
                    InvalidModelResponseError("unsupported_fact_claim"),
                    response(risk_flags=["accusatory_language", "personal_attack"]),
                ]
            )
        },
    )()

    asyncio.run(GenerationService(provider, response_validator=response_validator).generate(request()))

    correction = provider.generate_structured.await_args_list[1].kwargs["user_prompt"]
    assert "Remove any claim or implication of a prior agreement" in correction
    assert "ตามที่ตกลงไว้" in correction

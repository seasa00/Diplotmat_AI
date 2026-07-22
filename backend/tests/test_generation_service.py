import asyncio
from unittest.mock import AsyncMock

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.core.config import GenerationMode
from backend.app.models.internal import DraftGenerationResult, ExtractionResult
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService


def request() -> GenerateRequest:
    return GenerateRequest.model_validate({
        "message": "Your careless and incompetent handling caused confusion. Send the accurate specification before requesting more work.",
        "channel": "email", "tone": "professional",
        "goal": "Remove the personal attack while requesting an accurate specification",
        "recipient": "coworker", "language": "en",
    })


def extraction() -> ExtractionResult:
    return ExtractionResult.model_validate({
        "emotions": ["frustration"],
        "original_intent": "Request an accurate specification before more work",
        "atomic_facts": [{
            "subject": "recipient handling", "relation": "caused",
            "object": "confusion", "qualifiers": [],
            "source_evidence": "handling caused confusion",
        }],
        "requested_actions": ["Send the accurate specification"],
        "boundaries": ["The specification is required before requesting more work"],
        "risk_flags": ["personal_attack"],
    })


def draft(*, subject: str = "recipient handling") -> DraftGenerationResult:
    ledger = extraction()
    facts = ledger.atomic_facts
    facts[0] = facts[0].model_copy(update={"subject": subject})
    return DraftGenerationResult.model_validate({
        "draft": {"subject": "Accurate specification", "body": "Your handling caused confusion. Please send the accurate specification before requesting more work."},
        "transformation": {"preserved_points": ["Handling caused confusion", "An accurate specification is required"], "removed_elements": ["Personal attack"]},
        "warnings": [], "realized_atomic_facts": facts,
        "realized_requested_actions": ledger.requested_actions,
        "realized_boundaries": ledger.boundaries,
    })


def provider_with(*values: object) -> object:
    return type("Provider", (), {"generate_structured": AsyncMock(side_effect=values)})()


def single_stage_response() -> GenerateResponse:
    return GenerateResponse.model_validate({
        "draft": {"subject": "Accurate specification", "body": "Your handling caused confusion. Please send the accurate specification before requesting more work."},
        "analysis": {"emotions": ["frustration"], "original_intent": "Request an accurate specification", "facts": ["Handling caused confusion"], "requested_actions": ["Send the accurate specification"], "boundaries": ["Before requesting more work"], "risk_flags": ["personal_attack"]},
        "transformation": {"preserved_points": ["Handling caused confusion"], "removed_elements": ["Personal attack"]}, "warnings": [],
    })


def test_single_stage_is_default_and_uses_one_generation_call() -> None:
    provider = provider_with(single_stage_response())
    result = asyncio.run(GenerationService(provider).generate(request()))
    assert result.draft == single_stage_response().draft
    assert result.ready_to_send.has_clear_action is True
    assert provider.generate_structured.await_count == 1
    assert provider.generate_structured.await_args.kwargs["response_model"] is GenerateResponse


def test_single_stage_application_validation_allows_one_correction() -> None:
    invalid = single_stage_response()
    invalid.analysis.risk_flags = ["aggressive_tone"]
    provider = provider_with(invalid, single_stage_response())

    result = asyncio.run(GenerationService(provider).generate(request()))

    assert result.draft == single_stage_response().draft
    assert result.ready_to_send.must_not_say_satisfied is True
    assert provider.generate_structured.await_count == 2
    correction = provider.generate_structured.await_args_list[1].kwargs
    assert correction["response_model"] is GenerateResponse
    assert correction["retry_allowed"] is False


def test_two_stage_pipeline_builds_unchanged_public_response() -> None:
    provider = provider_with(extraction(), draft())
    result = asyncio.run(GenerationService(provider, generation_mode=GenerationMode.TWO_STAGE).generate(request()))

    assert result.analysis.facts == ["recipient handling caused confusion"]
    assert result.draft.body.startswith("Your handling caused confusion")
    assert provider.generate_structured.await_count == 2
    assert provider.generate_structured.await_args_list[0].kwargs["response_model"] is ExtractionResult
    assert provider.generate_structured.await_args_list[1].kwargs["response_model"] is DraftGenerationResult
    stage_two = provider.generate_structured.await_args_list[1].kwargs["user_prompt"]
    assert '"subject":"recipient handling"' in stage_two
    assert "raw_message_for_tone_only" in stage_two


def test_retries_subject_replacement_once_and_preserves_causal_owner() -> None:
    provider = provider_with(extraction(), draft(subject="specification"), draft())
    result = asyncio.run(GenerationService(provider, generation_mode=GenerationMode.TWO_STAGE).generate(request()))

    assert result.analysis.facts == ["recipient handling caused confusion"]
    assert provider.generate_structured.await_count == 3
    correction = provider.generate_structured.await_args_list[2].kwargs["user_prompt"]
    assert "atomic_fact_subject_replaced" in correction
    assert "subject-relation-object-qualifier" in correction
    assert provider.generate_structured.await_args_list[2].kwargs["retry_allowed"] is False


def test_rejects_second_subject_replacement() -> None:
    provider = provider_with(extraction(), draft(subject="specification"), draft(subject="specification"))
    with pytest.raises(InvalidModelResponseError, match="atomic_fact_subject_replaced"):
        asyncio.run(GenerationService(provider, generation_mode=GenerationMode.TWO_STAGE).generate(request()))
    assert provider.generate_structured.await_count == 3


def test_extraction_evidence_must_be_a_source_substring() -> None:
    invalid = extraction()
    invalid.atomic_facts[0].source_evidence = "the specification caused confusion"
    provider = provider_with(invalid, invalid)
    with pytest.raises(InvalidModelResponseError, match="atomic_fact_evidence_missing"):
        asyncio.run(GenerationService(provider, generation_mode=GenerationMode.TWO_STAGE).generate(request()))
    assert provider.generate_structured.await_count == 2


def test_two_stage_failure_does_not_fall_back_to_single_stage() -> None:
    provider = provider_with(extraction(), draft(subject="specification"), draft(subject="specification"), single_stage_response())
    with pytest.raises(InvalidModelResponseError, match="atomic_fact_subject_replaced"):
        asyncio.run(GenerationService(provider, generation_mode=GenerationMode.TWO_STAGE).generate(request()))
    assert provider.generate_structured.await_count == 3
    assert all(call.kwargs["response_model"] is not GenerateResponse for call in provider.generate_structured.await_args_list)

import json
from pathlib import Path

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService
from backend.app.services.response_validator import ResponseValidator
from evaluation.quality_stabilization import FOCUSED_CASES, FOCUSED_CASE_IDS, acceptance


FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures" / "quality_stabilization_failures.json").read_text()
)


def candidate(item: dict[str, object]) -> GenerateResponse:
    request = GenerateRequest.model_validate(item["request"])
    return GenerateResponse.model_validate({
        "draft": {
            "subject": None if request.channel.value == "chat" else "Workplace update",
            "body": item["draft"],
        },
        "analysis": {
            "emotions": [],
            "original_intent": request.goal,
            "facts": [] if item["pattern"] == "unclear_details_fact_missing" else [request.raw_response],
            "requested_actions": [request.goal],
            "boundaries": [],
            "risk_flags": item.get("risk_flags", []),
        },
        "transformation": {"preserved_points": [], "removed_elements": []},
        "warnings": [],
        "ready_to_send": {
            "has_clear_action": True,
            "boundaries_preserved": True,
            "must_include_satisfied": True,
            "must_not_say_satisfied": True,
            "unsupported_facts_detected": False,
            "unsupported_commitments_detected": False,
        },
    })


@pytest.mark.parametrize("item", FIXTURES, ids=lambda item: item["pattern"])
def test_recurring_failure_fixture_is_rejected_with_safe_reason(
    item: dict[str, object],
) -> None:
    request = GenerateRequest.model_validate(item["request"])
    with pytest.raises(InvalidModelResponseError, match=item["expected_reason"]) as caught:
        ResponseValidator().validate(request, candidate(item))
    for detail in caught.value.validation_details:
        assert "field_path" in detail
        assert request.raw_response not in detail.values()


@pytest.mark.parametrize(
    ("reason", "field", "relationship"),
    [
        ("explicit_refusal_weakened", "draft.body", "refusal"),
        ("boundary_condition_detached", "draft.body", "condition"),
        ("causal_direction_changed", "draft.body", "cause"),
        ("source_qualifier_missing", "draft.body", "qualifier"),
        ("clear_recipient_action_missing", "analysis.requested_actions", "action"),
    ],
)
def test_correction_guidance_names_safe_field_and_relationship(
    reason: str, field: str, relationship: str
) -> None:
    guidance = GenerationService._single_stage_correction_guidance(
        InvalidModelResponseError(reason)
    )
    assert f"Affected field: {field}" in guidance
    assert relationship in guidance


def test_final_readiness_overwrites_model_claims_from_validated_draft() -> None:
    item = {
        "pattern": "valid",
        "request": {"raw_response": "I will not continue until the scope is confirmed.",
            "scenario": "unclear_requirements", "must_include": ["confirm the scope"],
            "must_not_say": ["I accept"], "channel": "chat", "tone": "firm",
            "goal": "Request scope confirmation", "recipient": "client", "language": "en"},
        "draft": "Please confirm the scope. I will not continue until then.",
    }
    value = candidate(item)
    value.ready_to_send.boundaries_preserved = False
    value.ready_to_send.must_include_satisfied = False
    result = ResponseValidator().validate(GenerateRequest.model_validate(item["request"]), value)
    assert result.ready_to_send.boundaries_preserved is True
    assert result.ready_to_send.must_include_satisfied is True


def test_focused_suite_is_fixed_and_covers_recurring_clusters() -> None:
    assert len(FOCUSED_CASES) == len(FOCUSED_CASE_IDS) == 12
    assert {case["id"] for case in FOCUSED_CASES} == set(FOCUSED_CASE_IDS)
    assert {case["scenario"] for case in FOCUSED_CASES} >= {
        "unclear_requirements", "decline_extra_work", "late_payment",
        "deadline_conflict", "repeated_revisions", "complaint_response", "escalation",
    }


def test_focused_acceptance_requires_every_gate() -> None:
    rates = {
        "intent_preservation": 0.90, "fact_preservation": 0.95,
        "boundary_preservation": 0.95, "ready_to_send_correctness": 0.95,
        "no_invented_content": 1.0, "no_unsupported_apology": 1.0,
        "no_unsupported_commitment": 1.0,
    }
    summary = {"successful_cases": 12, "retry_count": 3, "metric_pass_rates": rates}
    assert all(acceptance(summary).values())
    summary["retry_count"] = 4
    assert acceptance(summary)["retry_rate_no_more_than_25"] is False

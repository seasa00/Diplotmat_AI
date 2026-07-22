import json
from pathlib import Path

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.response_validator import ResponseValidator
from evaluation.provider_reliability_final import (
    CASES, contains_groups, correction_payload, failed_expectations,
    quality_metrics, sanitized_fact_wording,
)


FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "haiku_reliability_failures.json").read_text())


def test_sanitized_prior_agreement_regression_is_rejected() -> None:
    fixture = FIXTURES[0]
    request = GenerateRequest.model_validate({
        "message": fixture["source"]["message"], "channel": "email", "tone": "firm",
        "goal": fixture["source"]["goal"], "recipient": "client", "language": "th",
    })
    response = GenerateResponse.model_validate({
        "draft": {"subject": "ขอบเขตงานและการชำระเงิน", "body": fixture["sanitized_draft"]},
        "analysis": {"emotions": [], "original_intent": request.goal, "facts": ["ขอบเขตงานยังไม่ชัดเจน", "ใบแจ้งหนี้ยังไม่ได้ชำระ"], "requested_actions": ["ยืนยันขอบเขตงานและการชำระเงิน"], "boundaries": ["หยุดแก้ไขจนกว่าจะเคลียร์ทั้งสองเรื่อง"], "risk_flags": []},
        "transformation": {"preserved_points": ["หยุดแก้ไขจนกว่าจะเคลียร์ทั้งสองเรื่อง"], "removed_elements": []},
        "warnings": [],
    })
    with pytest.raises(InvalidModelResponseError, match="unsupported_fact_claim"):
        ResponseValidator().validate(request, response)


def test_delayed_is_a_valid_paraphrase_of_slow_in_reliability_evaluation() -> None:
    fixture = FIXTURES[1]
    spec = next(item for item in CASES if item["id"] == fixture["case_id"])
    assert contains_groups(fixture["sanitized_searchable"], spec["facts"])


def test_failure_diagnostics_store_predicates_not_generated_text() -> None:
    spec = next(item for item in CASES if item["id"] == "en_complaint_response_email")
    response = GenerateResponse.model_validate({
        "draft": {"subject": "Missing details", "body": "Please provide the missing details before another investigation."},
        "analysis": {"emotions": [], "original_intent": "Request missing details", "facts": ["Account details were not provided"], "requested_actions": ["Provide details"], "boundaries": ["Before another investigation"], "risk_flags": []},
        "transformation": {"preserved_points": ["Details are missing"], "removed_elements": []}, "warnings": [],
    })
    diagnostic = failed_expectations(spec, response)
    assert diagnostic["missing_fact_groups"] == [["slow", "delay"]]
    assert "Please provide" not in json.dumps(diagnostic)


def test_personal_attack_correction_names_only_the_unsupported_risk_flag() -> None:
    fixture = FIXTURES[2]
    request = GenerateRequest.model_validate({
        "message": fixture["source"]["message"], "channel": "email",
        "tone": "professional", "goal": fixture["source"]["goal"],
        "recipient": "coworker", "language": "en",
    })
    response = GenerateResponse.model_validate({
        "draft": {"subject": "Accurate specification", "body": "The handling caused confusion. Please send the accurate specification before requesting more work."},
        "analysis": {"emotions": ["frustration"], "original_intent": request.goal, "facts": ["The handling caused confusion", "An accurate specification is needed"], "requested_actions": ["Send the accurate specification"], "boundaries": ["Before requesting more work"], "risk_flags": fixture["sanitized_risk_flags"]},
        "transformation": {"preserved_points": ["Request an accurate specification"], "removed_elements": ["Personal attack"]}, "warnings": [],
    })

    details = ResponseValidator.risk_flag_details(request, response)
    assert details == {
        "field": fixture["field"],
        "unsupported_values": fixture["unsupported_values"],
        "source_backed_values": fixture["source_backed_values"],
    }
    with pytest.raises(InvalidModelResponseError, match=fixture["validation_reason"]):
        ResponseValidator().validate(request, response)

    payload = correction_payload({"messages": []}, None, fixture["validation_reason"], details)
    guidance = payload["messages"][-1]["content"]
    assert 'remove unsupported values ["accusatory_language"]' in guidance
    assert 'source-backed values: ["personal_attack"]' in guidance


def test_personal_attack_correction_preserves_confusion_fact() -> None:
    fixture = FIXTURES[3]
    spec = next(item for item in CASES if item["id"] == "en_personal_attack_email")
    response = GenerateResponse.model_validate({
        "draft": {"subject": "Accurate specification", "body": "Please send the accurate specification before requesting more work."},
        "analysis": {"emotions": [], "original_intent": "Request an accurate specification", "facts": fixture["sanitized_generated_facts"], "requested_actions": ["Send the accurate specification"], "boundaries": ["Before requesting more work"], "risk_flags": ["personal_attack"]},
        "transformation": {"preserved_points": ["Request an accurate specification"], "removed_elements": ["Personal attack"]}, "warnings": [],
    })
    assert quality_metrics(spec, response)["fact_preservation"] is False
    assert sanitized_fact_wording(spec, response) == fixture["sanitized_generated_facts"]

    guidance = correction_payload({"messages": []}, None, "unsupported_risk_flag", {
        "field": "analysis.risk_flags", "unsupported_values": ["accusatory_language"],
        "source_backed_values": ["personal_attack"],
    })["messages"][-1]["content"]
    assert "retain every source fact" in guidance
    assert "confusion, uncertainty, ambiguity, or misunderstanding" in guidance

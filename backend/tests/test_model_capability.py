import json

from backend.app.models.responses import GenerateResponse
from evaluation.model_capability import build_payload, parse_response, recommendation


VALID_RESPONSE = {
    "draft": {"subject": "Scope and payment", "body": "Please clarify the scope."},
    "analysis": {
        "emotions": ["frustration"],
        "original_intent": "Pause revisions pending scope and payment clarification",
        "facts": ["The scope is unclear", "Payment is outstanding"],
        "requested_actions": ["Clarify the scope", "Confirm payment status"],
        "boundaries": ["Further revisions are paused"],
        "risk_flags": [],
    },
    "transformation": {
        "preserved_points": ["Further revisions are paused"],
        "removed_elements": [],
    },
    "warnings": [],
}


def test_payload_uses_required_strict_generate_response_schema() -> None:
    payload = build_payload("example/model")

    assert payload["model"] == "example/model"
    assert payload["provider"] == {"require_parameters": True}
    assert payload["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "generate_response",
            "strict": True,
            "schema": GenerateResponse.model_json_schema(),
        },
    }
    assert "invoice" in payload["messages"][1]["content"]


def test_valid_response_is_recorded_without_content() -> None:
    body = {"choices": [{"message": {"content": json.dumps(VALID_RESPONSE)}}]}

    result = parse_response("example/model", 200, 12.345, body)

    assert result.structured_output_success is True
    assert result.pydantic_validation == "passed"
    assert result.safe_provider_error is None
    assert not hasattr(result, "response_body")


def test_invalid_response_uses_safe_error_and_is_not_recommended() -> None:
    invalid = parse_response(
        "bad/model", 200, 10, {"choices": [{"message": {"content": "{}"}}]}
    )
    valid = parse_response(
        "good/model",
        200,
        20,
        {"choices": [{"message": {"content": json.dumps(VALID_RESPONSE)}}]},
    )

    assert invalid.safe_provider_error == (
        "OpenRouter returned JSON that did not match GenerateResponse."
    )
    assert recommendation([invalid, valid]) == "good/model"

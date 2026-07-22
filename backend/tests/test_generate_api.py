import os

from fastapi.testclient import TestClient

os.environ["LLM_PROVIDER"] = "mock"

from backend.app.main import app
from backend.app.api.routes.generate import get_generation_service
from backend.app.core.exceptions import LLMProviderRateLimitError
from backend.app.models.responses import GenerateResponse


client = TestClient(app)


def valid_payload() -> dict[str, str]:
    return {
        "message": "The requirements are unclear and payment is outstanding.",
        "channel": "email",
        "tone": "firm",
        "goal": "Clarify the requirements and confirm payment status",
        "recipient": "client",
        "language": "en",
    }


def test_generate_success() -> None:
    response = client.post("/generate", json=valid_payload())

    assert response.status_code == 200
    assert response.json()["draft"]["subject"] == "Request for clarification"


def test_generate_rejects_empty_message() -> None:
    payload = valid_payload()
    payload["message"] = ""

    response = client.post("/generate", json=payload)

    assert response.status_code == 422


def test_generate_rejects_invalid_enum_value() -> None:
    payload = valid_payload()
    payload["tone"] = "angry"

    response = client.post("/generate", json=payload)

    assert response.status_code == 422


def test_generate_rejects_message_exceeding_maximum_length() -> None:
    payload = valid_payload()
    payload["message"] = "x" * 5001

    response = client.post("/generate", json=payload)

    assert response.status_code == 422


def test_generate_response_matches_schema() -> None:
    response = client.post("/generate", json=valid_payload())

    assert response.status_code == 200
    parsed = GenerateResponse.model_validate(response.json())
    assert parsed.warnings == []
    assert parsed.analysis.requested_actions
    assert parsed.ready_to_send.must_include_satisfied is True


def test_generate_accepts_new_controlled_workflow_request() -> None:
    payload = valid_payload()
    payload.pop("message")
    payload.update({
        "received_message": "Can you add another revision?",
        "raw_response": "I will not revise again until the requirements are final.",
        "scenario": "repeated_revisions",
        "must_include": [],
        "must_not_say": [],
    })
    response = client.post("/generate", json=payload)
    assert response.status_code == 200
    assert "ready_to_send" in response.json()


def test_generate_rejects_missing_raw_response_and_legacy_message() -> None:
    payload = valid_payload()
    payload.pop("message")
    response = client.post("/generate", json=payload)
    assert response.status_code == 422


def test_chat_response_has_no_subject() -> None:
    payload = valid_payload()
    payload["channel"] = "chat"

    response = client.post("/generate", json=payload)

    assert response.status_code == 200
    assert response.json()["draft"]["subject"] is None


def test_rate_limit_returns_safe_error_and_retry_after_header() -> None:
    class RateLimitedService:
        async def generate(self, request: object) -> None:
            del request
            raise LLMProviderRateLimitError(retry_after="120")

    app.dependency_overrides[get_generation_service] = lambda: RateLimitedService()
    try:
        response = client.post("/generate", json=valid_payload())
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert response.status_code == 429
    assert response.headers["retry-after"] == "120"
    assert response.json() == {
        "detail": {
            "code": "RATE_LIMITED",
            "message": "The message service is temporarily rate limited. Please try again.",
        }
    }

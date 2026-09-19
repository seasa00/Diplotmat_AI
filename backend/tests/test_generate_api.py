import os
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

os.environ["LLM_PROVIDER"] = "mock"

from backend.app.main import app
from backend.app.api.routes.generate import get_generation_service
from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import LLMProviderRateLimitError
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService
from backend.app.services.edit_rewrite import EditPlanValidator
from backend.app.services.llm.mock import MockLLMProvider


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


def test_generate_accepts_blank_desired_outcome() -> None:
    class CapturingService:
        received_goal: str | None = None

        async def generate(self, request: object) -> GenerateResponse:
            self.received_goal = request.goal  # type: ignore[attr-defined]
            return GenerateResponse.model_validate({
                "draft": {"subject": "Subject", "body": "Body"},
                "analysis": {"emotions": [], "original_intent": "State the point", "facts": [], "requested_actions": [], "boundaries": [], "risk_flags": []},
                "transformation": {"preserved_points": [], "removed_elements": []},
            })

    service = CapturingService()
    payload = valid_payload()
    payload["goal"] = ""

    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        response = client.post("/generate", json=payload)
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert response.status_code == 200
    assert service.received_goal == ""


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


def test_invalid_channel_is_a_local_422_without_a_provider_call() -> None:
    class CountingService:
        calls = 0

        async def generate(self, request: object) -> None:
            del request
            self.calls += 1

    service = CountingService()
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        response = client.post("/generate", json={**valid_payload(), "channel": "letter"})
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert response.status_code == 422
    assert response.status_code != 502
    assert service.calls == 0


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


def test_generate_accepts_must_include_items_present_in_english_and_thai() -> None:
    class CountingService:
        calls = 0

        async def generate(self, request: object) -> GenerateResponse:
            del request
            self.calls += 1
            return GenerateResponse.model_validate({
                "draft": {"subject": "Subject", "body": "Body"},
                "analysis": {"emotions": ["calm"], "original_intent": "State the point", "facts": ["Fact"], "requested_actions": ["Act"], "boundaries": ["Boundary"], "risk_flags": ["none"]},
                "transformation": {"preserved_points": ["Point"], "removed_elements": ["None"]},
            })

    service = CountingService()
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        payload = valid_payload()
        payload.pop("message")
        english = client.post("/generate", json={
            **payload,
            "raw_response": "Please CONFIRM the payment status before proceeding.",
            "must_include": ["confirm the payment status"],
        })
        thai = client.post("/generate", json={
            **payload,
            "raw_response": "กรุณายืนยันสถานะการชำระเงินก่อนดำเนินการต่อ",
            "must_include": ["ยืนยันสถานะการชำระเงิน"],
            "language": "th",
        })
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert english.status_code == thai.status_code == 200
    assert service.calls == 2


def test_generate_rejects_missing_must_include_without_calling_provider() -> None:
    class CountingProvider(MockLLMProvider):
        calls = 0

        async def generate_structured(self, **kwargs: object) -> object:
            self.calls += 1
            return await super().generate_structured(**kwargs)

    provider = CountingProvider()
    service = GenerationService(provider)
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        payload = valid_payload()
        payload.pop("message")
        response = client.post("/generate", json={
            **payload,
            "raw_response": "กรุณายืนยันสถานะการชำระเงิน",
            "must_include": ["ยืนยันสถานะการชำระเงิน", "ชี้แจงขอบเขตงาน", "Confirm payment"],
            "language": "th",
        })
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert response.status_code == 422
    assert response.json() == {
        "detail": {
            "code": "MUST_INCLUDE_NOT_IN_RAW_RESPONSE",
            "message": "Each required point must appear in what you want to say.",
            "missing_items": ["ชี้แจงขอบเขตงาน", "Confirm payment"],
        }
    }
    assert provider.calls == 0


def test_chat_response_has_no_subject() -> None:
    payload = valid_payload()
    payload["channel"] = "chat"

    response = client.post("/generate", json=payload)

    assert response.status_code == 200
    assert response.json()["draft"]["subject"] is None


def test_edit_rewrite_api_accepts_controlled_email_and_chat_workflows() -> None:
    class CountingProvider(MockLLMProvider):
        calls = 0

        async def generate_structured(self, **kwargs: object) -> object:
            self.calls += 1
            return await super().generate_structured(**kwargs)

    provider = CountingProvider()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        email_payload = {
            "received_message": "Please make another revision.",
            "raw_response": "Please confirm the payment status before further revisions.",
            "scenario": "late_payment",
            "must_include": ["confirm the payment status"],
            "must_not_say": ["I accept responsibility"],
            "channel": "email",
            "tone": "firm",
            "goal": "Confirm payment before more revisions",
            "recipient": "client",
            "language": "en",
        }
        email = client.post("/generate", json=email_payload)
        chat = client.post("/generate", json={**email_payload, "channel": "chat"})
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert email.status_code == chat.status_code == 200
    assert email.json()["draft"]["subject"] == "Payment status request"
    assert chat.json()["draft"]["subject"] is None
    assert provider.calls == 2
    for response in (email, chat):
        payload = response.json()
        assert payload["draft"]["body"]
        assert payload["ready_to_send"]["must_include_satisfied"] is True
        assert set(payload["transformation"]) == {"preserved_points", "removed_elements"}


def test_edit_rewrite_thai_email_uses_a_safe_localized_subject() -> None:
    raw_response = "กรุณาตรวจสอบรายละเอียดงาน"
    plan = EditPlanValidator().source_plan(raw_response)
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=plan),
    })()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        response = client.post("/generate", json={
            "raw_response": raw_response,
            "channel": "email",
            "recipient": "client",
            "language": "th",
        })
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    assert response.status_code == 200
    assert response.json()["draft"]["subject"] == "ข้อความเกี่ยวกับงาน"
    assert provider.generate_structured.await_count == 1


def test_edit_rewrite_api_accepts_blank_or_omitted_desired_outcome() -> None:
    raw_response = "Please confirm the payment status before further revisions."
    plan = EditPlanValidator().source_plan(raw_response)
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=plan),
    })()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        payload = {
            "raw_response": raw_response,
            "channel": "email",
            "tone": "firm",
            "recipient": "client",
            "language": "en",
        }
        omitted = client.post("/generate", json=payload)
        blank = client.post("/generate", json={**payload, "goal": ""})
    finally:
        app.dependency_overrides.pop(get_generation_service, None)

    for response in (omitted, blank):
        assert response.status_code == 200
        assert response.json()["analysis"]["original_intent"] == (
            "Preserve the meaning and boundaries of the original response."
        )
    assert provider.generate_structured.await_count == 2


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

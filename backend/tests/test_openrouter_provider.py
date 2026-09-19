import asyncio
import json
import logging
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.app.core.exceptions import (
    InvalidModelResponseError,
    LLMProviderAuthenticationError,
    LLMProviderError,
    LLMProviderRateLimitError,
    LLMProviderTimeoutError,
    LLMProviderUnavailableError,
)
from backend.app.models.responses import GenerateResponse
from backend.app.services.llm.openrouter import OpenRouterProvider


VALID_RESPONSE = {
    "draft": {"subject": "Clarification", "body": "Please clarify the scope."},
    "analysis": {
        "emotions": ["frustration"],
        "original_intent": "Request clarification",
        "facts": ["The scope is unclear"],
        "requested_actions": ["Clarify the scope"],
        "boundaries": [],
        "risk_flags": [],
    },
    "transformation": {
        "preserved_points": ["Clarification is required"],
        "removed_elements": [],
    },
    "warnings": [],
}


class StubResponse:
    def __init__(
        self, status_code: int, data: Any, headers: dict[str, str] | None = None
    ) -> None:
        self.status_code = status_code
        self._data = data
        self.headers = headers or {}

    def json(self) -> Any:
        return self._data


def provider_with(post: AsyncMock, **kwargs: object) -> OpenRouterProvider:
    client = type("Client", (), {"post": post})()
    return OpenRouterProvider(api_key="test-key", client=client, **kwargs)


def completion(content: str) -> StubResponse:
    return StubResponse(200, {"choices": [{"message": {"content": content}}]})


def generate(provider: OpenRouterProvider) -> GenerateResponse:
    return asyncio.run(
        provider.generate_structured(
            system_prompt="system prompt",
            user_prompt="synthetic user prompt",
            response_model=GenerateResponse,
        )
    )


def test_nemotron_posts_prompt_schema_request_and_validates_json_content() -> None:
    post = AsyncMock(return_value=completion(json.dumps(VALID_RESPONSE)))
    provider = provider_with(post)

    result = generate(provider)

    assert isinstance(result, GenerateResponse)
    request = post.await_args
    assert request.args[0] == "https://openrouter.ai/api/v1/chat/completions"
    assert request.kwargs["headers"]["Authorization"] == "Bearer test-key"
    assert request.kwargs["timeout"] == 30.0
    payload = request.kwargs["json"]
    assert payload["model"] == "nvidia/nemotron-3-ultra-550b-a55b:free"
    assert payload["messages"][1] == {
        "role": "user",
        "content": "synthetic user prompt",
    }
    assert payload["messages"][0]["content"].startswith("system prompt\n\n")
    assert "Return only one valid JSON object" in payload["messages"][0]["content"]
    assert json.dumps(
        GenerateResponse.model_json_schema(),
        ensure_ascii=False,
        separators=(",", ":"),
    ) in payload["messages"][0]["content"]
    assert "provider" not in payload
    assert "response_format" not in payload


def test_other_models_post_strict_json_schema_request() -> None:
    post = AsyncMock(return_value=completion(json.dumps(VALID_RESPONSE)))
    provider = provider_with(post, model="another/model")

    assert isinstance(generate(provider), GenerateResponse)

    payload = post.await_args.kwargs["json"]
    assert payload["provider"] == {"require_parameters": True}
    assert payload["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "generate_response",
            "strict": True,
            "schema": GenerateResponse.model_json_schema(),
        },
    }


def test_nemotron_unwraps_one_complete_markdown_json_fence() -> None:
    post = AsyncMock(return_value=completion(f"```json\n{json.dumps(VALID_RESPONSE)}\n```"))
    provider = provider_with(post, max_retries=0)

    assert isinstance(generate(provider), GenerateResponse)


def test_extracts_one_json_object_from_leading_and_trailing_provider_text() -> None:
    content = f"Result follows:\n{json.dumps(VALID_RESPONSE)}\nEnd of result."
    provider = provider_with(AsyncMock(return_value=completion(content)), max_retries=0)
    assert isinstance(generate(provider), GenerateResponse)


def test_rejects_multiple_provider_json_objects_as_malformed() -> None:
    content = f"{json.dumps(VALID_RESPONSE)}\n{json.dumps(VALID_RESPONSE)}"
    provider = provider_with(AsyncMock(return_value=completion(content)), max_retries=0)
    with pytest.raises(InvalidModelResponseError):
        generate(provider)


@pytest.mark.parametrize(
    "content",
    [
        f"  {json.dumps(VALID_RESPONSE)}  ",
        f"\ufeff{json.dumps(VALID_RESPONSE)}",
        f" \ufeff  {json.dumps(VALID_RESPONSE)}  ",
    ],
)
def test_nemotron_safely_normalizes_whitespace_and_bom(content: str) -> None:
    provider = provider_with(AsyncMock(return_value=completion(content)), max_retries=0)

    assert isinstance(generate(provider), GenerateResponse)


def test_nemotron_rejects_malformed_json() -> None:
    post = AsyncMock(return_value=completion("not json"))
    provider = provider_with(post, max_retries=0)

    with pytest.raises(InvalidModelResponseError) as captured:
        generate(provider)

    assert captured.value.args == ("malformed_json",)


def test_nemotron_rejects_schema_invalid_json() -> None:
    post = AsyncMock(return_value=completion(json.dumps({"draft": {"body": "Hi"}})))
    provider = provider_with(post, max_retries=0)

    with pytest.raises(InvalidModelResponseError) as captured:
        generate(provider)

    assert captured.value.args == ("schema_validation_failed",)
    assert captured.value.validation_details == (
        {"field_path": "analysis", "error_type": "missing", "issue": "missing"},
        {"field_path": "transformation", "error_type": "missing", "issue": "missing"},
    )


def test_late_payment_schema_failure_reports_only_sanitized_field_details() -> None:
    invalid = {**VALID_RESPONSE, "warnings": "private rejected model text"}
    invalid["analysis"] = {**VALID_RESPONSE["analysis"], "confidence": "secret"}
    post = AsyncMock(return_value=completion(json.dumps(invalid)))
    provider = provider_with(post, max_retries=0)

    with pytest.raises(InvalidModelResponseError) as captured:
        generate(provider)

    assert captured.value.validation_details == (
        {
            "field_path": "analysis.confidence",
            "error_type": "extra_forbidden",
            "issue": "extra",
        },
        {"field_path": "warnings", "error_type": "list_type", "issue": "invalid"},
    )
    assert "private rejected model text" not in str(captured.value.validation_details)


def test_schema_retry_prompt_uses_exact_sanitized_validation_errors() -> None:
    invalid = {**VALID_RESPONSE, "warnings": "private rejected model text"}
    post = AsyncMock(
        side_effect=[completion(json.dumps(invalid)), completion(json.dumps(VALID_RESPONSE))]
    )
    provider = provider_with(post, max_retries=1)

    assert isinstance(generate(provider), GenerateResponse)

    correction = post.await_args_list[1].kwargs["json"]["messages"][-1]["content"]
    assert '"field_path":"warnings"' in correction
    assert '"error_type":"list_type"' in correction
    assert '"issue":"invalid"' in correction
    assert "private rejected model text" not in correction
    assert post.await_count == 2


def test_nemotron_retries_invalid_json_once_then_succeeds() -> None:
    post = AsyncMock(
        side_effect=[completion("not json"), completion(json.dumps(VALID_RESPONSE))]
    )
    provider = provider_with(post, max_retries=1)

    assert isinstance(generate(provider), GenerateResponse)
    assert post.await_count == 2
    correction = post.await_args_list[1].kwargs["json"]["messages"]
    assert correction[-2] == {"role": "assistant", "content": "not json"}
    assert "JSON Schema:" in correction[-1]["content"]
    assert "Validation error:" in correction[-1]["content"]
    assert "corrected JSON only" in correction[-1]["content"]
    assert "Do not imply a prior agreement or discussion" in correction[-1]["content"]
    assert "ตามที่ตกลงไว้" in correction[-1]["content"]
    assert "not json" not in correction[-1]["content"]


def test_nemotron_retry_exhaustion_maps_to_invalid_model_response() -> None:
    post = AsyncMock(return_value=completion("not json"))
    provider = provider_with(post, max_retries=1)

    with pytest.raises(InvalidModelResponseError):
        generate(provider)

    assert post.await_count == 2


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, LLMProviderAuthenticationError),
        (403, LLMProviderAuthenticationError),
        (429, LLMProviderRateLimitError),
        (502, LLMProviderUnavailableError),
        (400, LLMProviderError),
    ],
)
def test_maps_http_status_to_safe_exception(
    status: int, expected: type[LLMProviderError]
) -> None:
    provider = provider_with(
        AsyncMock(return_value=StubResponse(status, {"error": "raw secret"})),
        max_retries=0,
    )

    with pytest.raises(expected) as captured:
        generate(provider)

    assert "raw secret" not in str(captured.value)


def test_does_not_retry_unavailable_response() -> None:
    post = AsyncMock(return_value=StubResponse(503, {"error": "unavailable"}))
    provider = provider_with(post, max_retries=1)

    with pytest.raises(LLMProviderUnavailableError):
        generate(provider)

    assert post.await_count == 1


def test_does_not_retry_timeout() -> None:
    post = AsyncMock(side_effect=httpx.ReadTimeout("timed out"))
    provider = provider_with(post, max_retries=1)

    with pytest.raises(LLMProviderTimeoutError):
        generate(provider)

    assert post.await_count == 1


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("120", "120"),
        (" 00120 ", "120"),
        ("Wed, 21 Oct 2037 07:28:00 GMT", "Wed, 21 Oct 2037 07:28:00 GMT"),
        ("not-a-retry-value", None),
    ],
)
def test_429_is_not_retried_and_preserves_valid_retry_after(
    header: str, expected: str | None
) -> None:
    post = AsyncMock(
        return_value=StubResponse(
            429, {"error": "quota details"}, headers={"Retry-After": header}
        )
    )
    provider = provider_with(post, max_retries=1)

    with pytest.raises(LLMProviderRateLimitError) as captured:
        generate(provider)

    assert captured.value.code == "RATE_LIMITED"
    assert captured.value.retry_after == expected
    assert post.await_count == 1
    assert provider.last_retry_count == 0


def test_rejects_malformed_response_after_retry() -> None:
    post = AsyncMock(return_value=completion("not json"))
    provider = provider_with(post, max_retries=1)

    with pytest.raises(InvalidModelResponseError):
        generate(provider)

    assert post.await_count == 2


def test_finish_reason_error_is_provider_error_without_structured_parsing() -> None:
    raw_provider_content = "upstream failure body must never be diagnosed"
    post = AsyncMock(return_value=StubResponse(200, {
        "choices": [{
            "finish_reason": "error",
            "native_finish_reason": "provider_error",
            "error": {"code": "upstream_failed", "message": raw_provider_content},
            "message": {"content": raw_provider_content},
        }],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0},
    }))
    provider = provider_with(post, max_retries=1)

    with pytest.raises(LLMProviderError) as captured:
        generate(provider)

    diagnostics = captured.value.sanitized_diagnostics
    assert diagnostics["parse_category"] == "provider_error"
    assert diagnostics["finish_reason"] == "error"
    assert diagnostics["provider_error_code"] == "upstream_failed"
    assert diagnostics["response_content_type"] == "str"
    assert diagnostics["response_length"] == len(raw_provider_content)
    assert post.await_count == 1
    assert raw_provider_content not in str(diagnostics)


def test_valid_structured_response_records_bounded_metadata() -> None:
    provider = provider_with(AsyncMock(return_value=StubResponse(200, {
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(VALID_RESPONSE)}}],
        "usage": {"prompt_tokens": 9, "completion_tokens": 12},
    })), max_retries=0)

    assert isinstance(generate(provider), GenerateResponse)
    assert provider.last_response_diagnostics == {
        "failure_stage": "provider_structured_output",
        "parse_category": "valid_structured_output",
        "http_status": 200,
        "response_content_type": "str",
        "response_length": len(json.dumps(VALID_RESPONSE)),
        "pydantic_error_type": None,
        "pydantic_error_count": 0,
        "finish_reason": "stop",
        "native_finish_reason": None,
        "provider_error_code": None,
        "provider_error_category": None,
        "requested_max_tokens": None,
        "prompt_token_count": 9,
        "completion_token_count": 12,
        "response_format_type": None,
        "provider": "openrouter",
        "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
    }


def test_logs_metadata_without_secrets_or_prompts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    post = AsyncMock(side_effect=httpx.ConnectError("test-key raw prompt"))
    provider = provider_with(post, model="safe-model")

    with caplog.at_level(logging.ERROR, logger="backend.app.services.llm.openrouter"):
        with pytest.raises(LLMProviderError):
            generate(provider)

    assert "selected_model=safe-model" in caplog.text
    assert "api_key_present=True" in caplog.text
    assert "test-key" not in caplog.text
    assert "synthetic user prompt" not in caplog.text

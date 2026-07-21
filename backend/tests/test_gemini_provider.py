import asyncio
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.core.exceptions import (
    InvalidModelResponseError,
    LLMProviderError,
    LLMProviderTimeoutError,
)
from backend.app.models.responses import GenerateResponse
from backend.app.services.llm.gemini import GeminiProvider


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


def provider_with(mock_generate: AsyncMock, **kwargs: object) -> GeminiProvider:
    client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=mock_generate))
    )
    return GeminiProvider(api_key="test-key", client=client, **kwargs)


def test_successfully_parses_structured_response() -> None:
    generate = AsyncMock(return_value=SimpleNamespace(text=json.dumps(VALID_RESPONSE)))
    provider = provider_with(generate)

    result = asyncio.run(
        provider.generate_structured(
            system_prompt="system",
            user_prompt="user",
            response_model=GenerateResponse,
        )
    )

    assert isinstance(result, GenerateResponse)
    assert result.draft.subject == "Clarification"
    config = generate.await_args.kwargs["config"]
    assert config["response_mime_type"] == "application/json"
    assert config["response_json_schema"] == GenerateResponse.model_json_schema()
    assert "response_schema" not in config


def test_uses_json_schema_to_avoid_legacy_additional_properties_error() -> None:
    async def reject_legacy_schema(**kwargs: object) -> SimpleNamespace:
        config = kwargs["config"]
        if "response_schema" in config:
            schema = GenerateResponse.model_json_schema()
            if schema.get("additionalProperties") is False:
                raise RuntimeError(
                    'HTTP 400: Unknown name "additional_properties" at '
                    "generation_config.response_schema"
                )
        return SimpleNamespace(text=json.dumps(VALID_RESPONSE))

    generate = AsyncMock(side_effect=reject_legacy_schema)
    provider = provider_with(generate)

    result = asyncio.run(
        provider.generate_structured(
            system_prompt="system",
            user_prompt="user",
            response_model=GenerateResponse,
        )
    )

    assert isinstance(result, GenerateResponse)
    config = generate.await_args.kwargs["config"]
    assert config["response_json_schema"]["additionalProperties"] is False
    assert "response_schema" not in config


def test_maps_provider_timeout() -> None:
    async def slow_response(**kwargs: object) -> None:
        del kwargs
        await asyncio.sleep(0.05)

    provider = provider_with(AsyncMock(side_effect=slow_response), timeout_seconds=0.001)

    with pytest.raises(LLMProviderTimeoutError):
        asyncio.run(
            provider.generate_structured(
                system_prompt="system",
                user_prompt="user",
                response_model=GenerateResponse,
            )
        )


def test_maps_provider_error_without_exposing_raw_error() -> None:
    generate = AsyncMock(side_effect=RuntimeError("secret provider details"))
    provider = provider_with(generate)

    with pytest.raises(LLMProviderError) as captured:
        asyncio.run(
            provider.generate_structured(
                system_prompt="system",
                user_prompt="user",
                response_model=GenerateResponse,
            )
        )

    assert "secret provider details" not in str(captured.value)
    assert generate.await_count == 1


def test_logs_safe_provider_error_details(caplog: pytest.LogCaptureFixture) -> None:
    class ProviderFailure(Exception):
        status_code = 429
        message = "Quota exceeded"

    generate = AsyncMock(side_effect=ProviderFailure())
    provider = provider_with(generate, model="gemini-3.5-flash")

    with caplog.at_level(logging.ERROR, logger="backend.app.services.llm.gemini"):
        with pytest.raises(LLMProviderError):
            asyncio.run(
                provider.generate_structured(
                    system_prompt="system-secret",
                    user_prompt="raw-user-message-secret",
                    response_model=GenerateResponse,
                )
            )

    assert "exception_type=ProviderFailure" in caplog.text
    assert "provider_status=429" in caplog.text
    assert "provider_message=Quota exceeded" in caplog.text
    assert "selected_model=gemini-3.5-flash" in caplog.text
    assert "api_key_present=True" in caplog.text
    assert "test-key" not in caplog.text
    assert "system-secret" not in caplog.text
    assert "raw-user-message-secret" not in caplog.text


def test_redacts_api_key_and_raw_message_from_provider_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    raw_message = "raw-user-message-secret"
    generate = AsyncMock(
        side_effect=RuntimeError(f"Failure for {raw_message} using test-key")
    )
    provider = provider_with(generate)

    with caplog.at_level(logging.ERROR, logger="backend.app.services.llm.gemini"):
        with pytest.raises(LLMProviderError):
            asyncio.run(
                provider.generate_structured(
                    system_prompt="system",
                    user_prompt=f'{{"message":"{raw_message}"}}',
                    response_model=GenerateResponse,
                )
            )

    assert "provider_message=Failure for [REDACTED] using [REDACTED]" in caplog.text
    assert raw_message not in caplog.text
    assert "test-key" not in caplog.text


def test_rejects_malformed_response_after_retry() -> None:
    generate = AsyncMock(return_value=SimpleNamespace(parsed=None, text="not json"))
    provider = provider_with(generate, max_retries=1)

    with pytest.raises(InvalidModelResponseError):
        asyncio.run(
            provider.generate_structured(
                system_prompt="system",
                user_prompt="user",
                response_model=GenerateResponse,
            )
        )

    assert generate.await_count == 2


def test_retry_can_recover_from_malformed_response() -> None:
    generate = AsyncMock(
        side_effect=[
            SimpleNamespace(parsed=None, text="{}"),
            SimpleNamespace(text=json.dumps(VALID_RESPONSE)),
        ]
    )
    provider = provider_with(generate, max_retries=1)

    result = asyncio.run(
        provider.generate_structured(
            system_prompt="system",
            user_prompt="user",
            response_model=GenerateResponse,
        )
    )

    assert isinstance(result, GenerateResponse)
    assert generate.await_count == 2

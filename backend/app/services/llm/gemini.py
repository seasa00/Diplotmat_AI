import asyncio
import json
import logging
from typing import Any

from pydantic import ValidationError

from backend.app.core.exceptions import (
    ConfigurationError,
    InvalidModelResponseError,
    LLMProviderError,
    LLMProviderTimeoutError,
)
from backend.app.services.llm.base import LLMProvider, T


logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    def __init__(
        self,
        *,
        api_key: str | None,
        model: str = "gemini-2.5-flash",
        timeout_seconds: float = 30.0,
        max_retries: int = 1,
        client: Any | None = None,
    ) -> None:
        if not api_key:
            raise ConfigurationError("GEMINI_API_KEY is required for Gemini.")
        if timeout_seconds <= 0:
            raise ConfigurationError("LLM_TIMEOUT_SECONDS must be positive.")

        self._model = model
        self._api_key = api_key
        self._api_key_present = bool(api_key)
        self._timeout_seconds = timeout_seconds
        self._max_retries = min(max(max_retries, 0), 1)
        self._last_retry_count = 0
        self._client = client or self._create_client(api_key)

    @property
    def selected_provider(self) -> str:
        return "gemini"

    @property
    def selected_model(self) -> str:
        return self._model

    @property
    def last_retry_count(self) -> int:
        return self._last_retry_count

    @staticmethod
    def _create_client(api_key: str) -> Any:
        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover - packaging failure
            raise ConfigurationError("The Gemini SDK is unavailable.") from exc
        return genai.Client(api_key=api_key)

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        retry_allowed: bool = True,
    ) -> T:
        self._last_retry_count = 0
        retry_limit = self._max_retries if retry_allowed else 0
        for attempt in range(retry_limit + 1):
            self._last_retry_count = attempt
            try:
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=self._model,
                        contents=user_prompt,
                        config={
                            "system_instruction": system_prompt,
                            "response_mime_type": "application/json",
                            "response_json_schema": response_model.model_json_schema(),
                        },
                    ),
                    timeout=self._timeout_seconds,
                )
            except TimeoutError as exc:
                self._log_provider_exception(exc, user_prompt=user_prompt)
                raise LLMProviderTimeoutError() from exc
            except Exception as exc:
                self._log_provider_exception(exc, user_prompt=user_prompt)
                raise LLMProviderError() from exc

            try:
                text = getattr(response, "text", None)
                if not isinstance(text, str):
                    raise ValueError("Gemini response has no structured content.")
                return response_model.model_validate_json(text)
            except (ValidationError, ValueError):
                if attempt == retry_limit:
                    raise InvalidModelResponseError() from None

        raise InvalidModelResponseError()  # pragma: no cover

    def _log_provider_exception(self, exc: Exception, *, user_prompt: str) -> None:
        provider_status = getattr(exc, "status_code", None)
        if provider_status is None:
            provider_status = getattr(exc, "code", None)
        provider_message = getattr(exc, "message", None) or str(exc)
        sensitive_values = [self._api_key, user_prompt]
        try:
            raw_message = json.loads(user_prompt).get("message")
            sensitive_values.append(raw_message)
        except (AttributeError, json.JSONDecodeError):
            pass
        for sensitive_value in sensitive_values:
            if sensitive_value:
                provider_message = provider_message.replace(sensitive_value, "[REDACTED]")
        logger.error(
            "Gemini request failed: exception_type=%s provider_status=%s "
            "provider_message=%s selected_model=%s api_key_present=%s",
            type(exc).__name__,
            provider_status,
            provider_message,
            self._model,
            self._api_key_present,
        )

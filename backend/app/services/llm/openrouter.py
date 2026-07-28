import json
import logging
import re
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from pydantic import ValidationError

from backend.app.core.exceptions import (
    ConfigurationError,
    InvalidModelResponseError,
    LLMProviderAuthenticationError,
    LLMProviderError,
    LLMProviderRateLimitError,
    LLMProviderTimeoutError,
    LLMProviderUnavailableError,
)
from backend.app.services.llm.base import LLMProvider, T


logger = logging.getLogger(__name__)

NEMOTRON_PROMPT_JSON_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
_COMPLETE_JSON_FENCE = re.compile(
    r"\A```(?:json)?[ \t]*\r?\n(?P<content>.*)\r?\n```\Z",
    re.IGNORECASE | re.DOTALL,
)


class OpenRouterProvider(LLMProvider):
    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = "https://openrouter.ai/api/v1",
        model: str = "nvidia/nemotron-3-ultra-550b-a55b:free",
        timeout_seconds: float = 30.0,
        max_retries: int = 1,
        client: Any | None = None,
    ) -> None:
        if not api_key:
            raise ConfigurationError("OPENROUTER_API_KEY is required for OpenRouter.")
        if not base_url:
            raise ConfigurationError("OPENROUTER_BASE_URL is required for OpenRouter.")
        if timeout_seconds <= 0:
            raise ConfigurationError("LLM_TIMEOUT_SECONDS must be positive.")

        self._api_key = api_key
        self._api_key_present = bool(api_key)
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._max_retries = min(max(max_retries, 0), 1)
        self._last_retry_count = 0
        self._client = client or httpx.AsyncClient()

    @property
    def selected_provider(self) -> str:
        return "openrouter"

    @property
    def selected_model(self) -> str:
        return self._model

    @property
    def last_retry_count(self) -> int:
        return self._last_retry_count

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        retry_allowed: bool = True,
    ) -> T:
        self._last_retry_count = 0
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
        }
        if self._model == NEMOTRON_PROMPT_JSON_MODEL:
            messages[0]["content"] = self._prompt_for_json_response(
                system_prompt, response_model
            )
        else:
            payload.update(
                {
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "generate_response",
                            "strict": True,
                            "schema": response_model.model_json_schema(),
                        },
                    },
                    "provider": {"require_parameters": True},
                },
            )

        request_messages = messages
        retry_limit = self._max_retries if retry_allowed else 0
        for attempt in range(retry_limit + 1):
            self._last_retry_count = attempt
            payload["messages"] = request_messages
            try:
                response = await self._client.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=self._timeout_seconds,
                )
            except httpx.TimeoutException as exc:
                self._log_failure(type(exc).__name__, None)
                raise LLMProviderTimeoutError() from exc
            except httpx.HTTPError as exc:
                self._log_failure(type(exc).__name__, None)
                raise LLMProviderError() from exc

            if response.status_code >= 400:
                retry_after = None
                if response.status_code == 429:
                    retry_after = self._validated_retry_after(
                        response.headers.get("Retry-After")
                    )
                mapped_error = self._map_status(
                    response.status_code, retry_after=retry_after
                )
                self._log_failure(type(mapped_error).__name__, response.status_code)
                raise mapped_error

            content: Any = None
            try:
                data = response.json()
                if isinstance(data, dict) and "error" in data:
                    raise ValueError("OpenRouter response contained an error payload.")
                content = data["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise ValueError("OpenRouter response content is not text.")
                if not content.strip():
                    raise ValueError("OpenRouter response content is empty.")
                normalized = self._normalize_json_content(content)
                return response_model.model_validate_json(normalized)
            except (KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
                if attempt == retry_limit:
                    error = InvalidModelResponseError(
                        self._invalid_response_reason(exc),
                        validation_details=self.sanitize_validation_details(exc),
                    )
                    # This deliberately excludes content, prompts, and credentials.
                    error.sanitized_diagnostics = self._structured_output_diagnostics(
                        exc, content, response.status_code
                    )
                    raise error from None
                request_messages = [
                    *messages,
                    {"role": "assistant", "content": content if isinstance(content, str) else ""},
                    {
                        "role": "user",
                        "content": self.build_correction_prompt(response_model, exc),
                    },
                ]

        raise InvalidModelResponseError()  # pragma: no cover

    @staticmethod
    def _invalid_response_reason(exc: Exception) -> str:
        if isinstance(exc, ValidationError):
            if any(error.get("type") == "json_invalid" for error in exc.errors()):
                return "malformed_json"
            return "schema_validation_failed"
        return "schema_validation_failed"

    @staticmethod
    def _structured_output_diagnostics(
        exc: Exception, content: Any, http_status: int | None
    ) -> dict[str, object]:
        """Return bounded metadata for a rejected structured response only."""
        errors = exc.errors() if isinstance(exc, ValidationError) else ()
        error_types = [str(error.get("type", "validation_error")) for error in errors]
        if isinstance(exc, ValidationError) and "json_invalid" in error_types:
            stripped = content.strip() if isinstance(content, str) else ""
            parse_category = (
                "truncated_json" if stripped.startswith(("{", "[")) else "non_json_text"
            )
        elif isinstance(exc, ValidationError) and "enum" in error_types:
            parse_category = "wrong_enum"
        elif isinstance(exc, ValidationError) and "missing" in error_types:
            parse_category = "missing_fields"
        elif isinstance(exc, KeyError):
            parse_category = "response_content_missing"
        elif isinstance(exc, IndexError):
            parse_category = "response_choices_missing"
        elif isinstance(exc, TypeError):
            parse_category = "response_content_non_text"
        elif isinstance(exc, ValueError):
            message = str(exc)
            if "error payload" in message:
                parse_category = "provider_error_payload"
            elif "empty" in message:
                parse_category = "empty_content"
            elif "not text" in message:
                parse_category = "response_content_non_text"
            else:
                parse_category = "response_payload_invalid"
        else:
            parse_category = "schema_validation_failed"
        return {
            "failure_stage": "provider_structured_output",
            "parse_category": parse_category,
            "http_status": http_status,
            "response_content_type": type(content).__name__ if content is not None else None,
            "response_length": min(len(content), 10_000) if isinstance(content, str) else None,
            "pydantic_error_type": error_types[0] if error_types else None,
            "pydantic_error_count": len(error_types),
        }

    @staticmethod
    def _normalize_json_content(content: str) -> str:
        normalized = content.strip().removeprefix("\ufeff").strip()
        match = _COMPLETE_JSON_FENCE.fullmatch(normalized)
        if match:
            normalized = match.group("content").strip()
        start = normalized.find("{")
        if start < 0:
            return normalized
        try:
            value, end = json.JSONDecoder().raw_decode(normalized[start:])
        except ValueError:
            return normalized
        if not isinstance(value, dict):
            return normalized
        trailing = normalized[start + end :].strip()
        if "{" in trailing or "}" in trailing:
            return normalized
        return normalized[start : start + end]

    @staticmethod
    def build_correction_prompt(
        response_model: type[T], validation_error: Exception
    ) -> str:
        schema = json.dumps(
            response_model.model_json_schema(), ensure_ascii=False, separators=(",", ":")
        )
        details = OpenRouterProvider.sanitize_validation_details(validation_error)
        error = json.dumps(details, ensure_ascii=True, separators=(",", ":"))
        return (
            "Your previous response was invalid. Return corrected JSON only, with no "
            "Markdown fence or surrounding prose. Do not add or invent field values. "
            "Do not imply a prior agreement or discussion, including 'as agreed', "
            "'ตามข้อตกลง', or 'ตามที่ตกลงไว้', unless the "
            "source explicitly states it. The affected field must satisfy the "
            "required schema property. Do not introduce new facts, commitments, "
            "dates, names, or amounts while correcting it. "
            f"JSON Schema: {schema}\nValidation error: {error}"
        )

    @staticmethod
    def sanitize_validation_details(
        validation_error: Exception,
    ) -> tuple[dict[str, str], ...]:
        """Retain only field-level schema metadata; never retain rejected values."""
        if not isinstance(validation_error, ValidationError):
            return ()
        details: list[dict[str, str]] = []
        for error in validation_error.errors(include_input=False, include_url=False):
            error_type = str(error.get("type", "validation_error"))
            if error_type == "missing":
                issue = "missing"
            elif error_type == "extra_forbidden":
                issue = "extra"
            else:
                issue = "invalid"
            path = ".".join(str(part) for part in error.get("loc", ())) or "$"
            details.append({"field_path": path, "error_type": error_type, "issue": issue})
        return tuple(details)

    @staticmethod
    def _prompt_for_json_response(
        system_prompt: str, response_model: type[T]
    ) -> str:
        schema = json.dumps(
            response_model.model_json_schema(), ensure_ascii=False, separators=(",", ":")
        )
        return (
            f"{system_prompt}\n\n"
            "Return only one valid JSON object. Do not use Markdown code fences or "
            "include prose before or after the JSON. The JSON must conform exactly "
            f"to this schema: {schema}"
        )

    @staticmethod
    def _validated_retry_after(value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if normalized.isdigit():
            return str(int(normalized))
        try:
            parsedate_to_datetime(normalized)
        except (TypeError, ValueError, OverflowError):
            return None
        return normalized

    @staticmethod
    def _map_status(
        status_code: int, *, retry_after: str | None = None
    ) -> LLMProviderError:
        if status_code in (401, 403):
            return LLMProviderAuthenticationError()
        if status_code == 429:
            return LLMProviderRateLimitError(retry_after=retry_after)
        if status_code >= 500:
            return LLMProviderUnavailableError()
        return LLMProviderError()

    def _log_failure(self, exception_type: str, provider_status: int | None) -> None:
        logger.error(
            "OpenRouter request failed: exception_type=%s provider_status=%s "
            "selected_model=%s api_key_present=%s",
            exception_type,
            provider_status,
            self._model,
            self._api_key_present,
        )

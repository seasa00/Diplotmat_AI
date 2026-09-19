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
        self._last_response_diagnostics: dict[str, object] = {}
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

    @property
    def last_response_diagnostics(self) -> dict[str, object]:
        """Bounded response metadata, deliberately excluding all response content."""
        return dict(self._last_response_diagnostics)

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        retry_allowed: bool = True,
    ) -> T:
        self._last_retry_count = 0
        self._last_response_diagnostics = {}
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
            data: Any = None
            try:
                data = response.json()
                content = self._response_content(data)
                provider_error = self._provider_error_metadata(data)
                if provider_error is not None:
                    error = LLMProviderError()
                    error.sanitized_diagnostics = self._response_diagnostics(
                        None, content, response.status_code, data, payload,
                        parse_category="provider_error", provider_error=provider_error,
                    )
                    self._last_response_diagnostics = error.sanitized_diagnostics
                    raise error
                if not isinstance(content, str):
                    raise ValueError("OpenRouter response content is not text.")
                if not content.strip():
                    raise ValueError("OpenRouter response content is empty.")
                normalized = self._normalize_json_content(content)
                result = response_model.model_validate_json(normalized)
                self._last_response_diagnostics = self._response_diagnostics(
                    None, content, response.status_code, data, payload,
                    parse_category="valid_structured_output",
                )
                return result
            except LLMProviderError:
                raise
            except (KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
                if attempt == retry_limit:
                    error = InvalidModelResponseError(
                        self._invalid_response_reason(exc),
                        validation_details=self.sanitize_validation_details(exc),
                    )
                    # This deliberately excludes content, prompts, and credentials.
                    error.sanitized_diagnostics = self._response_diagnostics(
                        exc, content, response.status_code, data, payload
                    )
                    self._last_response_diagnostics = error.sanitized_diagnostics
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
    def _response_diagnostics(
        exc: Exception,
        content: Any,
        http_status: int | None,
        response_data: Any,
        request_payload: dict[str, Any],
        *,
        parse_category: str | None = None,
        provider_error: dict[str, str | None] | None = None,
    ) -> dict[str, object]:
        """Return bounded response metadata without retaining model or prompt text."""
        errors = exc.errors() if isinstance(exc, ValidationError) else ()
        error_types = [str(error.get("type", "validation_error")) for error in errors]
        choice = OpenRouterProvider._first_choice(response_data)
        finish_reason = choice.get("finish_reason")
        if parse_category is not None:
            resolved_category = parse_category
        elif isinstance(exc, ValidationError) and "json_invalid" in error_types:
            stripped = content.strip() if isinstance(content, str) else ""
            resolved_category = (
                "truncated_json"
                if OpenRouterProvider._normal_generation_finish(finish_reason)
                and stripped.startswith(("{", "["))
                and OpenRouterProvider._incomplete_json_document(stripped)
                else "non_json_text"
            )
        elif isinstance(exc, ValidationError) and "enum" in error_types:
            resolved_category = "wrong_enum"
        elif isinstance(exc, ValidationError) and "missing" in error_types:
            resolved_category = "missing_fields"
        elif isinstance(exc, KeyError):
            resolved_category = "response_content_missing"
        elif isinstance(exc, IndexError):
            resolved_category = "response_choices_missing"
        elif isinstance(exc, TypeError):
            resolved_category = "response_content_non_text"
        elif isinstance(exc, ValueError):
            message = str(exc)
            if "empty" in message:
                resolved_category = "empty_content"
            elif "not text" in message:
                resolved_category = "response_content_non_text"
            else:
                resolved_category = "response_payload_invalid"
        else:
            resolved_category = "schema_validation_failed"
        usage = response_data.get("usage") if isinstance(response_data, dict) else {}
        usage = usage if isinstance(usage, dict) else {}
        response_format = request_payload.get("response_format")
        return {
            "failure_stage": "provider_structured_output",
            "parse_category": resolved_category,
            "http_status": http_status,
            "response_content_type": type(content).__name__ if content is not None else None,
            "response_length": min(len(content), 10_000) if isinstance(content, str) else None,
            "pydantic_error_type": error_types[0] if error_types else None,
            "pydantic_error_count": len(error_types),
            "finish_reason": finish_reason,
            "native_finish_reason": choice.get("native_finish_reason"),
            "provider_error_code": provider_error.get("code") if provider_error else None,
            "provider_error_category": provider_error.get("category") if provider_error else None,
            "requested_max_tokens": request_payload.get("max_tokens"),
            "prompt_token_count": usage.get("prompt_tokens"),
            "completion_token_count": usage.get("completion_tokens"),
            "response_format_type": response_format.get("type") if isinstance(response_format, dict) else None,
            "provider": "openrouter",
            "model": request_payload.get("model"),
        }

    @staticmethod
    def _first_choice(response_data: Any) -> dict[str, Any]:
        if not isinstance(response_data, dict):
            return {}
        choices = response_data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return {}
        return choices[0]

    @classmethod
    def _response_content(cls, response_data: Any) -> Any:
        message = cls._first_choice(response_data).get("message")
        return message.get("content") if isinstance(message, dict) else None

    @classmethod
    def _provider_error_metadata(cls, response_data: Any) -> dict[str, str | None] | None:
        """Classify upstream-shaped payloads without retaining their text fields."""
        if not isinstance(response_data, dict):
            return {"code": None, "category": "malformed_response"}
        explicit_error = response_data.get("error")
        metadata = response_data.get("metadata")
        metadata_error = metadata.get("error") if isinstance(metadata, dict) else None
        choice = cls._first_choice(response_data)
        choice_error = choice.get("error") if choice else None
        if choice.get("finish_reason") == "error":
            error = choice_error or explicit_error or metadata_error
            return cls._sanitize_provider_error(error, "finish_reason_error")
        if explicit_error is not None or metadata_error is not None or choice_error is not None:
            return cls._sanitize_provider_error(
                explicit_error or metadata_error or choice_error, "provider_error_payload"
            )
        choices = response_data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return {"code": None, "category": "malformed_choices"}
        return None

    @staticmethod
    def _sanitize_provider_error(error: Any, fallback_category: str) -> dict[str, str | None]:
        if not isinstance(error, dict):
            return {"code": None, "category": fallback_category}
        code = error.get("code") or error.get("type")
        category = error.get("category") or error.get("type") or fallback_category
        return {
            "code": OpenRouterProvider._safe_error_identifier(code),
            "category": OpenRouterProvider._safe_error_identifier(category) or fallback_category,
        }

    @staticmethod
    def _safe_error_identifier(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        normalized = value.strip().lower()
        if not normalized or len(normalized) > 80:
            return None
        return normalized if re.fullmatch(r"[a-z0-9_.-]+", normalized) else None

    @staticmethod
    def _normal_generation_finish(finish_reason: Any) -> bool:
        return finish_reason in (None, "stop", "length")

    @staticmethod
    def _incomplete_json_document(content: str) -> bool:
        """Recognize an unfinished object/array without preserving its content."""
        stack: list[str] = []
        in_string = False
        escaped = False
        for character in content:
            if in_string:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == '"':
                    in_string = False
            elif character == '"':
                in_string = True
            elif character in "{[":
                stack.append(character)
            elif character in "}]" and stack:
                expected = "{" if character == "}" else "["
                if stack[-1] != expected:
                    return False
                stack.pop()
        return in_string or bool(stack)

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

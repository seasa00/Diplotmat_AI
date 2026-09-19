class ApplicationError(Exception):
    code = "APPLICATION_ERROR"
    public_message = "The request could not be completed."
    status_code = 500

    @property
    def response_headers(self) -> dict[str, str]:
        return {}

    @property
    def public_details(self) -> dict[str, object]:
        return {}


class MustIncludeProvenanceError(ApplicationError):
    code = "MUST_INCLUDE_NOT_IN_RAW_RESPONSE"
    public_message = "Each required point must appear in what you want to say."
    status_code = 422

    def __init__(self, missing_items: list[str]) -> None:
        super().__init__()
        self.missing_items = missing_items

    @property
    def public_details(self) -> dict[str, object]:
        return {"missing_items": self.missing_items}


class ConfigurationError(ApplicationError):
    code = "CONFIGURATION_ERROR"
    public_message = "The message service is not configured."


class LLMProviderError(ApplicationError):
    code = "LLM_PROVIDER_ERROR"
    public_message = "The message could not be generated. Please try again."
    status_code = 502


class LLMProviderTimeoutError(LLMProviderError):
    code = "LLM_PROVIDER_TIMEOUT"
    public_message = "The message generation request timed out. Please try again."
    status_code = 504


class LLMProviderAuthenticationError(LLMProviderError):
    code = "LLM_PROVIDER_AUTHENTICATION_ERROR"
    public_message = "The message service could not authenticate with its AI provider."


class LLMProviderRateLimitError(LLMProviderError):
    code = "RATE_LIMITED"
    public_message = "The message service is temporarily rate limited. Please try again."
    status_code = 429

    def __init__(self, *, retry_after: str | None = None) -> None:
        super().__init__()
        self.retry_after = retry_after

    @property
    def response_headers(self) -> dict[str, str]:
        if self.retry_after is None:
            return {}
        return {"Retry-After": self.retry_after}


class LLMProviderUnavailableError(LLMProviderError):
    code = "LLM_PROVIDER_UNAVAILABLE"
    public_message = "The AI provider is temporarily unavailable. Please try again."
    status_code = 503


class InvalidModelResponseError(ApplicationError):
    code = "INVALID_MODEL_RESPONSE"
    public_message = "The AI returned an invalid response."
    status_code = 502

    def __init__(
        self,
        reason: str = "schema_validation_failed",
        *,
        validation_details: tuple[dict[str, str], ...] = (),
    ) -> None:
        super().__init__(reason)
        self.validation_details = validation_details

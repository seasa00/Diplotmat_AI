import os
from dataclasses import dataclass

from backend.app.core.exceptions import ConfigurationError


@dataclass(frozen=True)
class Settings:
    llm_provider: str = "mock"
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 1

    @classmethod
    def from_env(cls) -> "Settings":
        try:
            timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
            retries = int(os.getenv("LLM_MAX_RETRIES", "1"))
        except ValueError as exc:
            raise ConfigurationError("Invalid numeric LLM configuration.") from exc

        if timeout <= 0 or retries < 0:
            raise ConfigurationError("Invalid LLM timeout or retry configuration.")

        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower(),
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY") or None,
            openrouter_base_url=os.getenv(
                "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
            ).rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "gemini-2.5-flash"),
            llm_timeout_seconds=timeout,
            llm_max_retries=min(retries, 1),
        )

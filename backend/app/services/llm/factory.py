from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError
from backend.app.services.llm.base import LLMProvider
from backend.app.services.llm.gemini import GeminiProvider
from backend.app.services.llm.mock import MockLLMProvider
from backend.app.services.llm.openrouter import OpenRouterProvider


def create_llm_provider(settings: Settings | None = None) -> LLMProvider:
    settings = settings or Settings.from_env()
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    if settings.llm_provider == "gemini":
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    if settings.llm_provider == "openrouter":
        return OpenRouterProvider(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    raise ConfigurationError("Unsupported LLM_PROVIDER.")

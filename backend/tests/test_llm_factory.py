import pytest
from unittest.mock import patch

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError
from backend.app.services.llm.factory import create_llm_provider
from backend.app.services.llm.mock import MockLLMProvider


def test_selects_mock_provider() -> None:
    provider = create_llm_provider(Settings(llm_provider="mock"))

    assert isinstance(provider, MockLLMProvider)


def test_selects_gemini_provider_from_settings() -> None:
    with patch(
        "backend.app.services.llm.factory.GeminiProvider", autospec=True
    ) as gemini_provider:
        provider = create_llm_provider(
            Settings(llm_provider="gemini", gemini_api_key="test-key")
        )

    assert provider is gemini_provider.return_value
    gemini_provider.assert_called_once_with(
        api_key="test-key",
        model="gemini-2.5-flash",
        timeout_seconds=30.0,
        max_retries=1,
    )


def test_gemini_requires_api_key() -> None:
    with pytest.raises(ConfigurationError):
        create_llm_provider(Settings(llm_provider="gemini"))


def test_selects_openrouter_provider_from_settings() -> None:
    with patch(
        "backend.app.services.llm.factory.OpenRouterProvider", autospec=True
    ) as openrouter_provider:
        provider = create_llm_provider(
            Settings(
                llm_provider="openrouter",
                openrouter_api_key="test-key",
                openrouter_base_url="https://example.test/api/v1",
                llm_model="openrouter-model",
            )
        )

    assert provider is openrouter_provider.return_value
    openrouter_provider.assert_called_once_with(
        api_key="test-key",
        base_url="https://example.test/api/v1",
        model="openrouter-model",
        timeout_seconds=30.0,
        max_retries=1,
    )


def test_openrouter_requires_api_key() -> None:
    with pytest.raises(ConfigurationError):
        create_llm_provider(Settings(llm_provider="openrouter"))


def test_rejects_unknown_provider() -> None:
    with pytest.raises(ConfigurationError):
        create_llm_provider(Settings(llm_provider="unknown"))


def test_reads_gemini_settings_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "environment-key")
    monkeypatch.setenv("LLM_MODEL", "custom-model")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("LLM_MAX_RETRIES", "1")

    settings = Settings.from_env()

    assert settings.llm_provider == "gemini"
    assert settings.gemini_api_key == "environment-key"
    assert settings.llm_model == "custom-model"
    assert settings.llm_timeout_seconds == 12.5
    assert settings.llm_max_retries == 1


def test_reads_openrouter_settings_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "environment-key")
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://example.test/api/v1/")
    monkeypatch.setenv("LLM_MODEL", "openrouter-model")

    settings = Settings.from_env()

    assert settings.llm_provider == "openrouter"
    assert settings.openrouter_api_key == "environment-key"
    assert settings.openrouter_base_url == "https://example.test/api/v1"
    assert settings.llm_model == "openrouter-model"

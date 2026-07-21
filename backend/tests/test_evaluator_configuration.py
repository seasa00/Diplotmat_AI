from pathlib import Path
from unittest.mock import patch

import pytest

from backend.app.core.config import Settings
from evaluation.evaluate import (
    EvaluationContext,
    build_evaluation_context,
    publish_complete_run,
)


def test_evaluator_and_backend_factory_select_same_model() -> None:
    settings = Settings(
        llm_provider="gemini",
        gemini_api_key="test-key",
        llm_model="configured-model",
    )

    with patch("backend.app.services.llm.factory.GeminiProvider") as provider_class:
        provider_class.return_value.selected_provider = "gemini"
        provider_class.return_value.selected_model = "configured-model"
        context = build_evaluation_context(settings)

    assert context.settings is settings
    assert context.provider is provider_class.return_value
    provider_class.assert_called_once_with(
        api_key="test-key",
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def test_evaluator_aborts_when_provider_model_differs_from_backend_config() -> None:
    settings = Settings(
        llm_provider="gemini",
        gemini_api_key="test-key",
        llm_model="backend-model",
    )

    with patch("evaluation.evaluate.create_llm_provider") as factory:
        factory.return_value.selected_provider = "gemini"
        factory.return_value.selected_model = "wrong-model"
        with pytest.raises(RuntimeError, match="selected model"):
            build_evaluation_context(settings)


def test_evaluator_accepts_openrouter_selected_model() -> None:
    settings = Settings(
        llm_provider="openrouter",
        openrouter_api_key="test-key",
        llm_model="openrouter-model",
    )

    with patch("evaluation.evaluate.create_llm_provider") as factory:
        factory.return_value.selected_provider = "openrouter"
        factory.return_value.selected_model = "openrouter-model"
        context = build_evaluation_context(settings)

    assert context.provider is factory.return_value


def test_incomplete_run_does_not_overwrite_baseline_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results_path = tmp_path / "baseline-results.json"
    report_path = tmp_path / "baseline-report.md"
    results_path.write_text("existing results", encoding="utf-8")
    report_path.write_text("existing report", encoding="utf-8")
    monkeypatch.setattr("evaluation.evaluate.RESULTS", results_path)
    monkeypatch.setattr("evaluation.evaluate.REPORT", report_path)
    provider = type(
        "ProviderSelection",
        (),
        {"selected_provider": "gemini", "selected_model": "backend-model"},
    )()
    context = EvaluationContext(
        settings=Settings(llm_provider="gemini", llm_model="backend-model"),
        provider=provider,
    )

    with pytest.raises(RuntimeError, match="baseline artifacts were not changed"):
        publish_complete_run(
            [{"id": "case", "evaluation_status": "not_evaluated"}], context
        )

    assert results_path.read_text(encoding="utf-8") == "existing results"
    assert report_path.read_text(encoding="utf-8") == "existing report"

from evaluation.openrouter_value import (
    BUDGET_USD,
    ModelInfo,
    aggregate,
    request_payload,
    select_candidates,
    worst_case_cost,
)
from backend.app.models.responses import GenerateResponse


def metadata(model_id: str, prompt: str = "0.0000001", completion: str = "0.0000004") -> dict:
    return {
        "id": model_id,
        "pricing": {"prompt": prompt, "completion": completion},
        "supported_parameters": ["structured_outputs", "response_format"],
        "architecture": {"output_modalities": ["text"]},
        "reasoning": {"mandatory": False},
    }


def test_candidate_selection_requires_current_endpoint_and_structured_text() -> None:
    models = [metadata("google/gemini-2.5-flash-lite"), metadata("anthropic/claude-haiku-4.5")]
    models[1]["architecture"]["output_modalities"] = ["image"]

    selected = select_candidates(models, {"google/gemini-2.5-flash-lite", "anthropic/claude-haiku-4.5"})

    assert [item.model_id for item in selected] == ["google/gemini-2.5-flash-lite"]


def test_payload_uses_strict_schema_and_bounded_output_without_reasoning() -> None:
    payload = request_payload("model/id", "system", "synthetic", GenerateResponse.model_json_schema(), schema_name="generate_response")

    assert payload["provider"] == {"require_parameters": True}
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert payload["response_format"]["json_schema"]["schema"] == GenerateResponse.model_json_schema()
    assert payload["max_tokens"] == 1200
    assert "reasoning" not in payload


def test_worst_case_projection_enforces_budget_scale() -> None:
    candidates = [ModelInfo("cheap/model", 0.0000001, 0.0000004, True, True, "low_cost")]
    evaluator = ModelInfo("judge/model", 0.0000001, 0.0000004, True, True, "judge")

    assert worst_case_cost(candidates, evaluator) < BUDGET_USD


def test_model_with_fewer_than_two_valid_results_is_not_eligible_for_first() -> None:
    model = ModelInfo("model/id", 0.0, 0.0, True, True, "experimental")
    results = aggregate([model], [], {})

    assert results[0]["valid_generations"] == 0
    assert results[0]["score_100"] is None

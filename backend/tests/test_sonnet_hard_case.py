from evaluation.quality_stabilization import FOCUSED_CASE_IDS
from evaluation.sonnet_hard_case import BUDGET_USD, MODEL_ID, decision


def test_sonnet_experiment_changes_only_model_and_budget() -> None:
    assert MODEL_ID == "anthropic/claude-sonnet-4.5"
    assert BUDGET_USD == 0.25
    assert len(FOCUSED_CASE_IDS) == 12


def test_sonnet_decision_requires_all_product_thresholds() -> None:
    rates = {
        "valid_generate_response": 1.0,
        "intent_preservation": 0.90,
        "fact_preservation": 0.95,
        "boundary_preservation": 0.95,
        "no_invented_content": 1.0,
        "no_unsupported_apology": 1.0,
        "no_unsupported_commitment": 1.0,
    }
    checks, recommendation = decision({"metric_pass_rates": rates, "successful_cases": 12})
    assert all(checks.values())
    assert "Recommend model routing" in recommendation

    rates["fact_preservation"] = 0.90
    checks, recommendation = decision({"metric_pass_rates": rates, "successful_cases": 12})
    assert checks["facts_at_least_95"] is False
    assert "architecture change" in recommendation

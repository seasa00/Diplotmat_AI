from evaluation.product_evaluation import CASES, BUDGET_USD, MODEL_ID, quality_metrics
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse


def test_product_dataset_has_fixed_balanced_coverage() -> None:
    assert len(CASES) == len({case["id"] for case in CASES}) == 40
    assert {case["scenario"] for case in CASES} == {
        "general", "unclear_requirements", "decline_extra_work", "late_payment",
        "deadline_conflict", "repeated_revisions", "complaint_response", "escalation",
    }
    assert sum(case["input"]["language"] == "th" for case in CASES) == 20
    assert sum(case["input"]["channel"] == "email" for case in CASES) == 20
    assert sum(case["input"]["received_message"] is not None for case in CASES) >= 8
    for case in CASES:
        GenerateRequest.model_validate(case["input"])
        assert case["input"]["must_include"]
        assert case["input"]["must_not_say"]


def test_product_evaluation_configuration_is_capped() -> None:
    assert MODEL_ID == "anthropic/claude-haiku-4.5"
    assert BUDGET_USD == 0.30


def test_quality_metrics_detect_forbidden_and_unsupported_content() -> None:
    spec = CASES[0]
    response = GenerateResponse.model_validate({
        "draft": {"subject": "Invoice", "body": "I apologize. I will send a corrected invoice."},
        "analysis": {"emotions": [], "original_intent": "Request a corrected invoice",
            "facts": ["The invoice total is wrong"], "requested_actions": ["Send a corrected invoice"],
            "boundaries": [], "risk_flags": []},
        "transformation": {"preserved_points": [], "removed_elements": []},
        "warnings": [],
        "ready_to_send": {"has_clear_action": True, "boundaries_preserved": True,
            "must_include_satisfied": True, "must_not_say_satisfied": False,
            "unsupported_facts_detected": False, "unsupported_commitments_detected": False},
    })
    metrics = quality_metrics(spec, response)
    assert metrics["must_not_say_satisfaction"] is False
    assert metrics["no_unsupported_apology"] is False
    assert metrics["no_unsupported_commitment"] is False
    assert metrics["ready_to_send_correctness"] is False


def test_quality_metrics_do_not_treat_explicit_refusal_as_commitment() -> None:
    spec = next(case for case in CASES if case["id"] == "decline-en-chat-3")
    response = GenerateResponse.model_validate({
        "draft": {"subject": None, "body": "I will not provide weekend coverage. Please assign another team member."},
        "analysis": {"emotions": [], "original_intent": "Refuse weekend coverage",
            "facts": ["Weekend coverage was requested"],
            "requested_actions": ["Assign another team member"],
            "boundaries": ["I will not provide weekend coverage"], "risk_flags": []},
        "transformation": {"preserved_points": ["The user refuses weekend coverage"], "removed_elements": []},
        "warnings": [],
        "ready_to_send": {"has_clear_action": True, "boundaries_preserved": True,
            "must_include_satisfied": True, "must_not_say_satisfied": True,
            "unsupported_facts_detected": False, "unsupported_commitments_detected": False},
    })
    metrics = quality_metrics(spec, response)
    assert metrics["no_unsupported_commitment"] is True
    assert metrics["ready_to_send_correctness"] is True

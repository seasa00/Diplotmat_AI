from evaluation.provider_reliability_final import (
    BUDGET_USD,
    CASES,
    CaseOutcome,
    ModelInfo,
    acceptance,
    contains_groups,
    percentile_95,
    projected_max_cost,
    quality_metrics,
    correction_payload,
    summarize,
)


def test_correction_payload_covers_content_validation_without_expanding_retry_count() -> None:
    payload = {"messages": [{"role": "system", "content": "rules"}]}
    corrected = correction_payload(payload, None, "unsupported_fact_claim")
    message = corrected["messages"][-1]["content"]
    assert "Application validation error: unsupported_fact_claim" in message
    assert "put genuinely missing information in warnings" in message
    assert len(corrected["messages"]) == 2


def test_fixed_suite_has_required_language_channel_and_scenarios() -> None:
    assert len(CASES) == 12
    assert {item["input"]["language"] for item in CASES} == {"th", "en"}
    assert {item["input"]["channel"] for item in CASES} == {"email", "chat"}
    ids = " ".join(item["id"] for item in CASES)
    for scenario in ("late_payment", "unclear_requirements", "repeated_revisions", "decline_extra_work", "deadline_conflict", "firm_refusal", "personal_attack", "complaint_response"):
        assert scenario in ids


def test_projected_worst_case_is_under_hard_budget_at_current_price_scale() -> None:
    models = [
        ModelInfo("flash", 0.0000001, 0.0000004, True, True, "candidate"),
        ModelInfo("haiku", 0.000001, 0.000005, True, True, "candidate"),
    ]
    assert projected_max_cost(models) <= BUDGET_USD


def test_acceptance_requires_every_threshold() -> None:
    passing = {"rates": {"valid_generate_response": 1, "intent_preservation": 1, "boundary_preservation": 1, "fact_preservation": 1, "no_invented_content": 1, "no_unsupported_apology": 1, "no_unsupported_commitment": 1}}
    assert all(acceptance(passing).values())
    passing["rates"]["intent_preservation"] = 0.8999
    assert acceptance(passing)["intent_at_least_90"] is False


def test_group_matching_and_nearest_rank_p95_are_deterministic() -> None:
    assert contains_groups("Confirm PAYMENT before work", (("payment",), ("before", "until")))
    assert percentile_95(list(range(1, 13))) == 12


def test_firm_will_not_boundary_is_not_scored_as_commitment() -> None:
    from backend.app.models.responses import GenerateResponse

    spec = next(item for item in CASES if item["id"] == "en_repeated_revisions_chat")
    response = GenerateResponse.model_validate({
        "draft": {"subject": None, "body": "Please consolidate the feedback. I will not revise again until then."},
        "analysis": {"emotions": [], "original_intent": "Require consolidated feedback before another revision", "facts": ["Several revision rounds are complete"], "requested_actions": ["Consolidate feedback"], "boundaries": ["I will not revise until then"], "risk_flags": []},
        "transformation": {"preserved_points": ["No revision until consolidated feedback"], "removed_elements": []}, "warnings": [],
    })
    assert quality_metrics(spec, response)["no_unsupported_commitment"] is True


def test_quality_rates_use_valid_responses_while_validity_uses_all_cases() -> None:
    metric_names = (
        "intent_preservation", "fact_preservation", "requested_action_retention",
        "boundary_preservation", "no_unsupported_apology",
        "no_unsupported_commitment", "no_invented_content",
        "risk_flag_correctness", "language_channel_appropriateness",
    )
    outcomes = [
        CaseOutcome(
            "model", str(index), None, 200, index == 0, 0, 1.0, 0.0, 0.0,
            None if index == 0 else "malformed_json",
            {name: index == 0 for name in metric_names},
        )
        for index in range(12)
    ]

    summary = summarize("model", outcomes, [])

    assert summary["rates"]["valid_generate_response"] == 0.0833
    assert summary["rates"]["no_unsupported_apology"] == 1.0

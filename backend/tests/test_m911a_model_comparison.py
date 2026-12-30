import asyncio
import json
import random
from decimal import Decimal

import httpx
import pytest

from backend.app.services.direct_rewrite_experiment import (
    SYSTEM_PROMPT,
    StructuredDraft,
    build_user_prompt,
)
from evaluation.m911a_model_comparison import (
    BASELINE_MODEL,
    BUDGET_USD,
    ENDPOINTS,
    GPT_MODEL,
    MAX_OUTPUT_TOKENS,
    MAX_REQUESTS,
    OpenAIStrictDraft,
    budget_report,
    build_review,
    load_cases,
    main,
    prepare_requests,
)


def test_cli_replays_partial_fixture_and_persists_raw_results(tmp_path, monkeypatch) -> None:
    fixture = tmp_path / "http-responses.json"
    output = tmp_path / "preparation"
    content = '{"draft":'
    fixture.write_text(json.dumps([{
        "case": "requirements-soft",
        "model": next(iter(ENDPOINTS)),
        "http_status": 200,
        "payload": {"choices": [{"message": {"content": content}}]},
        "seconds": 1.25,
    }]), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["prepare", str(output), "--responses", str(fixture)])
    main()
    raw = json.loads((output / "raw-replay-results.json").read_text(encoding="utf-8"))
    assert len(raw) == 1
    assert raw[0]["raw_candidates"] == [content]
    assert raw[0]["status"] == "rejected"
    assert raw[0]["seconds"] == 1.25
    review = json.loads((output / "blinded-review.json").read_text(encoding="utf-8"))
    assert not review["ready_for_editorial_review"]


def test_pilot_plan_and_full_comparison_reuse(tmp_path, monkeypatch) -> None:
    pilot, full, reused = (tmp_path / name for name in ("pilot", "full", "reused"))

    def run(output, *args):
        monkeypatch.setattr("sys.argv", ["prepare", str(output), *args])
        main()

    def artifact(output, name):
        return json.loads((output / f"{name}.json").read_text(encoding="utf-8"))

    run(pilot, "--pilot")
    run(full)
    pilot_plan = artifact(pilot, "request-plan")
    full_plan = artifact(full, "request-plan")
    selected = {"requirements-balanced", "hours", "invoice", "customer", "english"}
    assert len(pilot_plan) == 10
    assert {row["case"] for row in pilot_plan} == selected
    assert pilot_plan == [row for row in full_plan if row["case"] in selected]
    budget = artifact(pilot, "budget")
    assert Decimal(budget["batch_token_cost_ceiling_usd"]) == Decimal("2.42225120")
    assert budget["maximum_budget_safe_request_count"] == 0
    assert budget["hard_budget_preflight"] == "blocked_endpoint_prompt_ceiling_exceeds_budget"
    assert not budget["live_execution_authorized"]

    fixtures = tmp_path / "recorded-pilot.json"
    fixtures.write_text(json.dumps([
        {
            "case": row["case"], "model": row["body"]["model"], "http_status": 200,
            "payload": {"choices": [{"message": {"content": '{"draft":'}}]},
            "seconds": 1.25,
        }
        for row in pilot_plan
    ]), encoding="utf-8")
    run(reused, "--responses", str(fixtures))
    assert artifact(reused, "request-plan") == [row for row in full_plan if row["case"] not in selected]
    raw = artifact(reused, "raw-replay-results")
    assert len(raw) == 10
    assert all(row["status"] == "rejected" and row["seconds"] == 1.25 for row in raw)
    reused_budget = artifact(reused, "budget")
    assert reused_budget["max_requests"] == 44
    assert reused_budget["reused_response_count"] == 10
    assert reused_budget["pending_request_count"] == 34
    assert reused_budget["batch_token_cost_ceiling_usd"] == artifact(full, "budget")["batch_token_cost_ceiling_usd"]
    assert reused_budget["maximum_budget_safe_request_count"] == 0


def test_request_plan_reuses_m9102_prompts_schema_and_settings() -> None:
    cases, baseline = load_cases()
    plan, results = asyncio.run(prepare_requests(cases, 120))
    assert results == []
    assert len(plan) == MAX_REQUESTS == 44
    assert [(row["body"]["model"], row["case"]) for row in plan] == [
        (model, row["case"]) for model in ENDPOINTS for row in baseline
    ]
    inputs = {name: request for name, request, _ in cases}
    for row in plan:
        assert row["timeout_seconds"] == 120
        body = row["body"]
        route = ENDPOINTS[body["model"]]
        assert body["messages"] == [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(inputs[row["case"]])},
        ]
        assert body["response_format"] == {
            "type": "json_schema",
            "json_schema": {
                "name": "generate_response", "strict": True,
                "schema": (
                    OpenAIStrictDraft if body["model"] == GPT_MODEL else StructuredDraft
                ).model_json_schema(),
            },
        }
        assert body["provider"] == {
            "require_parameters": True, "only": [route.provider], "allow_fallbacks": False,
            "max_price": {
                "prompt": float(route.prompt_per_million),
                "completion": float(route.completion_per_million),
                "request": 0,
            },
        }
        assert body["max_tokens"] == MAX_OUTPUT_TOKENS == 512
        expected_fields = {"messages", "model", "response_format", "provider", "max_tokens"}
        if body["model"].startswith("qwen/"):
            assert body["reasoning"] == {"enabled": False}
            expected_fields.add("reasoning")
        assert body.keys() == expected_fields


def test_captures_raw_rejected_malformed_and_error_choices_with_no_retry() -> None:
    cases, baseline = load_cases()
    accepted = ' {"draft":{"subject":null,"body":"ผมแก้ไปแล้ว 4 รอบครับ ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปที่ชัดเจน"}} '
    rejected = '{"draft":{"subject":"การแก้ไข","body":"ผมแก้ไปแล้ว 5 รอบครับ ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปที่ชัดเจน"}}'
    malformed = '{"draft":'
    usage = {"prompt_tokens": 900, "completion_tokens": 49, "cost": 0.00011}
    requests = []

    def fixture(case, body):
        requests.append((case, body["model"]))
        contents = {
            "requirements-soft": [accepted],
            "requirements-balanced": [rejected, malformed],
            "requirements-firm": [malformed],
        }.get(case, [None])
        return httpx.Response(503 if case == "workload" else 200, json={
            "choices": [{"message": {"content": raw}} for raw in contents],
            "usage": usage,
        })

    plan, results = asyncio.run(prepare_requests(cases, 120, fixture=fixture))
    assert len(results) == len(plan) == len(set(requests)) == 44
    assert [row["raw_candidates"] for row in results[:4]] == [
        [accepted], [rejected, malformed], [malformed], [None],
    ]
    assert [row["status"] for row in results[:4]] == [
        "accepted", "rejected", "rejected", "provider_error",
    ]
    assert results[1]["reason"] == "direct_numeric_mismatch"
    assert results[2]["reason"] == "malformed_json"
    assert results[3]["http_status"] == 503
    assert all(row["calls"] == 1 and row["usage"] == usage and row["seconds"] >= 0 for row in results)

    review, key = build_review(baseline, results, random.Random(30))
    assert review["ready_for_editorial_review"]
    case = "requirements-balanced"
    label = next(label for label, row in key[case].items() if row["model"] == requests[0][1])
    assert review["cases"][case]["options"][label]["drafts"] == [json.loads(rejected)["draft"]]


def test_gpt_required_nullable_subject_preserves_channel_validation() -> None:
    cases, _ = load_cases()
    first_chat, first_email = cases[:2]
    valid_body = "ผมแก้ไปแล้ว 4 รอบครับ ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปที่ชัดเจน"
    schema = OpenAIStrictDraft.model_json_schema()["$defs"]["RequiredNullableDraft"]
    assert set(schema["required"]) == {"subject", "body"}
    assert schema["properties"]["subject"] == {
        "anyOf": [{"minLength": 1, "type": "string"}, {"type": "null"}], "title": "Subject",
    }
    for subject, expected in [
        ({}, ["schema_validation_failed", "schema_validation_failed"]),
        ({"subject": None}, [None, "direct_channel_contract"]),
        ({"subject": "การแก้ไข"}, ["direct_channel_contract", None]),
    ]:
        content = json.dumps({"draft": {"body": valid_body, **subject}})

        def fixture(case, body):
            if body["model"] == GPT_MODEL and case in {first_chat[0], first_email[0]}:
                return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

        _, results = asyncio.run(prepare_requests(cases, 120, fixture=fixture))
        assert [row.get("reason") for row in results] == expected
        assert [row["status"] for row in results] == [
            "accepted" if reason is None else "rejected" for reason in expected
        ]
        assert all(row["raw_candidates"] == [content] for row in results)


def test_incompatible_schema_stops_before_gpt_fixture(monkeypatch) -> None:
    cases, _ = load_cases()
    monkeypatch.setattr(OpenAIStrictDraft, "model_json_schema", StructuredDraft.model_json_schema)

    def fixture(_case, _body):
        pytest.fail("An incompatible schema must stop preflight before mock dispatch.")

    with pytest.raises(RuntimeError, match="strict schema compatibility"):
        asyncio.run(prepare_requests(cases, 120, fixture=fixture))


def test_blinding_and_budget_preflight() -> None:
    _, baseline = load_cases()
    review, key = build_review(baseline, [], random.Random(13))
    assert not review["ready_for_editorial_review"]
    rendered = json.dumps(review)
    assert not any(model in rendered for model in (BASELINE_MODEL, *ENDPOINTS))
    assert not any(field in rendered for field in ('"status"', '"usage"', '"seconds"', '"reason"'))
    assert len(key) == 22
    assert len({tuple(row["model"] for row in mapping.values()) for mapping in key.values()}) > 1
    assert len(review["style_pass"]) == 3
    for case, options in key.items():
        assert set(options) == {"A", "B", "C"}
        baseline_label = next(label for label, row in options.items() if row["model"] == BASELINE_MODEL)
        assert options[baseline_label]["status"] == next(row["status"] for row in baseline if row["case"] == case)
        assert review["cases"][case]["options"][baseline_label]["drafts"]

    pairings = review["style_pass"]
    for group in pairings:
        models = set()
        for track in group:
            refs = track["draft_refs"]
            assert set(refs) == {"soft", "balanced", "firm"}
            track_models = {key[ref["case"]][ref["option"]]["model"] for ref in refs.values()}
            assert len(track_models) == 1
            models.update(track_models)
        assert models == {BASELINE_MODEL, *ENDPOINTS}

    cases, _ = load_cases()
    plan, _ = asyncio.run(prepare_requests(cases, 120))
    budget = budget_report(baseline, plan)
    assert Decimal(budget["cap_usd"]) == BUDGET_USD
    assert Decimal(budget["total_estimate_usd"]) == Decimal("0.011938410")
    assert Decimal(budget["estimate_using_baseline_input_and_full_output_cap_usd"]) == Decimal("0.03051795")
    assert Decimal(budget["batch_token_cost_ceiling_usd"]) == Decimal("10.65790528")
    assert budget["hard_budget_preflight"] == "blocked_endpoint_prompt_ceiling_exceeds_budget"
    assert not budget["live_execution_authorized"]

    plan[0]["body"]["provider"]["max_price"]["prompt"] *= 2
    with pytest.raises(RuntimeError, match="pinned prices and completion cap"):
        budget_report(baseline, plan)
    plan[0]["body"]["provider"] = ENDPOINTS[plan[0]["body"]["model"]].routing()
    del plan[0]["body"]["max_tokens"]
    with pytest.raises(RuntimeError, match="pinned prices and completion cap"):
        budget_report(baseline, plan)

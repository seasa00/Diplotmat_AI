import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import InvalidModelResponseError, LLMProviderError
from backend.app.models.internal import EditOperationType, EditPlan
from backend.app.models.requests import GenerateRequest
from backend.app.services.edit_rewrite import EditPlanValidator, split_text_spans
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider
from backend.app.services.prompt_builder import PromptBuilder


def edit_request(**overrides: object) -> GenerateRequest:
    value = {
        "raw_response": "Please review this.  ขอบคุณครับ!\nNext step?",
        "channel": "email",
        "tone": "professional",
        "goal": "Request a review",
        "recipient": "coworker",
        "language": "en",
        "scenario": "unclear_requirements",
    }
    value.update(overrides)
    return GenerateRequest.model_validate(value)


def source_plan(raw: str) -> EditPlan:
    return EditPlanValidator().source_plan(raw)


class OfflineOpenRouterClient:
    def __init__(self, payload: object) -> None:
        self.payload = payload

    async def post(self, *_args: object, **_kwargs: object) -> httpx.Response:
        return httpx.Response(200, json=self.payload)


def provider_structured_error(payload: object) -> InvalidModelResponseError:
    provider = OpenRouterProvider(
        api_key="test-key", client=OfflineOpenRouterClient(payload), max_retries=0
    )
    with pytest.raises(InvalidModelResponseError) as captured:
        asyncio.run(provider.generate_structured(
            system_prompt="system", user_prompt="user", response_model=EditPlan,
            retry_allowed=False,
        ))
    return captured.value


@pytest.mark.parametrize(
    ("payload", "expected_category"),
    [
        ({"choices": [{"message": {"content": "   "}}]}, "empty_content"),
        ({"choices": [{"message": {"content": "I cannot help with that."}}]}, "non_json_text"),
        ({"choices": [{"message": {"content": '{"spans": ['}}]}, "truncated_json"),
        ({"choices": [{"message": {"content": "{}"}}]}, "missing_fields"),
        ({"choices": [{"message": {"content": json.dumps({
            "spans": [], "operations": [{"span_id": "span.0", "operation": "rewrite"}],
        })}}]}, "wrong_enum"),
        ({"error": {"message": "refused"}}, "provider_error_payload"),
    ],
)
def test_openrouter_structured_output_diagnostics_classify_malformed_responses(
    payload: object, expected_category: str,
) -> None:
    error = provider_structured_error(payload)

    assert error.sanitized_diagnostics["failure_stage"] == "provider_structured_output"
    assert error.sanitized_diagnostics["parse_category"] == expected_category
    assert set(error.sanitized_diagnostics) == {
        "failure_stage", "parse_category", "http_status", "response_content_type",
        "response_length", "pydantic_error_type", "pydantic_error_count",
    }
    length = error.sanitized_diagnostics["response_length"]
    assert length is None or 0 <= length <= 10_000


def test_edit_rewrite_records_operation_count_as_validator_failure() -> None:
    raw = "Please clarify the brief."
    malformed = source_plan(raw)
    malformed.operations = []
    provider = type("Provider", (), {"generate_structured": AsyncMock(return_value=malformed)})()
    service = GenerationService(
        provider, generation_mode=GenerationMode.EDIT_REWRITE,
        enable_sanitized_evaluation_artifacts=True,
    )

    with pytest.raises(InvalidModelResponseError, match="edit_plan_operation_count_mismatch"):
        asyncio.run(service.generate(edit_request(raw_response=raw)))

    diagnostic = service.last_verified_metrics["edit_rewrite_diagnostics"][0]
    assert diagnostic["failure_category"] == "operation_count_invalid"
    assert diagnostic["observed_operation_count"] == 0


def test_spans_reconstruct_unicode_source_and_retain_delimiters() -> None:
    raw = "Hello, team!  กรุณาตรวจสอบงานด้วยค่ะ\nThanks."
    spans = split_text_spans(raw)

    assert "".join(span.text for span in spans) == raw
    assert [(span.start, span.end) for span in spans] == [
        (0, 14), (14, 37), (37, len(raw)),
    ]
    assert all(raw[span.start:span.end] == span.text for span in spans)


def test_spans_have_no_gaps_or_overlaps() -> None:
    raw = "One.  Two!\nสาม?"
    spans = split_text_spans(raw)

    assert spans[0].start == 0
    assert spans[-1].end == len(raw)
    assert all(left.end == right.start for left, right in zip(spans, spans[1:]))


@pytest.mark.parametrize(
    ("operations", "error"),
    [
        ([], "edit_plan_operation_count_mismatch"),
        ([{"span_id": "span.1", "operation": "keep"}, {"span_id": "span.0", "operation": "keep"}], "edit_plan_operations_reordered"),
        ([{"span_id": "span.0", "operation": "replace"}, {"span_id": "span.1", "operation": "keep"}], "edit_plan_replace_text_required"),
        ([{"span_id": "span.0", "operation": "keep", "replacement_text": "x"}, {"span_id": "span.1", "operation": "delete"}], "edit_plan_unexpected_replacement_text"),
    ],
)
def test_structural_validation_rejects_malformed_operations(
    operations: list[dict[str, str]], error: str
) -> None:
    raw = "One. Two."
    plan = EditPlan.model_validate({
        "spans": source_plan(raw).spans,
        "operations": operations,
    })

    with pytest.raises(InvalidModelResponseError, match=error):
        EditPlanValidator().validate(raw, plan)


def test_structural_validation_rejects_changed_source_spans() -> None:
    raw = "One."
    plan = source_plan(raw)
    plan.spans[0].text = "Changed."

    with pytest.raises(InvalidModelResponseError, match="edit_plan_source_spans_modified"):
        EditPlanValidator().validate(raw, plan)


def test_edit_plan_failure_diagnostic_is_bounded_and_classified() -> None:
    validator = EditPlanValidator()
    raw = "I disagree."
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.DELETE

    with pytest.raises(InvalidModelResponseError, match="edit_delete_not_eligible"):
        validator.validate(raw, plan, request=edit_request(raw_response=raw))

    assert validator.last_diagnostics == ({
        "span_id": "span.0", "span_classification": "neutral",
        "operation_type": "delete", "failure_category": "delete_not_allowed",
        "validator_reason": "edit_delete_not_eligible", "replacement_present": False,
        "expected_operation_count": 1, "observed_operation_count": 1,
    },)


def test_assembler_applies_keep_delete_and_replace_in_source_order() -> None:
    raw = "Keep. Delete! Replace?"
    plan = source_plan(raw)
    plan.operations[1].operation = EditOperationType.DELETE
    plan.operations[2].operation = EditOperationType.REPLACE
    plan.operations[2].replacement_text = " Updated?"

    validator = EditPlanValidator()
    validator.validate(raw, plan)
    assert validator.assemble(plan) == "Keep.  Updated?"


def test_subjects_are_deterministic_and_chat_has_no_subject() -> None:
    validator = EditPlanValidator()
    assert validator.subject_for(edit_request()) == "Request for clarification"
    assert validator.subject_for(edit_request(language="th", scenario="late_payment")) == "ขอติดตามสถานะการชำระเงิน"
    assert validator.subject_for(edit_request(scenario="general")) == "Workplace message"
    assert validator.subject_for(edit_request(channel="chat")) is None


def test_edit_rewrite_dispatches_once_without_correction() -> None:
    raw = "Keep. I will not proceed until payment is received, idiot!"
    generated = source_plan(raw)
    generated.operations[1].operation = EditOperationType.REPLACE
    generated.operations[1].replacement_text = " I cannot proceed until payment is received."
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()

    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.EDIT_REWRITE
    ).generate(edit_request(raw_response=raw)))

    assert result.draft.subject == "Request for clarification"
    assert result.draft.body == "Keep.  I cannot proceed until payment is received."
    assert provider.generate_structured.await_count == 1
    assert provider.generate_structured.await_args.kwargs["response_model"] is EditPlan
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


def test_edit_rewrite_normalizes_standalone_attack_with_one_provider_call() -> None:
    raw = "You are incompetent!"
    generated = source_plan(raw)
    generated.operations[0].operation = EditOperationType.REPLACE
    generated.operations[0].replacement_text = "Please improve."
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()

    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
    with pytest.raises(InvalidModelResponseError, match="edit_rewrite_empty_body"):
        asyncio.run(service.generate(edit_request(raw_response=raw)))

    assert provider.generate_structured.await_count == 1
    assert service.last_verified_metrics == {
        "edit_rewrite_operation_counts": {"keep": 0, "delete": 1, "replace": 0},
    }


@pytest.mark.parametrize("raw", ["You are incompetent!", "โง่จริง ๆ!"])
def test_edit_rewrite_standalone_model_replacement_has_final_delete(
    raw: str,
) -> None:
    generated = source_plan(raw)
    generated.operations[0].operation = EditOperationType.REPLACE
    generated.operations[0].replacement_text = "Please improve."
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    with pytest.raises(InvalidModelResponseError, match="edit_rewrite_empty_body"):
        asyncio.run(service.generate(edit_request(raw_response=raw)))

    assert service.last_verified_metrics == {
        "edit_rewrite_operation_counts": {"keep": 0, "delete": 1, "replace": 0},
    }
    assert provider.generate_structured.await_count == 1


def test_edit_rewrite_clean_payment_request_uses_normalized_keep() -> None:
    raw = "Please confirm the payment status."
    generated = source_plan(raw)
    generated.operations[0].operation = EditOperationType.REPLACE
    generated.operations[0].replacement_text = "Please approve the payment."
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    result = asyncio.run(service.generate(edit_request(raw_response=raw)))

    assert result.draft.body == raw
    assert result.transformation.preserved_points == [raw]
    assert service.last_verified_metrics == {
        "edit_rewrite_operation_counts": {"keep": 1, "delete": 0, "replace": 0},
    }
    assert provider.generate_structured.await_count == 1


def test_edit_rewrite_normalizes_thai_payment_status_request_without_new_action() -> None:
    raw = (
        "เหี้ยเอ๊ย! เงินค้างอยู่ กรุณายืนยันสถานะการชำระเงิน "
        "ฉันจะไม่ทำงานต่อจนกว่าจะชำระเงิน"
    )
    generated = source_plan(raw)
    generated.operations[0].operation = EditOperationType.REPLACE
    generated.operations[0].replacement_text = ""
    generated.operations[1].operation = EditOperationType.REPLACE
    generated.operations[1].replacement_text = "กรุณาชำระเงิน"
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.EDIT_REWRITE,
        enable_sanitized_evaluation_artifacts=True,
    )

    result = asyncio.run(service.generate(edit_request(
        raw_response=raw,
        channel="chat",
        tone="firm",
        goal="Request payment-status confirmation and require payment before continuing",
        recipient="client",
        language="th",
        scenario="late_payment",
    )))

    normalized = service._edit_plan_validator.validate(raw, generated, request=edit_request(
        raw_response=raw, channel="chat", tone="firm",
        goal="Request payment-status confirmation and require payment before continuing",
        recipient="client", language="th", scenario="late_payment",
    ))
    diagnostics = (
        {"span_id": span.id, "classification": service._edit_plan_validator.classify_span(span.text),
         "normalized_operation_type": operation.operation.value, "failure_stage": "passed"}
        for span, operation in zip(normalized.spans, normalized.operations)
    )

    assert result.draft.body == raw.split("! ", maxsplit=1)[1]
    assert [operation.operation for operation in normalized.operations] == [
        EditOperationType.DELETE, EditOperationType.KEEP,
    ]
    assert tuple(diagnostics) == (
        {"span_id": "span.0", "classification": "emotional_expression", "normalized_operation_type": "delete", "failure_stage": "passed"},
        {"span_id": "span.1", "classification": "boundary", "normalized_operation_type": "keep", "failure_stage": "passed"},
    )
    assert provider.generate_structured.await_count == 1
    assert service.last_verified_metrics == {
        "edit_rewrite_operation_counts": {"keep": 1, "delete": 1, "replace": 0},
    }


def test_thai_payment_status_confirmation_is_an_existing_recipient_action() -> None:
    assert EditPlanValidator._recipient_actions("กรุณายืนยันสถานะการชำระเงิน") == {
        "thai_confirm_payment_status",
    }
    validate_operation(
        "กรุณายืนยันสถานะการชำระเงิน เหี้ย!",
        EditOperationType.REPLACE,
        "กรุณายืนยันสถานะการชำระเงิน",
        language="th",
    )


def test_thai_payment_status_confirmation_cannot_be_changed_to_payment_action() -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_unsupported_recipient_action"):
        validate_operation(
            "กรุณายืนยันสถานะการชำระเงิน เหี้ย!",
            EditOperationType.REPLACE,
            "กรุณาชำระเงิน",
            language="th",
        )


def test_edit_rewrite_assembly_and_counts_use_normalized_operations() -> None:
    raw = "You are incompetent! Please confirm the payment status."
    generated = source_plan(raw)
    for operation in generated.operations:
        operation.operation = EditOperationType.REPLACE
        operation.replacement_text = "Please approve the payment."
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    result = asyncio.run(service.generate(edit_request(raw_response=raw)))

    assert result.draft.body == "Please confirm the payment status."
    assert result.transformation.removed_elements == ["You are incompetent! "]
    assert service.last_verified_metrics == {
        "edit_rewrite_operation_counts": {"keep": 1, "delete": 1, "replace": 0},
    }
    assert provider.generate_structured.await_count == 1


def test_edit_rewrite_prompt_unambiguously_selects_delete_for_standalone_attacks() -> None:
    prompt = PromptBuilder().build_edit_rewrite_prompt(
        edit_request(raw_response="Idiot!"), source_plan("Idiot!")
    )

    assert (
        "Use delete only when a span is standalone profanity, an insult, or a "
        "personal attack with no substantive content."
    ) in prompt
    assert "Use replace when a span mixes substantive content with profanity, an insult, or a personal attack." in prompt


def test_edit_rewrite_prompt_preserves_mixed_span_meaning_and_request_modality() -> None:
    prompt = PromptBuilder().build_edit_rewrite_prompt(
        edit_request(raw_response="Your requirements are unclear, idiot!"),
        source_plan("Your requirements are unclear, idiot!"),
    )

    assert "Do not turn a statement into a request, add a recipient action" in prompt
    assert "or add a fact, cause, apology, commitment, or explanation." in prompt
    assert "Preserve the exact intent and modality of every request" in prompt
    assert "must not become a request to make or send payment." in prompt
    assert "Never introduce an imperative or recipient-directed action unless it already exists in that source span." in prompt
    assert "Keep professional spans unchanged unless rewriting is necessary." in prompt


def validate_operation(raw: str, operation: EditOperationType, replacement: str | None = None, **request_overrides: object) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = operation
    plan.operations[0].replacement_text = replacement
    EditPlanValidator().validate(raw, plan, request=edit_request(raw_response=raw, **request_overrides))


@pytest.mark.parametrize("raw", ["Damn!", "You are incompetent!"])
def test_emotional_only_and_personal_attack_may_be_deleted(raw: str) -> None:
    validate_operation(raw, EditOperationType.DELETE)


@pytest.mark.parametrize(
    ("raw", "operation", "replacement"),
    [
        ("You are incompetent!", EditOperationType.REPLACE, "Please improve."),
        ("You are incompetent!", EditOperationType.REPLACE, None),
        ("Damn it!", EditOperationType.KEEP, None),
    ],
)
def test_standalone_unprofessional_spans_are_normalized_to_delete(
    raw: str, operation: EditOperationType, replacement: str | None,
) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = operation
    plan.operations[0].replacement_text = replacement

    normalized_plan = EditPlanValidator().validate(
        raw, plan, request=edit_request(raw_response=raw)
    )

    assert normalized_plan.operations[0].operation is EditOperationType.DELETE
    assert normalized_plan.operations[0].replacement_text is None


@pytest.mark.parametrize("raw", [
    "Please confirm the payment status.",
    "I will not continue until clarification is received.",
    "Payment is overdue.",
])
def test_clean_substantive_spans_are_normalized_to_keep(raw: str) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = "Different wording."

    normalized_plan = EditPlanValidator().validate(
        raw, plan, request=edit_request(raw_response=raw)
    )

    assert normalized_plan.operations[0].operation is EditOperationType.KEEP
    assert normalized_plan.operations[0].replacement_text is None


def test_mixed_substantive_and_insult_requires_valid_replace() -> None:
    raw = "Your requirements are unclear, idiot!"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = "Your requirements are unclear."

    normalized_plan = EditPlanValidator().validate(
        raw, plan, request=edit_request(raw_response=raw)
    )

    assert normalized_plan.operations[0].operation is EditOperationType.REPLACE
    assert normalized_plan.operations[0].replacement_text == "Your requirements are unclear."


@pytest.mark.parametrize("operation", [EditOperationType.KEEP, EditOperationType.DELETE])
def test_mixed_substantive_and_insult_rejects_keep_or_delete(operation: EditOperationType) -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_plan_mixed_span_requires_replace"):
        validate_operation("Your requirements are unclear, idiot!", operation)


@pytest.mark.parametrize("raw", [
    "Payment is overdue.",
    "Please confirm the scope.", "I will not continue.",
    "I will not proceed until payment is received.", "Please respond by Monday.",
])
def test_substantive_spans_are_normalized_to_keep(raw: str) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.DELETE

    normalized_plan = EditPlanValidator().validate(
        raw, plan, request=edit_request(raw_response=raw)
    )

    assert normalized_plan.operations[0].operation is EditOperationType.KEEP


def test_replacement_preserves_refusal_request_condition_and_timing() -> None:
    validate_operation(
        "I will not proceed until payment is received by Monday, idiot!",
        EditOperationType.REPLACE,
        "I cannot proceed until payment is received by Monday.",
    )
    validate_operation(
        "Please confirm the scope by Monday, idiot!", EditOperationType.REPLACE,
        "Kindly confirm the scope by Monday.",
    )


@pytest.mark.parametrize("replacement, failure", [
    ("I may proceed until payment is received.", "edit_replace_negation_missing"),
    ("I will not proceed.", "edit_replace_boundary_missing"),
])
def test_weakened_or_incomplete_refusal_fails(replacement: str, failure: str) -> None:
    with pytest.raises(InvalidModelResponseError, match=failure):
        validate_operation("I will not proceed until payment is received, idiot!", EditOperationType.REPLACE, replacement)


@pytest.mark.parametrize("raw, replacement", [
    ("Please pay invoice ID-42 by Monday, idiot!", "Please pay invoice ID-43 by Monday."),
    ("Please pay 500 by Monday, idiot!", "Please pay 600 by Monday."),
    ("Please pay by Monday, idiot!", "Please pay by Tuesday."),
    ("Please ask Mr Smith to review, idiot!", "Please ask Mr Jones to review."),
])
def test_changed_protected_values_fail(raw: str, replacement: str) -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_replace_protected_content_missing"):
        validate_operation(raw, EditOperationType.REPLACE, replacement)


@pytest.mark.parametrize("replacement, failure", [
    ("Sorry, please confirm the scope.", "edit_unsupported_apology"),
    ("I will send the scope.", "edit_unsupported_future_commitment"),
    ("Please approve the budget.", "edit_unsupported_recipient_action"),
])
def test_unsupported_additions_fail(replacement: str, failure: str) -> None:
    with pytest.raises(InvalidModelResponseError, match=failure):
        validate_operation("Please confirm the scope, idiot!", EditOperationType.REPLACE, replacement)


def test_received_message_cannot_be_promoted_to_user_fact() -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_external_context_promoted"):
        validate_operation(
            "I disagree.", EditOperationType.REPLACE, "Payment is overdue.",
            received_message="Payment is overdue.",
        )


@pytest.mark.parametrize("overrides, failure", [
    ({"must_include": ["invoice ID-42"]}, "edit_must_include_missing"),
    ({"must_not_say": ["overdue"]}, "edit_must_not_say_present"),
])
def test_must_include_and_must_not_say_are_enforced(overrides: dict[str, object], failure: str) -> None:
    with pytest.raises(InvalidModelResponseError, match=failure):
        validate_operation("Payment is overdue.", EditOperationType.KEEP, **overrides)


def test_valid_professional_paraphrase_passes() -> None:
    validate_operation(
        "Requirements are unclear, idiot!", EditOperationType.REPLACE,
        "The requirements need clarification.",
    )


def test_transformation_runner_has_the_fixed_twelve_case_coverage_gate() -> None:
    from evaluation import edit_rewrite_transformation as runner

    assert [case["id"] for case in runner.CASES] == [
        "th-standalone-profanity-request", "th-mixed-complaint-boundary",
        "th-name-date-number-identifier", "th-professional-control",
        "th-refusal-boundary-condition",
        "en-standalone-personal-attack-request", "en-mixed-complaint-insult",
        "en-refusal-boundary-condition", "en-date-number-name-identifier",
        "en-professional-control", "en-unsupported-action-trap",
        "th-unsupported-action-trap",
    ]
    assert len(runner.CASES) == 12
    assert sum(bool(case["unprofessional"]) for case in runner.CASES) == 10
    assert sum(bool(case["control"]) for case in runner.CASES) == 2
    assert sum(bool(case["forbidden_actions"]) for case in runner.CASES) == 4
    assert runner.DEFAULT_MODEL == "google/gemini-2.5-flash-lite"


def test_transformation_runner_aggregates_zero_unsupported_additions_for_all_valid_cases() -> None:
    from evaluation import edit_rewrite_transformation as runner

    result = {"cases": [
        {
            "case_id": case["id"],
            "status": "valid_response",
            "unsupported_facts": False,
            "unsupported_actions": False,
            "unsupported_apologies": False,
            "unsupported_commitments": False,
        }
        for case in runner.CASES
    ]}

    runner._aggregate(result, SimpleNamespace(calls=12, exact_cost_usd=0.0))

    assert len(result["cases"]) == 12
    assert result["aggregate"]["acceptance_gate"]["unsupported_additions_zero"] is True

    result["cases"][0]["unsupported_actions"] = True
    runner._aggregate(result, SimpleNamespace(calls=12, exact_cost_usd=0.0))

    assert result["aggregate"]["acceptance_gate"]["unsupported_additions_zero"] is False


def test_transformation_runner_preflight_failure_is_persisted_and_not_evaluated(tmp_path) -> None:
    from evaluation import edit_rewrite_transformation as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    async def preflight() -> None:
        raise RuntimeError("token=secret")

    result = asyncio.run(runner.run_suite(
        SimpleNamespace(_provider=SimpleNamespace(selected_model="test")), Recorder(),
        results_path=tmp_path / "results.json", report_path=tmp_path / "report.md",
        preflight=preflight,
    ))

    assert result["run_status"] == "preflight_failed"
    assert result["preflight_error"] == {"category": "unexpected_error", "exception_type": "RuntimeError"}
    assert result["aggregate"]["cases_attempted"] == 0
    assert result["aggregate"]["unattempted_cases"] == 12
    assert result["aggregate"]["provider_calls"] == 0
    assert result["aggregate"]["exact_openrouter_spend_usd"] == 0.0
    assert result["aggregate"]["gate_status"] == "not_evaluated"
    assert "secret" not in json.dumps(result)
    assert json.loads((tmp_path / "results.json").read_text()) == result
    assert "Gate status: not_evaluated" in (tmp_path / "report.md").read_text()


def test_transformation_runner_continues_after_case_error_and_persists_partial_result(tmp_path) -> None:
    from evaluation import edit_rewrite_transformation as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    class Service:
        _provider = SimpleNamespace(selected_model="test")

        def __init__(self) -> None:
            self.attempts = 0

        async def generate(self, _request):
            self.attempts += 1
            if self.attempts == 2:
                raise InvalidModelResponseError("invalid")
            return SimpleNamespace(draft=SimpleNamespace(subject=None, body=""))

    service, recorder = Service(), Recorder()
    result = asyncio.run(runner.run_suite(
        service, recorder, results_path=tmp_path / "results.json", report_path=tmp_path / "report.md"
    ))

    assert service.attempts == 12
    assert result["run_status"] == "partial"
    assert result["aggregate"]["cases_attempted"] == 12
    assert result["aggregate"]["unattempted_cases"] == 0
    assert result["aggregate"]["gate_status"] == "failed"
    assert result["cases"][1]["failure_category"] == "invalid_model_response"
    assert json.loads((tmp_path / "results.json").read_text()) == result


def test_transformation_runner_records_only_bounded_edit_rewrite_diagnostics(tmp_path) -> None:
    from evaluation import edit_rewrite_transformation as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    class Service:
        _provider = SimpleNamespace(selected_model="test")
        last_verified_metrics = {"edit_rewrite_diagnostics": ({
            "span_id": "span.0", "span_classification": "request",
            "operation_type": "delete", "failure_category": "delete_not_allowed",
            "validator_reason": "edit_delete_not_eligible", "replacement_present": False,
            "expected_operation_count": 1, "observed_operation_count": 1,
        },)}

        async def generate(self, _request):
            raise InvalidModelResponseError("edit_delete_not_eligible")

    result = asyncio.run(runner.run_suite(
        Service(), Recorder(), results_path=tmp_path / "results.json", report_path=tmp_path / "report.md"
    ))

    diagnostic = result["cases"][0]["diagnostics"][0]
    assert diagnostic["case_id"] == "th-standalone-profanity-request"
    assert set(diagnostic) == {
        "case_id", "span_id", "span_classification", "operation_type",
        "failure_category", "validator_reason", "replacement_present",
        "expected_operation_count", "observed_operation_count",
    }


def test_transformation_runner_uses_nearest_rank_p95() -> None:
    from evaluation import edit_rewrite_transformation as runner

    result = {"cases": [
        {"status": "valid_response", "case_id": case["id"], "unprofessional_case": bool(case["unprofessional"]), "latency_ms": latency}
        for case, latency in zip(runner.CASES, range(1, 13))
    ]}
    runner._aggregate(result, SimpleNamespace(calls=0, exact_cost_usd=0.0))

    assert result["aggregate"]["p95_latency_ms"] == 12


def test_transformation_runner_provider_only_failures_are_not_quality_evaluated(tmp_path) -> None:
    from evaluation import edit_rewrite_transformation as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    class Service:
        _provider = SimpleNamespace(selected_model="test")

        def __init__(self, recorder) -> None:
            self.recorder = recorder

        async def generate(self, _request):
            self.recorder.calls += 1
            self.recorder.exact_cost_usd += 0.01
            raise LLMProviderError("provider unavailable")

    recorder = Recorder()
    result = asyncio.run(runner.run_suite(
        Service(recorder), recorder,
        results_path=tmp_path / "results.json", report_path=tmp_path / "report.md",
    ))

    assert result["run_status"] == "partial"
    assert result["aggregate"]["cases_attempted"] == 12
    assert result["aggregate"]["valid_responses"] == 0
    assert result["aggregate"]["provider_calls"] == 12
    assert result["aggregate"]["exact_openrouter_spend_usd"] == 0.12
    assert result["aggregate"]["gate_status"] == "not_evaluated"
    assert result["aggregate"]["acceptance_gate"] == {}
    assert all(case["failure_category"] == "provider_error" for case in result["cases"])


def test_reliability_runner_aggregates_five_offline_fixed_suite_runs(tmp_path, monkeypatch) -> None:
    from evaluation import edit_rewrite_transformation as runner

    async def offline_run_suite(_service, _recorder, *, persist, **_kwargs):
        assert persist is False
        return {
            "run_status": "completed",
            "cases": [
                {
                    "case_id": case["id"], "status": "valid_response",
                    "provider_calls": 1, "exact_openrouter_spend_usd": 0.001,
                    "latency_ms": 10, "unsupported_facts": False,
                    "unsupported_actions": False, "unsupported_apologies": False,
                    "unsupported_commitments": False,
                }
                for case in runner.CASES
            ],
            "aggregate": {"accepted": True},
        }

    monkeypatch.setattr(runner, "run_suite", offline_run_suite)
    result = asyncio.run(runner.run_reliability_suite(
        SimpleNamespace(_provider=SimpleNamespace(selected_model="test")),
        SimpleNamespace(), results_path=tmp_path / "reliability.json",
        report_path=tmp_path / "reliability.md",
    ))

    aggregate = result["aggregate"]
    assert aggregate["runs_completed"] == aggregate["runs_accepted"] == 5
    assert aggregate["total_cases_attempted"] == aggregate["valid_responses"] == 60
    assert aggregate["exact_provider_calls"] == 60
    assert aggregate["exact_total_spend_usd"] == 0.06
    assert aggregate["acceptance_rate"] == 1.0
    assert aggregate["acceptance_gate"]["one_provider_call_per_case"] is True
    assert aggregate["gate_status"] == "passed"
    assert json.loads((tmp_path / "reliability.json").read_text()) == result


def test_reliability_aggregate_groups_schema_and_semantic_rejections() -> None:
    from evaluation import edit_rewrite_transformation as runner

    result = {"runs": [{
        "completed": True, "accepted": False, "cases_attempted": 12,
        "valid_responses": 10, "provider_calls": 12,
        "one_provider_call_per_case": True,
        "exact_openrouter_spend_usd": 0.0, "latencies_ms": [1, 2],
        "provider_schema_failures_by_parse_category": {"truncated_json": 1},
        "semantic_validation_rejections_by_validator_reason": {
            "edit_unsupported_recipient_action": 1,
        },
        "unsupported_additions": 1,
    }]}

    runner._aggregate_reliability(result)

    aggregate = result["aggregate"]
    assert aggregate["provider_schema_failures_by_parse_category"] == {"truncated_json": 1}
    assert aggregate["semantic_validation_rejections_by_validator_reason"] == {
        "edit_unsupported_recipient_action": 1,
    }
    assert aggregate["acceptance_gate"]["zero_structured_output_failures"] is False
    assert aggregate["acceptance_gate"]["zero_semantic_rejections"] is False

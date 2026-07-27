import asyncio
from unittest.mock import AsyncMock

import pytest

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import EditOperationType, EditPlan
from backend.app.models.requests import GenerateRequest
from backend.app.services.edit_rewrite import EditPlanValidator, split_text_spans
from backend.app.services.generation_service import GenerationService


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
    raw = "Keep. I will not proceed until payment is received."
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


def validate_operation(raw: str, operation: EditOperationType, replacement: str | None = None, **request_overrides: object) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = operation
    plan.operations[0].replacement_text = replacement
    EditPlanValidator().validate(raw, plan, request=edit_request(raw_response=raw, **request_overrides))


@pytest.mark.parametrize("raw", ["Damn!", "You are incompetent!"])
def test_emotional_only_and_personal_attack_may_be_deleted(raw: str) -> None:
    validate_operation(raw, EditOperationType.DELETE)


@pytest.mark.parametrize("raw", [
    "Your requirements are unclear, idiot!", "Payment is overdue.",
    "Please confirm the scope.", "I will not continue.",
    "I will not proceed until payment is received.", "Please respond by Monday.",
])
def test_substantive_spans_cannot_be_deleted(raw: str) -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_delete_not_eligible"):
        validate_operation(raw, EditOperationType.DELETE)


def test_replacement_preserves_refusal_request_condition_and_timing() -> None:
    validate_operation(
        "I will not proceed until payment is received by Monday.",
        EditOperationType.REPLACE,
        "I cannot proceed until payment is received by Monday.",
    )
    validate_operation(
        "Please confirm the scope by Monday.", EditOperationType.REPLACE,
        "Kindly confirm the scope by Monday.",
    )


@pytest.mark.parametrize("replacement, failure", [
    ("I may proceed until payment is received.", "edit_replace_negation_missing"),
    ("I will not proceed.", "edit_replace_boundary_missing"),
])
def test_weakened_or_incomplete_refusal_fails(replacement: str, failure: str) -> None:
    with pytest.raises(InvalidModelResponseError, match=failure):
        validate_operation("I will not proceed until payment is received.", EditOperationType.REPLACE, replacement)


@pytest.mark.parametrize("raw, replacement", [
    ("Please pay invoice ID-42 by Monday.", "Please pay invoice ID-43 by Monday."),
    ("Please pay 500 by Monday.", "Please pay 600 by Monday."),
    ("Please pay by Monday.", "Please pay by Tuesday."),
    ("Please ask Mr Smith to review.", "Please ask Mr Jones to review."),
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
        validate_operation("Please confirm the scope.", EditOperationType.REPLACE, replacement)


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
        "Requirements are unclear.", EditOperationType.REPLACE,
        "The requirements need clarification.",
    )

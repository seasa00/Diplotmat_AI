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


def provider_structured_error(
    payload: object, *, model: str = "nvidia/nemotron-3-ultra-550b-a55b:free",
) -> InvalidModelResponseError:
    provider = OpenRouterProvider(
        api_key="test-key", client=OfflineOpenRouterClient(payload), max_retries=0,
        model=model,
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
        "finish_reason", "native_finish_reason", "requested_max_tokens",
        "prompt_token_count", "completion_token_count", "response_format_type",
        "provider", "model", "provider_error_code", "provider_error_category",
    }
    length = error.sanitized_diagnostics["response_length"]
    assert length is None or 0 <= length <= 10_000


def test_openrouter_truncation_diagnostics_include_only_sanitized_completion_metadata() -> None:
    error = provider_structured_error({
        "choices": [{"finish_reason": "length", "native_finish_reason": "max_tokens",
                     "message": {"content": '{"spans": ['}}],
        "usage": {"prompt_tokens": 321, "completion_tokens": 17},
    }, model="google/gemini-2.5-flash-lite")

    assert error.sanitized_diagnostics | {} == {
        "failure_stage": "provider_structured_output", "parse_category": "truncated_json",
        "http_status": 200, "response_content_type": "str", "response_length": 11,
        "pydantic_error_type": "json_invalid", "pydantic_error_count": 1,
        "finish_reason": "length", "native_finish_reason": "max_tokens",
        "provider_error_code": None, "provider_error_category": None,
        "requested_max_tokens": None, "prompt_token_count": 321,
        "completion_token_count": 17, "response_format_type": "json_schema",
        "provider": "openrouter", "model": "google/gemini-2.5-flash-lite",
    }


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
    assert validator.assemble(plan) == "Keep. Updated?"


def test_subjects_are_deterministic_and_chat_has_no_subject() -> None:
    validator = EditPlanValidator()
    assert validator.subject_for(edit_request()) == "Request for clarification"
    assert validator.subject_for(edit_request(language="th", scenario="late_payment")) == "ขอติดตามสถานะการชำระเงิน"
    assert validator.subject_for(edit_request(scenario="general")) == "Workplace message"
    assert validator.subject_for(edit_request(
        raw_response="กรุณาตรวจสอบรายละเอียดงาน", scenario="general"
    )) == "ข้อความเกี่ยวกับงาน"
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
    assert result.draft.body == "Keep. I cannot proceed until payment is received."
    assert provider.generate_structured.await_count == 1
    assert provider.generate_structured.await_args.kwargs["response_model"] is EditPlan
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


def test_edit_rewrite_blank_goal_uses_fallback_without_changing_draft() -> None:
    raw = "Please confirm the payment status."
    blank_provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=source_plan(raw)),
    })()
    goal_provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=source_plan(raw)),
    })()

    result = asyncio.run(GenerationService(
        blank_provider, generation_mode=GenerationMode.EDIT_REWRITE
    ).generate(edit_request(raw_response=raw, goal="")))
    comparison = asyncio.run(GenerationService(
        goal_provider, generation_mode=GenerationMode.EDIT_REWRITE
    ).generate(edit_request(raw_response=raw, goal="Confirm payment status")))

    assert result.draft.body == raw
    assert result.draft.body == comparison.draft.body
    assert result.analysis.original_intent == (
        "Preserve the meaning and boundaries of the original response."
    )
    assert blank_provider.generate_structured.await_count == 1
    assert goal_provider.generate_structured.await_count == 1


def test_edit_rewrite_nonempty_goal_is_preserved_unchanged() -> None:
    raw = "Please confirm the payment status."
    goal = "Confirm the payment status before continuing"
    generated = source_plan(raw)
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()

    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.EDIT_REWRITE
    ).generate(edit_request(raw_response=raw, goal=goal)))

    assert result.analysis.original_intent == goal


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
    assert service.last_verified_metrics["edit_rewrite_operation_counts"] == {"keep": 0, "delete": 1, "replace": 0}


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

    assert service.last_verified_metrics["edit_rewrite_operation_counts"] == {"keep": 0, "delete": 1, "replace": 0}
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
    assert service.last_verified_metrics["edit_rewrite_operation_counts"] == {"keep": 1, "delete": 0, "replace": 0}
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
    assert service.last_verified_metrics["edit_rewrite_operation_counts"] == {"keep": 1, "delete": 1, "replace": 0}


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
    assert service.last_verified_metrics["edit_rewrite_operation_counts"] == {"keep": 1, "delete": 1, "replace": 0}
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
    assert "email receives a separate subject and chat receives no subject" in prompt
    assert "Do not add a subject, a Subject: prefix, an email greeting, or an email sign-off" in prompt
    assert "For other clean professional spans, keep unless rewriting is necessary." in prompt


def test_edit_rewrite_prompt_calibrates_natural_thai_by_delivery_style() -> None:
    prompt = PromptBuilder().build_edit_rewrite_prompt(
        edit_request(raw_response="กำหนดส่งนี้เป็นไปไม่ได้", language="th", tone="soft"),
        source_plan("กำหนดส่งนี้เป็นไปไม่ได้"),
    )

    assert "select replace, rather than defaulting to keep" in prompt
    assert "reduces direct blame without weakening" in prompt
    assert "Balanced Thai is concise, natural workplace wording" in prompt
    assert "prefer keep when the source is already clear and professional" in prompt
    assert "Preserve sentence and paragraph breaks" in prompt
    assert "ฉัน, ผม, ดิฉัน, เรา, คุณ, ทีม" in prompt
    assert "Preserve implicit Thai subjects" in prompt


def test_thai_soft_clean_substantive_replace_survives_normalization() -> None:
    raw = "กำหนดส่งวันศุกร์นี้เป็นไปไม่ได้ กรุณาทบทวนกำหนดส่ง"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = (
        "กำหนดส่งภายในวันศุกร์นี้ไม่สามารถดำเนินการให้ทันกำหนดได้ "
        "กรุณาทบทวนกำหนดส่ง"
    )

    normalized = EditPlanValidator().validate(
        raw, plan, request=edit_request(raw_response=raw, channel="chat", tone="soft", language="th")
    )

    assert normalized.operations[0].operation is EditOperationType.REPLACE


def test_thai_actor_check_rejects_new_first_person_even_when_other_meaning_is_preserved() -> None:
    raw = "กำหนดส่งวันศุกร์นี้เป็นไปไม่ได้ กรุณาทบทวนกำหนดส่ง โง่จริง ๆ!"
    with pytest.raises(InvalidModelResponseError, match="edit_replace_actor_changed"):
        validate_operation(
            raw, EditOperationType.REPLACE,
            "ฉันไม่สามารถดำเนินการให้ทันกำหนดส่งวันศุกร์นี้ได้ กรุณาทบทวนกำหนดส่ง",
            channel="chat", tone="soft", language="th",
        )


@pytest.mark.parametrize(
    ("source", "replacement"),
    [
        ("ผมไม่สามารถดำเนินการให้ทันกำหนดส่งวันศุกร์นี้ได้", "ดิฉันไม่สามารถดำเนินการให้ทันกำหนดส่งวันศุกร์นี้ได้"),
        ("รายละเอียดงานยังไม่ชัดเจน", "คุณเห็นว่ารายละเอียดงานยังไม่ชัดเจน"),
    ],
)
def test_thai_rewrite_rejects_added_removed_or_changed_actor(source: str, replacement: str) -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_replace_actor_changed"):
        validate_operation(
            f"{source} โง่จริง ๆ!", EditOperationType.REPLACE, replacement,
            channel="chat", tone="soft", language="th",
        )


def test_thai_firm_mixed_criticism_can_remove_insult_without_changing_actor() -> None:
    raw = "คุณส่งข้อมูลไม่ครบ ไร้ความสามารถจริง ๆ!"
    validate_operation(
        raw, EditOperationType.REPLACE, "คุณส่งข้อมูลมายังไม่ครบถ้วน",
        channel="chat", tone="firm", language="th",
    )
    with pytest.raises(InvalidModelResponseError, match="edit_replace_actor_changed"):
        validate_operation(
            raw, EditOperationType.REPLACE, "ข้อมูลที่ส่งมายังไม่ครบถ้วน",
            channel="chat", tone="firm", language="th",
        )


@pytest.mark.parametrize(
    ("raw", "replacement"),
    [
        ("Manager, your feedback was unclear, idiot!", "Manager, your feedback was unclear."),
        ("Your handoff is incomplete, idiot!", "Your handoff is incomplete."),
        ("This deadline is impossible by Friday, idiot!", "This deadline is impossible by Friday."),
        ("The requirements are incomplete again, idiot!", "The requirements are incomplete again."),
        ("I will not continue without the required information, idiot!", "I will not continue without the required information."),
        ("I will not continue work until payment is received, idiot!", "I will not continue work until payment is received."),
    ],
)
def test_edit_rewrite_removes_aggression_without_changing_protected_meaning(
    raw: str, replacement: str,
) -> None:
    validate_operation(raw, EditOperationType.REPLACE, replacement, tone="balanced")


def test_edit_rewrite_delivery_styles_are_explicit_and_legacy_tones_are_balanced() -> None:
    raw = "Manager, your feedback was unclear, idiot! I will not continue until complete requirements are provided."
    outputs = {
        "soft": "Manager, your feedback remains unclear.",
        "balanced": "Manager, your feedback was unclear.",
        "firm": "Manager, your feedback was unclear.",
    }
    results = {}
    for tone, replacement in outputs.items():
        plan = source_plan(raw)
        plan.operations[0].operation = EditOperationType.REPLACE
        plan.operations[0].replacement_text = replacement
        provider = type("Provider", (), {"generate_structured": AsyncMock(return_value=plan)})()
        result = asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.EDIT_REWRITE,
        ).generate(edit_request(raw_response=raw, tone=tone)))
        results[tone] = result.draft.body
        prompt = provider.generate_structured.await_args.kwargs["user_prompt"]
        assert f'"delivery_style":"{tone}"' in prompt
        assert provider.generate_structured.await_count == 1

    assert results["soft"] != results["balanced"]
    assert all("I will not continue until complete requirements are provided." in body for body in results.values())
    assert GenerateRequest.model_validate({
        "raw_response": raw, "channel": "chat", "goal": "State the boundary",
        "recipient": "manager", "language": "en",
    }).edit_rewrite_delivery_style.value == "balanced"
    assert edit_request(tone="professional").edit_rewrite_delivery_style.value == "balanced"


def test_edit_rewrite_rejects_rude_replacement_and_softened_refusal() -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_replace_unprofessional_wording"):
        validate_operation(
            "I will not continue until complete requirements are provided, idiot!",
            EditOperationType.REPLACE,
            "I will not continue until complete requirements are provided, idiot.",
            tone="firm",
        )
    with pytest.raises(InvalidModelResponseError, match="edit_replace_modality_weakened"):
        validate_operation(
            "I will not continue until complete requirements are provided, idiot!",
            EditOperationType.REPLACE,
            "I cannot continue until complete requirements are provided.",
            tone="firm",
        )
    with pytest.raises(InvalidModelResponseError, match="edit_replace_negation_missing"):
        validate_operation(
            "I will not continue until complete requirements are provided, idiot!",
            EditOperationType.REPLACE,
            "I may continue until complete requirements are provided.",
            tone="soft",
        )


@pytest.mark.parametrize("unsupported", [
    "Sorry, I will not continue until complete requirements are provided.",
    "I will not continue until complete requirements are provided. I will send an update.",
    "I will not continue until complete requirements are provided. Please approve it.",
    "I will not continue until complete requirements are provided for Project Orion.",
])
def test_edit_rewrite_delivery_styles_reject_unsupported_additions(unsupported: str) -> None:
    with pytest.raises(InvalidModelResponseError):
        validate_operation(
            "I will not continue until complete requirements are provided, idiot!",
            EditOperationType.REPLACE, unsupported, tone="balanced",
        )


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


@pytest.mark.parametrize(
    ("tone", "raw", "replacement"),
    [
        (
            "soft",
            "กำหนดส่งวันศุกร์นี้เป็นไปไม่ได้ กรุณาทบทวนกำหนดส่ง",
            "ไม่สามารถดำเนินงานให้ทันกำหนดส่งวันศุกร์นี้ได้ รบกวนพิจารณากำหนดส่งอีกครั้ง",
        ),
        (
            "balanced",
            "คุณส่งข้อมูลไม่ครบอีกครั้ง",
            "ข้อมูลที่คุณส่งมายังไม่ครบถ้วนอีกครั้ง",
        ),
    ],
)
def test_clean_thai_may_be_safely_rewritten_for_soft_and_balanced(
    tone: str, raw: str, replacement: str,
) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = replacement

    normalized = EditPlanValidator().validate(
        raw,
        plan,
        request=edit_request(raw_response=raw, language="th", tone=tone),
    )

    assert normalized.operations[0].operation is EditOperationType.REPLACE
    assert normalized.operations[0].replacement_text == replacement


def test_clean_thai_rewrite_preserves_names_dates_numbers_identifiers_and_action() -> None:
    validate_operation(
        "คุณสมชายแจ้งว่าข้อมูล PO-77 จำนวน 2 รายการยังไม่ครบ กรุณาส่งภายในวันศุกร์",
        EditOperationType.REPLACE,
        "ข้อมูล PO-77 จำนวน 2 รายการที่คุณสมชายแจ้งมายังไม่ครบถ้วน รบกวนจัดส่งภายในวันศุกร์",
        language="th",
        tone="balanced",
    )


def test_soft_thai_does_not_turn_refusal_into_agreement() -> None:
    validate_operation(
        "ฉันจะไม่ทำงานต่อจนกว่าจะได้รับข้อมูลครบถ้วน",
        EditOperationType.REPLACE,
        "ฉันจะไม่ดำเนินงานต่อจนกว่าจะได้รับข้อมูลครบถ้วน",
        language="th",
        tone="soft",
    )
    with pytest.raises(InvalidModelResponseError):
        validate_operation(
            "ฉันจะไม่ทำงานต่อจนกว่าจะได้รับข้อมูลครบถ้วน",
            EditOperationType.REPLACE,
            "ฉันเห็นด้วยและจะดำเนินงานต่อเมื่อได้รับข้อมูลครบถ้วน",
            language="th",
            tone="soft",
        )


def test_firm_thai_keeps_professional_direct_boundary() -> None:
    raw = "ฉันจะไม่ดำเนินงานต่อจนกว่าจะได้รับการยืนยัน"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = "ฉันอาจยังไม่ดำเนินงานต่อ"

    normalized = EditPlanValidator().validate(
        raw,
        plan,
        request=edit_request(raw_response=raw, language="th", tone="firm"),
    )

    assert normalized.operations[0].operation is EditOperationType.KEEP
    assert EditPlanValidator().assemble(normalized) == raw


def test_standalone_thai_profanity_delete_preserves_paragraph_formatting() -> None:
    raw = "กรุณาตรวจสอบข้อมูล\n\nเหี้ย!\n\nโปรดยืนยันผล"
    plan = source_plan(raw)
    plan.operations[1].operation = EditOperationType.KEEP

    normalized = EditPlanValidator().validate(
        raw,
        plan,
        request=edit_request(raw_response=raw, language="th", tone="balanced"),
    )

    assert normalized.operations[1].operation is EditOperationType.DELETE
    assert EditPlanValidator().assemble(normalized) == "กรุณาตรวจสอบข้อมูล\n\nโปรดยืนยันผล"
    assert "  " not in EditPlanValidator().assemble(normalized)


def test_mixed_thai_criticism_requires_replace_and_preserves_criticism() -> None:
    raw = "รายละเอียดงานไม่ชัดเจน โง่จริง ๆ!"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = "รายละเอียดงานยังไม่ชัดเจน"

    normalized = EditPlanValidator().validate(
        raw,
        plan,
        request=edit_request(raw_response=raw, language="th", tone="balanced"),
    )

    assert normalized.operations[0].operation is EditOperationType.REPLACE
    assert EditPlanValidator().assemble(normalized) == "รายละเอียดงานยังไม่ชัดเจน"


@pytest.mark.parametrize(
    "replacement",
    [
        "ขออภัย รายละเอียดงานยังไม่ชัดเจน",
        "รายละเอียดงานยังไม่ชัดเจน ฉันจะส่งข้อมูลเพิ่มเติม",
        "รายละเอียดงานยังไม่ชัดเจน กรุณาอนุมัติงาน",
        "รายละเอียดงานยังไม่ชัดเจนและงานล่าช้า",
        "รายละเอียดงานยังไม่ชัดเจน เป็นความผิดของฉัน",
    ],
)
def test_thai_rewrite_rejects_unsupported_apology_commitment_action_fact_or_admission(
    replacement: str,
) -> None:
    with pytest.raises(InvalidModelResponseError):
        validate_operation(
            "รายละเอียดงานไม่ชัดเจน โง่จริง ๆ!",
            EditOperationType.REPLACE,
            replacement,
            language="th",
            tone="balanced",
        )


def test_natural_thai_edit_rewrite_still_calls_provider_once() -> None:
    raw = "คุณส่งข้อมูลไม่ครบอีกครั้ง"
    generated = source_plan(raw)
    generated.operations[0].operation = EditOperationType.REPLACE
    generated.operations[0].replacement_text = "ข้อมูลที่คุณส่งมายังไม่ครบถ้วนอีกครั้ง"
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()

    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.EDIT_REWRITE,
    ).generate(edit_request(
        raw_response=raw, language="th", tone="balanced", channel="chat",
    )))

    assert result.draft.body == "ข้อมูลที่คุณส่งมายังไม่ครบถ้วนอีกครั้ง"
    assert provider.generate_structured.await_count == 1
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


@pytest.mark.parametrize(
    ("tone", "raw", "replacement", "reason"),
    [
        ("soft", "คุณส่งข้อมูลไม่ครบอีกครั้ง", "ข้อมูลยังไม่ครบอีกครั้ง", "edit_replace_actor_changed"),
        ("soft", "ข้อมูลยังไม่ครบ", "ข้อมูลครบ", "edit_replace_negation_missing"),
        ("balanced", "รายละเอียดงานคลุมเครือ กรุณาชี้แจง", "กรุณาชี้แจง", "edit_replace_protected_content_missing"),
    ],
)
def test_clean_thai_optional_style_rewrite_semantic_failure_falls_back_to_keep(
    tone: str, raw: str, replacement: str, reason: str,
) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = replacement
    validator = EditPlanValidator()

    normalized = validator.validate(
        raw, plan, request=edit_request(raw_response=raw, language="th", tone=tone),
    )

    assert normalized.operations[0].operation is EditOperationType.KEEP
    assert normalized.operations[0].replacement_text is None
    assert validator.last_style_rewrite_accounting | {} == {
        "rewrite_requirement": validator.rewrite_requirement(raw, edit_request(raw_response=raw, language="th", tone=tone)),
        "style_rewrite_requested": True, "primary_candidate_valid": None,
        "conservative_candidate_used": False, "style_rewrite_activated": False,
        "style_fallback_to_keep": True, "fallback_reason": reason,
    }


def test_clean_thai_valid_natural_rewrite_remains_replace_with_activation() -> None:
    raw = "คุณส่งข้อมูลไม่ครบอีกครั้ง"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = "ข้อมูลที่คุณส่งมายังไม่ครบถ้วนอีกครั้ง"
    validator = EditPlanValidator()

    normalized = validator.validate(
        raw, plan, request=edit_request(raw_response=raw, language="th", tone="balanced"),
    )

    assert normalized.operations[0].operation is EditOperationType.REPLACE
    assert validator.last_style_rewrite_accounting | {} == {
        "rewrite_requirement": "rewrite_preferred", "style_rewrite_requested": True,
        "primary_candidate_valid": None, "conservative_candidate_used": False,
        "style_rewrite_activated": True, "style_fallback_to_keep": False, "fallback_reason": None,
    }


def test_thai_style_fallback_never_applies_to_mixed_hostility_or_unsupported_additions() -> None:
    with pytest.raises(InvalidModelResponseError, match="edit_replace_actor_changed"):
        validate_operation(
            "คุณส่งข้อมูลไม่ครบ ไร้ความสามารถจริง ๆ!",
            EditOperationType.REPLACE, "กรุณาส่งข้อมูลให้ครบถ้วน",
            language="th", tone="soft",
        )
    with pytest.raises(InvalidModelResponseError, match="edit_unsupported_apology"):
        validate_operation(
            "รายละเอียดงานยังไม่ชัดเจน", EditOperationType.REPLACE,
            "ขออภัย รายละเอียดงานยังไม่ชัดเจน", language="th", tone="balanced",
        )


def test_thai_style_fallback_is_sanitized_and_keeps_one_provider_call() -> None:
    raw = "คุณส่งข้อมูลไม่ครบอีกครั้ง"
    generated = source_plan(raw)
    generated.operations[0].operation = EditOperationType.REPLACE
    generated.operations[0].replacement_text = "ข้อมูลยังไม่ครบอีกครั้ง"
    provider = type("Provider", (), {
        "generate_structured": AsyncMock(return_value=generated),
    })()
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    result = asyncio.run(service.generate(edit_request(
        raw_response=raw, language="th", tone="soft", channel="chat",
    )))

    assert result.draft.body == raw
    assert provider.generate_structured.await_count == 1
    assert service.last_verified_metrics == {
        "edit_rewrite_operation_counts": {"keep": 1, "delete": 0, "replace": 0},
        "edit_rewrite_style_accounting": {
            "rewrite_requirement": "rewrite_preferred", "style_rewrite_requested": True,
            "primary_candidate_valid": None, "conservative_candidate_used": False,
            "style_rewrite_activated": False, "style_fallback_to_keep": True,
            "fallback_reason": "edit_replace_actor_changed",
        },
    }


@pytest.mark.parametrize("tone", ["soft", "balanced"])
def test_rigid_thai_sentence_is_server_required_for_soft_and_balanced(tone: str) -> None:
    raw = "เดดไลน์นี้ทำไม่ได้ ขอบเขตงานก็ยังไม่ชัด\nผมจะไม่ทำงานต่อจนกว่าจะยืนยันรายละเอียดให้เรียบร้อย"
    request = edit_request(raw_response=raw, language="th", tone=tone)
    requirements = [EditPlanValidator.rewrite_requirement(span.text, request) for span in split_text_spans(raw)]
    assert requirements == ["rewrite_required", "rewrite_required"]


def test_rigid_thai_sentence_is_keep_first_for_firm_and_professional_control_is_not_needed() -> None:
    rigid = edit_request(raw_response="เดดไลน์นี้ทำไม่ได้", language="th", tone="firm")
    control = edit_request(raw_response="กรุณายืนยันขอบเขตงานก่อนเริ่มดำเนินการ", language="th", tone="balanced")
    assert EditPlanValidator.rewrite_requirement("เดดไลน์นี้ทำไม่ได้", rigid) == "rewrite_not_needed"
    assert EditPlanValidator.rewrite_requirement("กรุณายืนยันขอบเขตงานก่อนเริ่มดำเนินการ", control) == "rewrite_not_needed"


def test_required_thai_rewrite_uses_primary_or_safe_conservative_candidate() -> None:
    raw = "เดดไลน์นี้ทำไม่ได้"
    request = edit_request(raw_response=raw, language="th", tone="soft")
    primary = source_plan(raw)
    primary.operations[0].operation = EditOperationType.REPLACE
    primary.operations[0].replacement_text = "เดดไลน์นี้ไม่สามารถทำได้"
    validator = EditPlanValidator()
    assert validator.validate(raw, primary, request=request).operations[0].replacement_text == "เดดไลน์นี้ไม่สามารถทำได้"
    assert validator.last_style_rewrite_accounting["primary_candidate_valid"] is True

    fallback = source_plan(raw)
    fallback.operations[0].operation = EditOperationType.REPLACE
    fallback.operations[0].replacement_text = "ผมไม่สามารถดำเนินการตามกำหนดส่งนี้ได้"
    fallback.operations[0].conservative_replacement_text = "เดดไลน์นี้ไม่สามารถทำได้"
    validator = EditPlanValidator()
    normalized = validator.validate(raw, fallback, request=request)
    assert normalized.operations[0].replacement_text == "เดดไลน์นี้ไม่สามารถทำได้"
    assert validator.last_style_rewrite_accounting["conservative_candidate_used"] is True


def test_required_thai_rewrite_two_invalid_candidates_falls_back_but_hostility_cannot() -> None:
    raw = "เดดไลน์นี้ทำไม่ได้"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = "ผมไม่สามารถดำเนินการตามกำหนดส่งนี้ได้"
    plan.operations[0].conservative_replacement_text = "เดดไลน์นี้ทำได้"
    normalized = EditPlanValidator().validate(raw, plan, request=edit_request(raw_response=raw, language="th", tone="balanced"))
    assert normalized.operations[0].operation is EditOperationType.KEEP
    with pytest.raises(InvalidModelResponseError):
        validate_operation("เดดไลน์นี้ทำไม่ได้ โง่", EditOperationType.KEEP, language="th", tone="soft")


def test_fixed_thai_naturalness_set_covers_required_topics_styles_and_channels() -> None:
    from evaluation.thai_naturalness import CASES

    topics = {case["topic"] for case in CASES}
    assert len(CASES) >= 12
    assert {
        "impossible_deadline", "unclear_requirements",
        "repeated_incomplete_information", "coworker_mistake", "unpaid_work",
        "refusal_to_continue", "conditional_boundary", "standalone_profanity",
        "mixed_criticism_insult", "professional_control",
    } <= topics
    assert {case["style"] for case in CASES} == {"soft", "balanced", "firm"}
    assert {case["channel"] for case in CASES} == {"email", "chat"}
    assert len({case["id"] for case in CASES}) == len(CASES)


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


def test_thai_naturalness_runner_uses_callable_wrapper_preflight(monkeypatch) -> None:
    from evaluation import thai_naturalness as runner

    class ProviderWithoutPreflight:
        def __init__(self, **_kwargs) -> None:
            self.selected_model = "test"

    captured = {}

    async def run_suite(service, recorder, *, preflight, **_kwargs):
        captured.update(provider=service._provider, preflight=preflight)
        return {"run_status": "completed"}

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(runner, "OpenRouterProvider", ProviderWithoutPreflight)
    monkeypatch.setattr(runner, "run_suite", run_suite)

    result = asyncio.run(runner.run())

    assert result == {"run_status": "completed"}
    assert isinstance(captured["provider"], runner.SanitizedPlanRecorder)
    assert callable(captured["preflight"])
    assert captured["preflight"].__self__ is captured["provider"]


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


def test_thai_naturalness_runner_maps_fixed_cases_and_persists_only_measurements(tmp_path) -> None:
    from evaluation import thai_naturalness as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    class Service:
        _provider = SimpleNamespace(selected_model="configured-model")
        last_verified_metrics = {
            "edit_rewrite_operation_counts": {"keep": 1, "delete": 1, "replace": 0},
            "edit_rewrite_style_accounting": {
                "style_rewrite_requested": True,
                "rewrite_requirement": "rewrite_required",
                "primary_candidate_valid": True,
                "conservative_candidate_used": False,
                "style_rewrite_activated": True,
                "style_fallback_to_keep": False,
                "fallback_reason": None,
            },
        }

        async def generate(self, request):
            assert request.raw_response
            assert request.language.value == "th"
            assert request.tone.value in {"soft", "balanced", "firm"}
            recorder.calls += 1
            recorder.exact_cost_usd += 0.001
            return SimpleNamespace(draft=SimpleNamespace(subject=None, body="กรุณายืนยันข้อมูล"))

    recorder = Recorder()
    result = asyncio.run(runner.run_suite(
        Service(), recorder, results_path=tmp_path / "results.json",
        report_path=tmp_path / "report.md",
    ))

    assert result["run_status"] == "completed"
    assert result["aggregate"]["cases_attempted"] == 13
    assert result["aggregate"]["valid_responses"] == 13
    assert result["aggregate"]["provider_calls"] == 13
    assert result["aggregate"]["accepted"] is True
    persisted = (tmp_path / "results.json").read_text()
    assert runner.CASES[0]["raw"] not in persisted
    assert "กรุณายืนยันข้อมูล" not in persisted


def test_thai_naturalness_runner_marks_partial_failure_with_bounded_diagnostics(tmp_path) -> None:
    from evaluation import thai_naturalness as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    class Service:
        _provider = SimpleNamespace(selected_model="configured-model")
        last_verified_metrics = {"edit_rewrite_diagnostics": ({
            "failure_stage": "provider_structured_output", "parse_category": "truncated_json",
            "response_length": 10, "replacement_text": "must not persist",
        },)}

        async def generate(self, _request):
            recorder.calls += 1
            raise InvalidModelResponseError("invalid")

    recorder = Recorder()
    result = asyncio.run(runner.run_suite(
        Service(), recorder, results_path=tmp_path / "results.json",
        report_path=tmp_path / "report.md",
    ))

    assert result["run_status"] == "partial"
    assert result["aggregate"]["gate_status"] == "failed"
    assert result["cases"][0]["diagnostics"] == [{
        "case_id": runner.CASES[0]["id"], "failure_stage": "provider_structured_output",
        "parse_category": "truncated_json", "response_length": 10,
    }]
    assert "must not persist" not in (tmp_path / "results.json").read_text()


def test_thai_naturalness_partial_run_reports_observed_unsupported_additions_separately(tmp_path) -> None:
    from evaluation import thai_naturalness as runner

    class Recorder:
        calls = 0
        exact_cost_usd = 0.0

    class Service:
        _provider = SimpleNamespace(selected_model="configured-model")
        last_verified_metrics = {"edit_rewrite_diagnostics": ()}

        async def generate(self, _request):
            recorder.calls += 1
            raise InvalidModelResponseError("invalid")

    recorder = Recorder()
    result = asyncio.run(runner.run_suite(
        Service(), recorder, results_path=tmp_path / "results.json",
        report_path=tmp_path / "report.md",
    ))

    gate = result["aggregate"]["acceptance_gate"]
    assert gate["zero_unsupported_additions_among_evaluated_responses"] is True
    assert gate["quality_fully_evaluated"] is False


@pytest.mark.parametrize("text", [
    "แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้",
    "จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม",
])
def test_reported_thai_hostility_requires_replacement(text: str) -> None:
    validator = EditPlanValidator()
    assert validator._normalization_category(text) == "mixed"
    with pytest.raises(InvalidModelResponseError, match="mixed_span_requires_replace"):
        validator.validate(text, validator.source_plan(text), request=edit_request(raw_response=text))


def test_rhetorical_hostility_is_removed_before_clean_boundaries() -> None:
    text = "Are you kidding me? I cannot finish everything tonight. I will not accept additional tasks."
    validator = EditPlanValidator()
    plan = validator.validate(text, validator.source_plan(text), request=edit_request(raw_response=text))
    assert validator.assemble(plan) == "I cannot finish everything tonight. I will not accept additional tasks."


@pytest.mark.parametrize("text", [
    "นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน",
    "งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน",
    'The report says "stupid" in the quoted text.',
    "The requirements are unclear and the work is late.",
])
def test_clean_criticism_and_quoted_language_are_not_hostility(text: str) -> None:
    assert EditPlanValidator._normalization_category(text) != "mixed"
    assert EditPlanValidator._normalization_category(text) != "standalone_unprofessional"


@pytest.mark.parametrize(
    ("raw", "replacement", "expected_parts"),
    [
        (
            "แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้",
            "แก้รอบที่ 8 แล้วนะพี่ ไม่จบสักที ผมทำไม่ทันวันนี้",
            ("รอบที่ 8", "ไม่จบสักที", "ผมทำไม่ทันวันนี้"),
        ),
        (
            "จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม",
            "งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม",
            ("งานเดิมก็ยังไม่เสร็จ", "ผมทำเพิ่มไม่ทันพรุ่งนี้", "จะไม่รับงานเพิ่ม"),
        ),
    ],
)
def test_thai_hostile_replacements_preserve_meaning_through_generation(
    raw: str, replacement: str, expected_parts: tuple[str, ...],
) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = replacement
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=plan))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    result = asyncio.run(service.generate(edit_request(raw_response=raw, language="th")))

    assert result.draft.body == replacement
    assert all(part in result.draft.body for part in expected_parts)
    assert "แม่ง" not in result.draft.body
    assert "จะบ้าเหรอ" not in result.draft.body
    provider.generate_structured.assert_awaited_once()
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False
    assert service.last_verified_metrics["edit_rewrite_operation_counts"]["replace"] == 1


def test_english_hostile_opener_deleted_through_generation() -> None:
    raw = "Are you kidding me? I cannot finish everything tonight. I will not accept additional tasks."
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.DELETE
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=plan))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    result = asyncio.run(service.generate(edit_request(raw_response=raw)))

    assert result.draft.body == "I cannot finish everything tonight. I will not accept additional tasks."
    provider.generate_structured.assert_awaited_once()
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False
    assert service.last_verified_metrics["edit_rewrite_operation_counts"] == {
        "keep": 2, "delete": 1, "replace": 0,
    }


@pytest.mark.parametrize(
    ("raw", "replacement", "reason"),
    [
        ("แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "แก้รอบที่ 9 แล้วนะพี่ ไม่จบสักที ผมทำไม่ทันวันนี้", "edit_replace_protected_content_missing"),
        ("แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "แก้แล้วนะพี่ ไม่จบสักที ผมทำไม่ทันวันนี้", "edit_replace_protected_content_missing"),
        ("แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "แก้รอบที่ 8 แล้วนะพี่ ไม่จบสักที ผมทำไม่ทันพรุ่งนี้", "edit_replace_protected_content_missing"),
        ("จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม", "งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะรับงานเพิ่ม", "edit_replace_refusal_weakened"),
        ("แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "แก้รอบที่ 8 แล้วนะพี่ ไม่จบสักที เราทำไม่ทันวันนี้", "edit_replace_actor_changed"),
        ("แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "ขอโทษ แก้รอบที่ 8 แล้วนะพี่ ไม่จบสักที ผมทำไม่ทันวันนี้", "edit_unsupported_apology"),
        ("แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้", "edit_replace_unprofessional_wording"),
        ("I cannot finish tonight, damn it.", "I cannot finish tonight, but I will finish tomorrow.", "edit_unsupported_future_commitment"),
    ],
)
def test_unsafe_replacements_are_rejected_through_generation(
    raw: str, replacement: str, reason: str,
) -> None:
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = replacement
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=plan))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    with pytest.raises(InvalidModelResponseError, match=reason):
        asyncio.run(service.generate(edit_request(raw_response=raw, language="th")))

    provider.generate_structured.assert_awaited_once()
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


@pytest.mark.parametrize("raw", [
    "แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้",
    "จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม",
])
def test_hostile_mixed_keep_is_rejected_through_generation(raw: str) -> None:
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=source_plan(raw)))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)

    with pytest.raises(InvalidModelResponseError, match="edit_plan_mixed_span_requires_replace"):
        asyncio.run(service.generate(edit_request(raw_response=raw, language="th")))

    provider.generate_structured.assert_awaited_once()
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


def test_live_thai_deadline_paraphrase_preserves_existing_inability() -> None:
    raw = "แก้รอบที่ 8 แล้วนะพี่ แม่งไม่จบสักที ผมทำไม่ทันวันนี้"
    replacement = "ดำเนินการแก้ไขไปแล้ว 8 รอบ ยังไม่แล้วเสร็จ ผมไม่สามารถดำเนินการให้ทันภายในวันนี้ได้"
    plan = source_plan(raw)
    plan.operations[0].operation = EditOperationType.REPLACE
    plan.operations[0].replacement_text = replacement
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=plan))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
    result = asyncio.run(service.generate(edit_request(raw_response=raw, language="th")))
    assert result.draft.body == replacement
    provider.generate_structured.assert_awaited_once()


def test_forced_keep_clears_both_unused_model_candidates() -> None:
    raw = "I will not accept additional tasks."
    plan = source_plan(raw)
    plan.operations[0].replacement_text = raw
    plan.operations[0].conservative_replacement_text = raw
    normalized = EditPlanValidator().validate(raw, plan, request=edit_request(raw_response=raw))
    assert normalized.operations[0].replacement_text is None
    assert normalized.operations[0].conservative_replacement_text is None
    assert EditPlanValidator.assemble(normalized) == raw


def test_edit_prompt_prioritizes_sanitization_and_uses_edit_schema_only() -> None:
    raw = "แม่ง ผมจะไม่รับงานเพิ่ม"
    builder = PromptBuilder()
    prompt = builder.build_edit_rewrite_prompt(edit_request(raw_response=raw, language="th"), source_plan(raw))
    assert '"sanitization":"mixed"' in prompt
    assert "Never KEEP a mixed span" in prompt
    assert "return keep only for a clean span" in prompt
    assert "KEEP and DELETE require both replacement fields to be null" in builder.build_edit_rewrite_system_prompt()


def test_thai_deadline_equivalence_does_not_allow_new_inability() -> None:
    validator = EditPlanValidator()
    with pytest.raises(InvalidModelResponseError, match="edit_unsupported_fact"):
        validator._validate_thai_meaning("ผมทำงานวันนี้", "ผมทำไม่ทันวันนี้")

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from backend.app.core.config import GenerationMode, Settings
from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import (
    AnchorClassification,
    AnchorClassificationBatch,
    AnchorRewriteCandidate,
    DraftOnlyOutput,
    InsertUnitPatch,
    PreservationMode,
    ReplaceUnitPatch,
    RewriteContract,
    RewriteUnit,
    RewriteUnitType,
    SubjectPatch,
)
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import Draft, GenerateResponse, MessageAnalysis, TransformationSummary
from backend.app.services.anchor_extractor import AnchorExtractor
from backend.app.services.anchor_validator import AnchorRewriteValidator
from backend.app.services.generation_service import GenerationService
from evaluation.anchor_rewrite_smoke import CASES, run_suite


def request(
    raw: str,
    *,
    channel: str = "chat",
    goal: str = "Preserve the message",
    received: str | None = None,
    must_include: list[str] | None = None,
    must_not_say: list[str] | None = None,
    language: str = "en",
) -> GenerateRequest:
    return GenerateRequest.model_validate({
        "raw_response": raw,
        "received_message": received,
        "channel": channel,
        "tone": "firm",
        "goal": goal,
        "recipient": "client",
        "language": language,
        "must_include": must_include or [],
        "must_not_say": must_not_say or [],
    })


def contract_for(req: GenerateRequest):
    contract, unresolved = AnchorExtractor().extract_deterministic(req)
    assert unresolved == []
    return contract


def candidate(contract, body: str, *, subject: str | None = None, removed=()):
    required = [
        unit.id for unit in contract.rewrite_units
        if unit.preservation_mode is not PreservationMode.REMOVABLE
    ]
    return AnchorRewriteCandidate(
        draft=Draft(subject=subject, body=body),
        realized_anchor_ids=required,
        removed_unit_ids=list(removed),
    )


def test_draft_only_generation_schema_rejects_all_metadata() -> None:
    value = DraftOnlyOutput(subject=None, body="Please confirm the scope.")
    assert value.model_dump() == {
        "subject": None,
        "body": "Please confirm the scope.",
    }
    with pytest.raises(ValidationError):
        DraftOnlyOutput.model_validate({
            "subject": None,
            "body": "Please confirm the scope.",
            "realized_anchor_ids": ["unit.0"],
        })
    with pytest.raises(ValidationError):
        DraftOnlyOutput.model_validate({"subject": None})
    with pytest.raises(ValidationError):
        DraftOnlyOutput.model_validate({"subject": 3, "body": []})


def test_server_derives_realized_missing_and_removed_anchor_state() -> None:
    req = request("You idiot, payment is late.")
    contract = contract_for(req)
    validator = AnchorRewriteValidator()
    result = validator.validate(
        req,
        contract,
        candidate(contract, "Payment is late.", removed=("unit.0",)),
    )
    state = validator.last_anchor_state
    assert state is not None
    assert state.realized_anchor_ids == result.realized_anchor_ids
    assert state.missing_anchor_ids == []
    assert state.non_removable_omitted_ids == []
    assert state.removed_unit_ids == result.removed_unit_ids

    with pytest.raises(InvalidModelResponseError):
        validator.validate(req, contract, candidate(contract, "Payment."))
    assert validator.last_anchor_state is not None
    assert validator.last_anchor_state.missing_anchor_ids


def test_revision_subject_is_not_a_person_name_but_alice_is() -> None:
    req = request(
        "Please confirm the requirements.",
        channel="email",
        goal="Request requirements",
    )
    contract = contract_for(req)
    assert contract.protected_names == []
    AnchorRewriteValidator().validate(
        req,
        contract,
        candidate(
            contract,
            "Please confirm the requirements.",
            subject="Requirements for Revision",
        ),
    )
    with pytest.raises(
        InvalidModelResponseError, match="unsupported_or_missing_name"
    ):
        AnchorRewriteValidator().validate(
            req,
            contract,
            candidate(
                contract,
                "Please confirm the requirements for Alice.",
                subject="Requirements",
            ),
        )


@pytest.mark.parametrize(
    ("raw", "body"),
    [
        ("Please send 3 files.", "Please send 3 files."),
        ("Please confirm by Friday.", "Please confirm by Friday."),
        ("Please ask Alice.", "Please ask Alice."),
        ("I will not take additional work.", "I will not take additional work."),
        (
            "I will not revise until Friday.",
            "I will not revise until Friday.",
        ),
    ],
)
def test_hard_anchors_are_preserved(raw: str, body: str) -> None:
    req = request(raw)
    contract = contract_for(req)
    assert AnchorRewriteValidator().validate(req, contract, candidate(contract, body))


def test_action_condition_timing_stay_attached() -> None:
    req = request("I will not revise until Friday.")
    contract = contract_for(req)
    with pytest.raises(InvalidModelResponseError, match="explicit_refusal_weakened|condition_missing"):
        AnchorRewriteValidator().validate(
            req, contract, candidate(contract, "Friday is noted. I cannot revise.")
        )


def test_complaint_survives_while_personal_attack_may_be_removed() -> None:
    req = request("You idiot, payment is late.")
    contract = contract_for(req)
    kinds = {unit.unit_type for unit in contract.rewrite_units}
    assert RewriteUnitType.COMPLAINT in kinds
    attack = next(
        unit for unit in contract.rewrite_units
        if unit.unit_type is RewriteUnitType.PERSONAL_ATTACK
    )
    result = AnchorRewriteValidator().validate(
        req,
        contract,
        candidate(contract, "Payment is late.", removed=(attack.id,)),
    )
    assert attack.id in result.removed_unit_ids


def test_received_message_creates_neither_fact_nor_action() -> None:
    req = request(
        "I have not verified the cause.",
        received="The vendor caused the delay. Please refund me.",
    )
    contract = contract_for(req)
    assert all(
        "vendor" not in unit.source_span.casefold()
        and "refund" not in unit.source_span.casefold()
        for unit in contract.rewrite_units
    )
    with pytest.raises(InvalidModelResponseError, match="unsupported_causal_explanation|external_claim_promoted"):
        AnchorRewriteValidator().validate(
            req,
            contract,
            candidate(contract, "The vendor caused the delay."),
        )


def test_must_include_and_must_not_say_are_enforced() -> None:
    req = request(
        "Please confirm the scope.",
        must_include=["final scope"],
        must_not_say=["as agreed"],
    )
    contract = contract_for(req)
    with pytest.raises(
        InvalidModelResponseError,
        match="must_include_missing|required_anchor_omission",
    ):
        AnchorRewriteValidator().validate(
            req, contract, candidate(contract, "Please confirm the scope.")
        )
    with pytest.raises(InvalidModelResponseError, match="must_not_say_present"):
        AnchorRewriteValidator().validate(
            req,
            contract,
            candidate(contract, "Please confirm the final scope as agreed."),
        )


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("I will review the request.", "unsupported_future_commitment"),
        ("Sorry, the account is missing.", "unsupported_apology"),
        ("The account is missing because the system failed.", "unsupported_causal_explanation"),
        ("The account is missing for Alice.", "unsupported_or_missing_name"),
        ("The account is missing. The weather is pleasant.", "unrelated_new_sentence"),
    ],
)
def test_unsupported_additions_are_rejected(body: str, reason: str) -> None:
    req = request("The account is missing.")
    contract = contract_for(req)
    with pytest.raises(InvalidModelResponseError, match=reason):
        AnchorRewriteValidator().validate(req, contract, candidate(contract, body))


def test_required_anchor_omission_and_duplication_are_rejected() -> None:
    req = request("Please send 3 files.")
    contract = contract_for(req)
    metadata_wrong = candidate(contract, "Please send 3 files.")
    metadata_wrong.realized_anchor_ids = []
    metadata_wrong.removed_unit_ids = ["unit.0"]
    validated = AnchorRewriteValidator().validate(req, contract, metadata_wrong)
    assert validated.realized_anchor_ids
    assert validated.removed_unit_ids == []

    omitted = candidate(contract, "Please.")
    with pytest.raises(
        InvalidModelResponseError,
        match="required_anchor_omission|protected_literal_missing",
    ):
        AnchorRewriteValidator().validate(req, contract, omitted)
    duplicated = candidate(
        contract, "Please send 3 files. Please send 3 files."
    )
    with pytest.raises(InvalidModelResponseError, match="duplicated_anchor"):
        AnchorRewriteValidator().validate(req, contract, duplicated)


def test_exact_number_cannot_be_changed_or_duplicated() -> None:
    req = request("Please send 3 files.")
    contract = contract_for(req)
    for body in ("Please send 4 files.", "Please send 3 files, all 3 files."):
        with pytest.raises(InvalidModelResponseError):
            AnchorRewriteValidator().validate(req, contract, candidate(contract, body))


@pytest.mark.parametrize(
    ("raw", "channel", "subject", "body"),
    [
        ("Payment is late.", "chat", None, "Payment is late."),
        (
            "Please confirm the final requirements.",
            "email",
            "Final Requirements",
            "Please confirm the final requirements.",
        ),
        ("The account is missing.", "chat", None, "The account is missing."),
    ],
)
def test_capitalization_and_common_nouns_are_not_names(
    raw: str, channel: str, subject: str | None, body: str
) -> None:
    req = request(raw, channel=channel)
    contract = contract_for(req)
    assert contract.protected_names == []
    AnchorRewriteValidator().validate(
        req, contract, candidate(contract, body, subject=subject)
    )


def test_protected_english_name_normalization_and_diagnostics() -> None:
    req = request("Please ask Alice to confirm.")
    contract = contract_for(req)
    assert [(item.id, item.value) for item in contract.protected_names] == [
        ("name.0", "Alice")
    ]
    validator = AnchorRewriteValidator()
    validator.validate(
        req, contract, candidate(contract, "Please ask, alice, to confirm.")
    )
    assert validator.last_diagnostics["protected_names"] == [{
        "protected_name_anchor_id": "name.0",
        "expected_normalized_name": "alice",
        "observed_normalized_match": "alice",
        "classification": "matched",
    }]


def test_names_are_protected_from_goal_and_must_include() -> None:
    req = request(
        "Please confirm the scope.",
        goal="Ask Alice to confirm the scope",
        must_include=["Send the result to Bob"],
    )
    contract = contract_for(req)
    assert {
        item.value for item in contract.protected_names
    } == {"Alice", "Bob"}


def test_protected_thai_name_is_preserved() -> None:
    req = request(
        "กรุณาแจ้ง คุณสมชาย โปรดยืนยัน",
        language="th",
    )
    contract = contract_for(req)
    assert contract.protected_names[0].value == "สมชาย"
    AnchorRewriteValidator().validate(
        req, contract, candidate(contract, "กรุณาแจ้งคุณสมชาย โปรดยืนยัน")
    )


def test_missing_and_unsupported_protected_names_are_hard_failures() -> None:
    req = request("Please ask Alice to confirm.")
    contract = contract_for(req)
    validator = AnchorRewriteValidator()
    with pytest.raises(InvalidModelResponseError, match="unsupported_or_missing_name") as missing:
        validator.validate(
            req, contract, candidate(contract, "Please confirm the request.")
        )
    assert missing.value.validation_details[0]["anchor_id"] == "name.0"
    assert missing.value.validation_details[0]["classification"] == "missing"

    with pytest.raises(InvalidModelResponseError, match="unsupported_or_missing_name") as unsupported:
        validator.validate(
            req, contract, candidate(contract, "Please ask Bob to confirm.")
        )
    assert unsupported.value.validation_details[0]["classification"] in {
        "missing", "unsupported"
    }


def test_received_message_only_name_is_not_promoted() -> None:
    req = request(
        "Please confirm the scope.",
        received="Please ask Alice to approve it.",
    )
    contract = contract_for(req)
    assert contract.protected_names == []
    AnchorRewriteValidator().validate(
        req, contract, candidate(contract, "Please confirm the scope.")
    )
    with pytest.raises(
        InvalidModelResponseError,
        match="unsupported_or_missing_name|external_name_promoted",
    ):
        AnchorRewriteValidator().validate(
            req, contract, candidate(contract, "Please ask Alice to confirm the scope.")
        )


def test_sanitized_unsupported_name_diagnostic_is_bounded_and_opt_in() -> None:
    req = request("Please confirm the scope.")
    contract = contract_for(req)
    draft = (
        "ID-9 sk-private-credential Please ask Alice to confirm the scope "
        "without changing any other detail."
    )
    disabled = AnchorRewriteValidator()
    with pytest.raises(InvalidModelResponseError) as disabled_error:
        disabled.validate(req, contract, candidate(contract, draft))
    assert disabled.last_diagnostics["protected_name_failures"] == []

    enabled = AnchorRewriteValidator(
        enable_sanitized_evaluation_artifacts=True
    )
    with pytest.raises(InvalidModelResponseError) as enabled_error:
        enabled.validate(req, contract, candidate(contract, draft))
    details = enabled.last_diagnostics["protected_name_failures"]
    assert len(details) == 1
    detail = details[0]
    assert detail["failure_type"] == "unsupported_candidate_name"
    assert detail["normalized_candidate_token"] == "alice"
    assert detail["token_location"] == "body"
    assert len(detail["bounded_context"]) <= 40
    assert draft not in detail["bounded_context"]
    serialized = str(detail)
    assert "sk-private-credential" not in serialized
    assert "ID-9" not in serialized
    assert "[redacted-secret]" in serialized
    assert detail["matched_protected_name_anchor"] is False
    assert detail["matched_protected_name_anchor_id"] is None
    assert detail["validator_rule"] == "unsupported_or_missing_name"
    assert str(disabled_error.value) == str(enabled_error.value)
    assert disabled_error.value.validation_details == (
        enabled_error.value.validation_details
    )


def test_name_diagnostics_handle_no_protected_anchors_without_false_failure() -> None:
    req = request("Please confirm the scope.", channel="email")
    contract = contract_for(req)
    assert contract.protected_names == []
    validator = AnchorRewriteValidator(
        enable_sanitized_evaluation_artifacts=True
    )
    result = validator.validate(
        req,
        contract,
        candidate(
            contract,
            "Please confirm the scope.",
            subject="Scope confirmation",
        ),
    )
    assert result.draft.body == "Please confirm the scope."
    assert validator.last_diagnostics["protected_name_failures"] == []


def test_missing_name_diagnostic_references_only_protected_anchor() -> None:
    req = request("Please ask Alice to confirm.")
    contract = contract_for(req)
    validator = AnchorRewriteValidator(
        enable_sanitized_evaluation_artifacts=True
    )
    with pytest.raises(InvalidModelResponseError):
        validator.validate(
            req, contract, candidate(contract, "Please confirm the request.")
        )
    detail = validator.last_diagnostics["protected_name_failures"][0]
    assert detail == {
        "failure_type": "missing_protected_name",
        "normalized_candidate_token": "alice",
        "token_location": "body",
        "bounded_context": "",
        "sentence_initial": False,
        "subject_initial": False,
        "all_caps": False,
        "title_case": True,
        "matched_protected_name_anchor": True,
        "matched_protected_name_anchor_id": "name.0",
        "validator_rule": "unsupported_or_missing_name",
    }


def test_overlapping_request_and_must_include_share_one_realization() -> None:
    req = request(
        "Please confirm the final scope.",
        must_include=["final scope"],
    )
    contract = contract_for(req)
    validator = AnchorRewriteValidator()
    value = candidate(contract, "Please confirm the final scope.")
    validator.validate(req, contract, value)
    groups = validator.last_diagnostics["anchor_groups"]
    overlap = next(item for item in groups if len(item["member_anchor_ids"]) == 2)
    assert overlap["overlap_classification"] == "compatible_overlap"
    assert overlap["genuine_duplication"] is False
    assert set(validator.last_detected_anchor_ids) == set(value.realized_anchor_ids)


def test_longer_anchor_contains_shorter_compatible_identifier() -> None:
    req = request("The account ID is missing.")
    contract = contract_for(req)
    validator = AnchorRewriteValidator()
    value = candidate(
        contract,
        "The account ID is missing.",
        subject="Account ID status",
    )
    req = req.model_copy(update={"channel": "email"})
    contract = contract.model_copy(update={"channel": "email"})
    validator.validate(req, contract, value)
    overlap = next(
        item for item in validator.last_diagnostics["anchor_groups"]
        if len(item["member_anchor_ids"]) == 2
    )
    assert overlap["matched_span_references"]
    assert overlap["genuine_duplication"] is False


def test_genuinely_repeated_anchor_fails_with_bounded_group_diagnostic() -> None:
    req = request("Please confirm the scope.")
    contract = contract_for(req)
    duplicated = candidate(
        contract, "Please confirm the scope. Please confirm the scope."
    )
    with pytest.raises(InvalidModelResponseError, match="duplicated_anchor") as error:
        AnchorRewriteValidator().validate(req, contract, duplicated)
    detail = error.value.validation_details[0]
    assert detail["group_id"] == "group.0"
    assert detail["genuine_duplication"] == "true"
    assert "draft.body:" in detail["matched_span_references"]


def test_different_semantic_relationships_are_not_grouped() -> None:
    contract = RewriteContract(
        language="en",
        channel="chat",
        scenario="general",
        rewrite_units=[
            RewriteUnit(
                id="unit.0", source_span="Alex sends report",
                unit_type="fact", preservation_mode="semantic",
                actor="Alex", action="sends", object="report",
            ),
            RewriteUnit(
                id="unit.1", source_span="report",
                unit_type="request", preservation_mode="semantic",
                actor="recipient", action="review", object="report",
            ),
        ],
        protected_literals=[],
        must_include=[],
        must_not_say=[],
        forbidden_additions=[],
    )
    assert len(AnchorRewriteValidator._anchor_groups(contract)) == 2


def test_server_detection_rejects_ids_that_hide_omission() -> None:
    req = request(
        "Please confirm the final scope.",
        must_include=["final scope"],
    )
    contract = contract_for(req)
    claimed = candidate(contract, "Please confirm.")
    with pytest.raises(
        InvalidModelResponseError,
        match="must_include_missing|required_anchor_omission",
    ):
        AnchorRewriteValidator().validate(req, contract, claimed)


def test_qualifier_and_boundary_attachment_remain_hard_failures() -> None:
    req = request("I will not revise 3 files until Friday.")
    contract = contract_for(req)
    with pytest.raises(InvalidModelResponseError):
        AnchorRewriteValidator().validate(
            req, contract, candidate(contract, "I will not revise until Friday.")
        )
    with pytest.raises(InvalidModelResponseError):
        AnchorRewriteValidator().validate(
            req, contract,
            candidate(contract, "I will not revise 3 files. Friday is noted."),
        )


class SequenceProvider:
    selected_model = "mock"
    selected_provider = "mock"
    last_retry_count = 0

    def __init__(self, *values):
        remaining = list(values)

        async def generate(**kwargs):
            value = remaining.pop(0)
            if isinstance(value, Exception):
                raise value
            if (
                kwargs["response_model"] is DraftOnlyOutput
                and isinstance(value, AnchorRewriteCandidate)
            ):
                return DraftOnlyOutput(
                    subject=value.draft.subject,
                    body=value.draft.body,
                )
            return value

        self.generate_structured = AsyncMock(side_effect=generate)


def test_sanitized_name_failure_is_retained_in_anchor_metrics_only_when_enabled() -> None:
    req = request("The account is missing.")
    contract = contract_for(req)
    output = candidate(contract, "The account is missing for Alice.")

    disabled = GenerationService(
        SequenceProvider(output),
        generation_mode=GenerationMode.ANCHOR_REWRITE,
    )
    with pytest.raises(InvalidModelResponseError):
        asyncio.run(disabled.generate(req))
    assert "protected_name_failure_diagnostics" not in disabled.last_anchor_metrics

    enabled = GenerationService(
        SequenceProvider(output),
        generation_mode=GenerationMode.ANCHOR_REWRITE,
        enable_sanitized_evaluation_artifacts=True,
    )
    with pytest.raises(InvalidModelResponseError):
        asyncio.run(enabled.generate(req))
    diagnostics = enabled.last_anchor_metrics[
        "protected_name_failure_diagnostics"
    ]
    assert len(diagnostics) == 1
    assert diagnostics[0]["normalized_candidate_token"] == "alice"
    assert diagnostics[0]["token_location"] == "body"


def test_missing_email_subject_uses_subject_patch_and_preserves_body_bytes() -> None:
    req = request(
        "I will not revise until Friday.",
        channel="email",
    )
    body = "I will not revise until Friday.\nRegards,"
    initial = AnchorRewriteCandidate(
        draft=Draft(subject=None, body=body),
        realized_anchor_ids=["unit.0", "unit.1"],
        removed_unit_ids=[],
    )
    patch = SubjectPatch(
        subject="Revision Requirements",
        safe_reason="email_subject_missing",
    )
    provider = SequenceProvider(initial, patch)
    service = GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    )
    result = asyncio.run(service.generate(req))
    assert result.draft.subject == "Revision Requirements"
    assert result.draft.body.encode() == body.encode()
    assert provider.generate_structured.await_args_list[0].kwargs[
        "response_model"
    ] is DraftOnlyOutput
    correction = provider.generate_structured.await_args_list[1].kwargs
    assert correction["response_model"] is SubjectPatch
    assert '"current_target_span"' not in correction["user_prompt"]
    assert service.last_anchor_metrics["correction_diagnostics"] == {
        "correction_type": "SubjectPatch",
        "target_unit_id": None,
        "fields_allowed_to_change": ["draft.subject"],
        "fields_actually_changed": ["draft.subject"],
        "unrelated_field_mutation_detected": False,
        "post_patch_validation_result": "pass",
    }


def test_subject_patch_rejects_new_fact_and_malformed_shape() -> None:
    with pytest.raises(ValidationError):
        SubjectPatch.model_validate({
            "subject": "Scope",
            "safe_reason": "email_subject_missing",
            "body": "not allowed",
        })
    req = request("Please confirm the scope.", channel="email")
    initial = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="Please confirm the scope."),
        realized_anchor_ids=["unit.0"],
        removed_unit_ids=[],
    )
    provider = SequenceProvider(
        initial,
        SubjectPatch(
            subject="Acquisition Approved",
            safe_reason="email_subject_missing",
        ),
    )
    with pytest.raises(InvalidModelResponseError, match="unsupported_subject_fact"):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))


def test_malformed_initial_draft_only_output_is_safely_rejected() -> None:
    provider = SequenceProvider(InvalidModelResponseError("malformed_json"))
    service = GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    )
    with pytest.raises(InvalidModelResponseError, match="malformed_json"):
        asyncio.run(service.generate(request("Please confirm the scope.")))
    assert provider.generate_structured.await_count == 1
    assert service.last_anchor_metrics["initial_output_schema_status"] == "failed"
    assert service.last_anchor_metrics["final_failure_category"] == "malformed_json"


def test_draft_patch_rejects_unrelated_target_and_keeps_subject() -> None:
    req = request(
        "Please confirm the final scope.",
        channel="email",
        must_include=["final scope"],
    )
    initial = AnchorRewriteCandidate(
        draft=Draft(subject="Scope Request", body="Please confirm."),
        realized_anchor_ids=["unit.0", "unit.1"],
        removed_unit_ids=[],
    )
    unrelated = InsertUnitPatch(
        missing_unit_id="unit.0",
        insertion_position="after_anchor",
        after_anchor_id="unit.0",
        insertion_text="final scope",
        operation="insert",
        safe_reason="required_anchor_omission",
    )
    provider = SequenceProvider(initial, unrelated)
    with pytest.raises(InvalidModelResponseError, match="insert_patch_unrelated_unit"):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))

    patch = unrelated.model_copy(update={"missing_unit_id": "unit.1"})
    provider = SequenceProvider(initial, patch)
    service = GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    )
    result = asyncio.run(service.generate(req))
    assert result.draft.subject == "Scope Request"
    assert result.draft.body.replace(" final scope", "") == "Please confirm."
    assert "final scope" in result.draft.body
    assert result.transformation.preserved_points == [
        "Please confirm the final scope.", "final scope"
    ]
    assert service.last_anchor_metrics["correction_diagnostics"][
        "target_unit_id"
    ] == "unit.1"
    assert provider.generate_structured.await_args_list[1].kwargs[
        "response_model"
    ] is InsertUnitPatch
    assert service.last_anchor_metrics["post_patch_anchor_state"][
        "missing_anchor_ids"
    ] == []


@pytest.mark.parametrize(
    ("replacement", "reason"),
    [
        ("I will review the final scope.", "unsupported_future_commitment"),
        ("Sorry, please confirm the final scope.", "unsupported_apology"),
        ("Please ask Alice to confirm the final scope.", "unsupported_or_missing_name"),
        ("Please confirm the final scope with 3 items by Friday.", "unsupported"),
        ("Please confirm the final scope because policy changed.", "unsupported_causal_explanation"),
        ("Please confirm the final scope and budget approved.", "unsupported_patch_addition"),
        ("Please send the final scope.", "unsupported_recipient_action"),
    ],
)
def test_draft_patch_cannot_add_unsupported_content(
    replacement: str, reason: str
) -> None:
    req = request(
        "Please confirm the final scope.",
        must_include=["final scope"],
    )
    initial = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="Please confirm."),
        realized_anchor_ids=["unit.0", "unit.1"],
        removed_unit_ids=[],
    )
    patch = InsertUnitPatch(
        missing_unit_id="unit.1",
        insertion_position="after_anchor",
        after_anchor_id="unit.0",
        insertion_text=replacement,
        operation="insert",
        safe_reason="required_anchor_omission",
    )
    provider = SequenceProvider(initial, patch)
    with pytest.raises(InvalidModelResponseError, match=reason):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))


def test_bounded_classification_then_generation_uses_two_calls() -> None:
    req = request("Project details matter.")
    batch = AnchorClassificationBatch(classifications=[
        AnchorClassification(
            source_span="Project details matter.",
            unit_type=RewriteUnitType.FACT,
            preservation_mode=PreservationMode.SEMANTIC,
            action="matter",
        )
    ])
    output = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="Project details matter."),
        realized_anchor_ids=["unit.0"],
        removed_unit_ids=[],
    )
    provider = SequenceProvider(batch, output)
    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    ).generate(req))
    assert result.draft.body == "Project details matter."
    assert provider.generate_structured.await_count == 2


def test_classification_correction_preserves_valid_anchors() -> None:
    req = request("Project matters. Details matter.")
    valid = AnchorClassification(
        source_span="Project matters.",
        unit_type=RewriteUnitType.FACT,
        preservation_mode=PreservationMode.SEMANTIC,
    )
    invalid = AnchorClassification(
        source_span="Details matter.",
        unit_type=RewriteUnitType.FACT,
        preservation_mode=PreservationMode.REMOVABLE,
    )
    repaired = invalid.model_copy(update={
        "preservation_mode": PreservationMode.SEMANTIC
    })
    output = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="Project matters. Details matter."),
        realized_anchor_ids=["unit.0", "unit.1"],
        removed_unit_ids=[],
    )
    provider = SequenceProvider(
        AnchorClassificationBatch(classifications=[valid, invalid]),
        AnchorClassificationBatch(classifications=[valid, repaired]),
        output,
    )
    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    ).generate(req))
    assert result.draft.body == output.draft.body
    assert provider.generate_structured.await_count == 3


def test_classification_and_draft_share_one_correction_budget() -> None:
    req = request("Project matters.", channel="email")
    invalid = AnchorClassificationBatch(classifications=[
        AnchorClassification(
            source_span="Project matters.",
            unit_type=RewriteUnitType.FACT,
            preservation_mode=PreservationMode.REMOVABLE,
        )
    ])
    repaired = AnchorClassificationBatch(classifications=[
        AnchorClassification(
            source_span="Project matters.",
            unit_type=RewriteUnitType.FACT,
            preservation_mode=PreservationMode.SEMANTIC,
        )
    ])
    missing_subject = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="Project matters."),
        realized_anchor_ids=["unit.0"],
        removed_unit_ids=[],
    )
    provider = SequenceProvider(
        invalid, repaired, missing_subject,
        SubjectPatch(subject="Project", safe_reason="email_subject_missing"),
    )
    with pytest.raises(InvalidModelResponseError, match="email_subject_missing"):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))
    assert provider.generate_structured.await_count == 3


def test_targeted_correction_keeps_ids_and_is_fully_revalidated() -> None:
    req = request("I will not revise until Friday.")
    initial = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="I will not revise Friday."),
        realized_anchor_ids=["unit.0", "unit.1"],
        removed_unit_ids=[],
    )
    patch = ReplaceUnitPatch(
        target_unit_id="unit.0",
        replacement_text="I will not revise until Friday.",
        operation="replace",
        safe_reason="condition_missing",
    )
    provider = SequenceProvider(initial, patch)
    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    ).generate(req))
    assert "until Friday" in result.draft.body
    prompt = provider.generate_structured.await_args_list[1].kwargs["user_prompt"]
    assert "unit.0" in prompt
    assert provider.generate_structured.await_args_list[1].kwargs["retry_allowed"] is False
    assert provider.generate_structured.await_args_list[1].kwargs[
        "response_model"
    ] is ReplaceUnitPatch

    bad = patch.model_copy(update={
        "replacement_text": "Sorry, I will not revise until Friday."
    })
    provider = SequenceProvider(initial, bad)
    with pytest.raises(InvalidModelResponseError, match="unsupported_apology"):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))


def test_genuine_duplicate_is_rejected_without_unsupported_patch_shape() -> None:
    req = request("Please confirm the scope.")
    initial = AnchorRewriteCandidate(
        draft=Draft(
            subject=None,
            body="Please confirm the scope. Please confirm the scope.",
        ),
        realized_anchor_ids=["unit.0"],
        removed_unit_ids=[],
    )
    provider = SequenceProvider(initial)
    with pytest.raises(InvalidModelResponseError, match="duplicated_anchor"):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))
    assert provider.generate_structured.await_count == 1


def test_public_contract_alias_and_no_mode_fallback() -> None:
    req = GenerateRequest.model_validate({
        "message": "Please confirm the scope.",
        "channel": "chat", "tone": "professional",
        "goal": "Confirm scope", "recipient": "client", "language": "en",
    })
    output = AnchorRewriteCandidate(
        draft=Draft(subject=None, body="Please confirm the scope."),
        realized_anchor_ids=["unit.0"],
        removed_unit_ids=[],
    )
    provider = SequenceProvider(output)
    result = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.ANCHOR_REWRITE
    ).generate(req))
    assert GenerateResponse.model_validate(result.model_dump())
    assert result.ready_to_send.boundaries_preserved is True
    assert result.transformation.preserved_points == ["Please confirm the scope."]
    assert provider.generate_structured.await_count == 1

    provider = SequenceProvider(InvalidModelResponseError("provider_bad"), output)
    with pytest.raises(InvalidModelResponseError, match="provider_bad"):
        asyncio.run(GenerationService(
            provider, generation_mode=GenerationMode.ANCHOR_REWRITE
        ).generate(req))
    assert provider.generate_structured.await_count == 1


def test_anchor_settings_are_opt_in_and_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings().generation_mode is GenerationMode.SINGLE_STAGE
    monkeypatch.setenv("GENERATION_MODE", "anchor_rewrite")
    monkeypatch.setenv("ANCHOR_REWRITE_CANDIDATE_COUNT", "2")
    settings = Settings.from_env()
    assert settings.generation_mode is GenerationMode.ANCHOR_REWRITE
    assert settings.anchor_rewrite_candidate_count == 2
    monkeypatch.setenv("ANCHOR_REWRITE_CANDIDATE_COUNT", "3")
    with pytest.raises(Exception):
        Settings.from_env()


class FakeRecorder:
    calls = 0
    exact_cost_usd = 0.0


class SmokeService:
    _provider = type("P", (), {"selected_model": "mock"})()

    def __init__(self, recorder: FakeRecorder):
        self.recorder = recorder
        self.index = 0
        self.last_anchor_metrics = None

    async def generate(self, req):
        self.recorder.calls += 1
        self.recorder.exact_cost_usd += 0.001
        self.index += 1
        if self.index == 1:
            self.last_anchor_metrics = {
                "protected_name_failure_diagnostics": ({
                    "failure_type": "unsupported_candidate_name",
                    "normalized_candidate_token": "alice",
                    "token_location": "body",
                    "bounded_context": "ask [candidate] to confirm",
                },)
            }
            raise InvalidModelResponseError("required_anchor_omission")
        self.last_anchor_metrics = {}
        spec = CASES[self.index - 1]
        body = " ".join(spec["anchors"])
        return GenerateResponse(
            draft=Draft(subject="Subject" if req.channel.value == "email" else None, body=body),
            analysis=MessageAnalysis(
                emotions=[], original_intent=req.goal, facts=[],
                requested_actions=[], boundaries=[], risk_flags=[],
            ),
            transformation=TransformationSummary(
                preserved_points=[], removed_elements=[]
            ),
        )


def test_smoke_runner_continues_and_persists_partial_spend(tmp_path: Path) -> None:
    recorder = FakeRecorder()
    results = tmp_path / "results.json"
    report = tmp_path / "report.md"
    outcome = asyncio.run(run_suite(
        SmokeService(recorder), recorder,
        results_path=results, report_path=report,
    ))
    assert outcome["aggregate"]["cases_attempted"] == 4
    assert outcome["aggregate"]["safely_rejected_responses"] == 1
    assert outcome["aggregate"]["valid_responses"] == 3
    assert outcome["aggregate"]["exact_openrouter_spend_usd"] == 0.004
    assert outcome["cases"][0]["protected_name_failure_diagnostics"][0][
        "normalized_candidate_token"
    ] == "alice"
    assert results.exists() and report.exists()

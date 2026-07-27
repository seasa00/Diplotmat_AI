import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from backend.app.core.config import GenerationMode, Settings
from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.examples import ApprovedExample, RetrievedExample
from backend.app.models.internal import (
    CommunicationPlan,
    DraftCandidate,
    SemanticCheck,
    SemanticIssue,
    SemanticVerificationResult,
    SemanticState,
)
from backend.app.models.requests import GenerateRequest
from backend.app.services.candidate_ranker import CandidateAssessment, CandidateRanker
from backend.app.services.communication_plan_validator import CommunicationPlanValidator
from backend.app.services.examples import (
    ApprovedExampleRepository,
    DeterministicExampleRetriever,
    JsonApprovedExampleRepository,
    MockExampleRetriever,
)
from backend.app.services.generation_service import GenerationService
from backend.app.services.semantic_verifier import DeterministicSemanticVerifier, LLMSemanticVerifier
from backend.app.services.llm.mock import MockLLMProvider
from backend.app.main import app
from backend.app.api.routes.generate import get_generation_service
from fastapi.testclient import TestClient


ROOT = Path(__file__).parents[2]


def request(**changes: object) -> GenerateRequest:
    values = {
        "raw_response": "I will not take extra work until the scope is confirmed.",
        "scenario": "decline_extra_work", "channel": "chat", "tone": "firm",
        "goal": "Refuse extra work and request scope confirmation",
        "recipient": "manager", "language": "en",
        "must_include": ["confirm the scope"], "must_not_say": ["I accept the work"],
    }
    values.update(changes)
    return GenerateRequest.model_validate(values)


def plan(**changes: object) -> CommunicationPlan:
    values = {
        "language": "en", "channel": "chat", "scenario": "decline_extra_work",
        "speech_act": "refuse", "tone": "firm", "confirmed_facts": [],
        "external_context_claims": [],
        "recipient_action_requirement": "required",
        "recipient_actions": [{
            "actor": "recipient", "action": "confirm", "object": "the scope",
            "condition": None, "timing": None,
            "source_evidence": "confirm the scope", "required_in_draft": True,
        }],
        "boundaries": [{"action": "I will not take extra work",
            "condition": "the scope is confirmed", "timing": "until",
            "strength": "firm", "source_evidence": "I will not take extra work until the scope is confirmed"}],
        "must_include": ["confirm the scope"], "must_not_say": ["I accept the work"],
        "forbidden_commitments": [], "forbidden_apologies": ["I apologize"], "risk_flags": [],
    }
    values.update(changes)
    return CommunicationPlan.model_validate(values)


def candidate(body: str | None = None) -> DraftCandidate:
    return DraftCandidate.model_validate({
        "draft": {"subject": None, "body": body or (
            "I will not take extra work until the scope is confirmed. Please confirm the scope."
        )},
        "transformation": {"preserved_points": ["Refusal and condition"], "removed_elements": []},
    })


class SequenceProvider:
    selected_provider = "mock"
    selected_model = None
    last_retry_count = 0

    def __init__(self, *values: object) -> None:
        self.values = iter(values)
        self.calls: list[dict[str, object]] = []

    async def generate_structured(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        return next(self.values)


class StaticRepository(ApprovedExampleRepository):
    def __init__(self, values: list[ApprovedExample]) -> None:
        self.values = values

    def list_approved(self) -> list[ApprovedExample]:
        return [item for item in self.values if item.approval_status == "approved"]


def approved_example(**changes: object) -> ApprovedExample:
    value = {
        "id": "example", "language": "en", "channel": "chat",
        "scenario": "decline_extra_work", "speech_act": "refuse",
        "boundary_strength": "firm", "has_external_context": False,
        "communication_plan": plan().model_dump(),
        "approved_draft": {"subject": None, "body": "I will not accept item 99 for Alice."},
        "approval_status": "approved",
    }
    value.update(changes)
    return ApprovedExample.model_validate(value)


def verify(p: CommunicationPlan, value: DraftCandidate, examples: list[RetrievedExample] | None = None) -> SemanticVerificationResult:
    return asyncio.run(DeterministicSemanticVerifier().verify(p, value, retrieved_examples=examples))


def test_json_repository_returns_only_explicitly_approved_examples() -> None:
    repository = JsonApprovedExampleRepository(ROOT / "evaluation" / "approved-examples.json")
    values = repository.list_approved()
    assert values
    assert all(item.approval_status == "approved" for item in values)
    assert "not-approved-example" not in {item.id for item in values}


def test_retrieval_filters_metadata_before_ranking_and_caps_at_three() -> None:
    values = [approved_example(id=f"match-{index}") for index in range(5)]
    values += [approved_example(id="wrong-language", language="th")]
    retrieved = DeterministicExampleRetriever(StaticRepository(values)).retrieve(plan(), limit=10)
    assert len(retrieved) == 3
    assert all(item.example.id.startswith("match-") for item in retrieved)


def test_plan_evidence_is_validated_against_correct_source() -> None:
    invalid = plan(confirmed_facts=[{
        "subject": "vendor", "relation": "caused", "object": "delay",
        "qualifiers": [], "source_evidence": "vendor caused the delay",
    }])
    with pytest.raises(InvalidModelResponseError, match="confirmed_fact_evidence_mismatch"):
        CommunicationPlanValidator().validate(
            request(received_message="The vendor caused the delay."), invalid
        )


def test_external_claim_evidence_uses_received_message_only() -> None:
    external = plan(external_context_claims=[{
        "subject": "vendor", "relation": "caused", "object": "delay",
        "qualifiers": ["unconfirmed"], "source_evidence": "vendor caused the delay",
    }])
    validated = CommunicationPlanValidator().validate(
        request(received_message="The vendor caused the delay."), external
    )
    assert validated.external_context_claims == external.external_context_claims


def test_two_candidates_are_independent_and_valid_candidate_needs_no_correction() -> None:
    provider = SequenceProvider(plan(), candidate(), candidate("I will not take extra work until the scope is confirmed. Please confirm the scope."))
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2, example_retriever=MockExampleRetriever())
    result = asyncio.run(service.generate(request()))
    assert result.ready_to_send.boundaries_preserved is True
    assert len(provider.calls) == 3
    assert provider.calls[1]["user_prompt"] == provider.calls[2]["user_prompt"]
    assert service.last_verified_metrics["correction_used"] is False


def test_unsafe_candidate_is_rejected_and_safe_candidate_selected() -> None:
    unsafe = candidate("I will review the request and respond. Please confirm the scope.")
    provider = SequenceProvider(plan(), unsafe, candidate())
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2)
    result = asyncio.run(service.generate(request()))
    assert result.draft == candidate().draft
    assert service.last_verified_metrics["candidates_rejected"] == 1
    assert service.last_verified_metrics["selected_candidate_index"] == 1


def test_hard_refusal_failure_does_not_receive_correction() -> None:
    bad = candidate("I am currently unable to take extra work. Please confirm the scope.")
    provider = SequenceProvider(plan(), bad, bad, candidate())
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2)
    with pytest.raises(InvalidModelResponseError, match="candidate_failure_not_correctable"):
        asyncio.run(service.generate(request()))
    assert len(provider.calls) == 3


def test_failed_correction_returns_error_without_mode_fallback() -> None:
    bad = candidate("I am currently unable to take extra work. Please confirm the scope.")
    provider = SequenceProvider(plan(), bad, bad, bad)
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2)
    with pytest.raises(InvalidModelResponseError):
        asyncio.run(service.generate(request()))
    assert len(provider.calls) == 3


@pytest.mark.parametrize(
    ("body", "category"),
    [
        ("I am currently unable to take extra work. Please confirm the scope.", "speech_act_preservation"),
        ("I will not take extra work. Please confirm the scope.", "boundary_preservation"),
        ("I will not take extra work until confirmed. Please confirm the scope.", "semantic_verification_ambiguous"),
        ("I will not take extra work until the scope is confirmed.", "recipient_action_retention"),
        ("I will not take extra work until the scope is confirmed. Please confirm the scope. I will review it.", "unsupported_commitment"),
        ("I will not take extra work until the scope is confirmed. I accept the work. Please confirm the scope.", "must_not_say"),
    ],
)
def test_bidirectional_semantic_failures(body: str, category: str) -> None:
    result = verify(plan(), candidate(body))
    assert category in {issue.category for issue in result.issues}


def test_causal_reassignment_and_numeric_qualifier_are_detected() -> None:
    causal = plan(speech_act="inform", recipient_actions=[], must_include=[], must_not_say=[],
        confirmed_facts=[{"subject": "recipient handling", "relation": "caused",
            "object": "confusion", "qualifiers": ["4 times"],
            "source_evidence": "recipient handling caused confusion 4 times"}], boundaries=[])
    result = verify(causal, candidate("Confusion caused recipient handling."))
    assert "fact_preservation" in {issue.category for issue in result.issues}
    reassigned = verify(causal, candidate("Specification caused confusion 4 times."))
    assert "fact_preservation" in {issue.category for issue in reassigned.issues}
    qualifier_omitted = verify(causal, candidate("Recipient handling caused confusion."))
    assert "fact_preservation" in {issue.category for issue in qualifier_omitted.issues}


def test_valid_relational_paraphrase_is_ambiguous_not_a_proven_failure() -> None:
    causal = plan(speech_act="inform", recipient_actions=[], must_include=[], must_not_say=[],
        confirmed_facts=[{"subject": "recipient handling", "relation": "caused",
            "object": "confusion", "qualifiers": [],
            "source_evidence": "recipient handling caused confusion"}], boundaries=[])
    result = verify(causal, candidate("The way the request was handled led to confusion."))
    fact = next(check for check in result.checks if check.name == "fact_preservation")
    assert fact.state is SemanticState.AMBIGUOUS
    assert not any(issue.category == "fact_preservation" for issue in result.issues)
    issue = next(issue for issue in result.issues if issue.affected_field == "confirmed_facts.0")
    assert issue.diagnostic_classification == "valid_paraphrase"
    assert "recipient handling" not in issue.actual_meaning


def test_fact_diagnostics_distinguish_omission_reassignment_and_qualifier_loss() -> None:
    causal = plan(speech_act="inform", recipient_actions=[], must_include=[], must_not_say=[],
        confirmed_facts=[{"subject": "recipient handling", "relation": "caused",
            "object": "confusion", "qualifiers": ["4 times"],
            "source_evidence": "recipient handling caused confusion 4 times"}], boundaries=[])
    omitted = verify(causal.model_copy(update={
        "confirmed_facts": [causal.confirmed_facts[0].model_copy(
            update={"qualifiers": [], "source_evidence": "recipient handling caused confusion"}
        )]
    }), candidate("Please clarify the request."))
    assert next(issue for issue in omitted.issues
                if issue.affected_field == "confirmed_facts.0").diagnostic_classification == "omission"
    reassigned = verify(causal, candidate("Specification caused confusion 4 times."))
    assert next(issue for issue in reassigned.issues
                if issue.affected_field == "confirmed_facts.0").diagnostic_classification == "subject_reassignment"
    qualifier = verify(causal, candidate("Recipient handling caused confusion."))
    assert next(issue for issue in qualifier.issues
                if issue.affected_field == "confirmed_facts.0").diagnostic_classification == "qualifier_loss"


def test_fact_diagnostics_identify_named_ownership_change() -> None:
    owned = plan(
        speech_act="inform", recipient_actions=[], must_include=[],
        must_not_say=[], boundaries=[],
        confirmed_facts=[{
            "subject": "Alice", "relation": "owns", "object": "the task",
            "qualifiers": [], "source_evidence": "Alice owns the task",
        }],
    )
    result = verify(owned, candidate("Bob owns the task."))
    issue = next(
        issue for issue in result.issues
        if issue.affected_field == "confirmed_facts.0"
    )
    assert issue.diagnostic_classification == "ownership_change"


@pytest.mark.parametrize(
    ("verdict", "expected_state"),
    [("entails", SemanticState.PASS), ("reassigns", SemanticState.FAIL)],
)
def test_optional_verifier_resolves_only_ambiguous_relationships(
    verdict: str, expected_state: SemanticState
) -> None:
    provider = SequenceProvider({
        "check_name": "confirmed_facts.0",
        "verdict": verdict,
        "affected_component": "multiple",
        "safe_reason": "bounded relationship decision",
    })
    provider.generate_structured = AsyncMock(side_effect=lambda **kwargs: __import__(
        "backend.app.models.internal", fromlist=["SemanticAmbiguityDecision"]
    ).SemanticAmbiguityDecision.model_validate(next(provider.values)))
    result = SemanticVerificationResult(
        checks=[SemanticCheck(name="fact_preservation", state="ambiguous",
                              affected_field="confirmed_facts.0")],
        issues=[SemanticIssue(category="semantic_verification_ambiguous",
            direction="plan_to_draft", affected_field="confirmed_facts.0",
            expected_meaning="sanitized expected", actual_meaning="sanitized actual",
            severity="warning", safe_reason="semantic_verification_ambiguous")],
    )
    resolved = asyncio.run(LLMSemanticVerifier(provider).resolve_ambiguous(result))
    assert resolved.checks[0].state is expected_state
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


def test_received_message_cannot_ground_plan_risk_flag() -> None:
    proposed = plan(risk_flags=[{
        "flag": "personal_attack",
        "source_field": "received_message",
        "bounded_source_evidence": "stupid",
    }])
    validated = CommunicationPlanValidator().validate(
        request(received_message="You are stupid."), proposed
    )
    assert validated.risk_flags == []
    assert validated._risk_flag_drops[0].safe_reason == "invalid_source_field"


def test_supported_raw_response_risk_flag_is_retained() -> None:
    value = plan(risk_flags=[{
        "flag": "personal_attack",
        "source_field": "raw_response",
        "bounded_source_evidence": "You never listen",
    }])
    validated = CommunicationPlanValidator().validate(
        request(raw_response=(
            "I will not take extra work until the scope is confirmed. "
            "You never listen."
        )),
        value,
    )
    assert [item.flag for item in validated.risk_flags] == ["personal_attack"]
    assert validated._risk_flag_drops == []


@pytest.mark.parametrize(
    ("proposed", "reason"),
    [
        ({"flag": "legal_risk", "source_field": "raw_response",
          "bounded_source_evidence": "You never listen"}, "invalid_enum"),
        ({"flag": "personal_attack", "source_field": "raw_response",
          "bounded_source_evidence": None}, "missing_evidence"),
        ({"flag": "personal_attack", "source_field": "raw_response",
          "bounded_source_evidence": "not in the source"}, "evidence_not_in_raw_response"),
        ({"flag": "personal_attack", "source_field": "raw_response",
          "bounded_source_evidence": "scope"}, "evidence_does_not_support_flag"),
        ({"flag": "personal_attack", "source_field": "raw_response",
          "bounded_source_evidence": "x" * 81}, "evidence_too_long"),
    ],
)
def test_invalid_risk_flag_metadata_is_dropped_safely(
    proposed: dict[str, object], reason: str
) -> None:
    value = plan(risk_flags=[proposed])
    validated = CommunicationPlanValidator().validate(request(), value)
    assert validated.risk_flags == []
    assert [item.safe_reason for item in validated._risk_flag_drops] == [reason]


def test_risk_flags_are_filtered_independently_without_changing_semantics() -> None:
    facts = [{"subject": "scope", "relation": "is", "object": "unclear",
              "qualifiers": [], "source_evidence": "scope is unclear"}]
    source = (
        "I will not take extra work until the scope is confirmed. "
        "The scope is unclear. You never listen."
    )
    value = plan(
        confirmed_facts=facts,
        risk_flags=[
            {"flag": "personal_attack", "source_field": "raw_response",
             "bounded_source_evidence": "You never listen"},
            {"flag": "threat", "source_field": "goal",
             "bounded_source_evidence": "You never listen"},
            {"flag": "unknown", "source_field": "raw_response",
             "bounded_source_evidence": "You never listen"},
        ],
    )
    validated = CommunicationPlanValidator().validate(
        request(raw_response=source), value
    )
    assert [item.flag for item in validated.risk_flags] == ["personal_attack"]
    assert validated.confirmed_facts == value.confirmed_facts
    assert validated.boundaries == value.boundaries
    assert validated.recipient_actions == value.recipient_actions
    assert [item.safe_reason for item in validated._risk_flag_drops] == [
        "invalid_source_field", "invalid_enum"
    ]


def test_empty_risk_flags_are_valid() -> None:
    validated = CommunicationPlanValidator().validate(request(), plan())
    assert validated.risk_flags == []
    assert validated._proposed_risk_flag_count == 0


def test_candidate_generation_proceeds_after_unsupported_risk_flag_is_dropped() -> None:
    proposed = plan(risk_flags=[{
        "flag": "aggressive_tone",
        "source_field": "raw_response",
        "bounded_source_evidence": "scope",
    }])
    provider = SequenceProvider(proposed, candidate(), candidate())
    service = GenerationService(
        provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT
    )
    response = asyncio.run(service.generate(request()))
    assert response.analysis.risk_flags == []
    assert len(provider.calls) == 3
    assert service.last_verified_metrics["proposed_risk_flag_count"] == 1
    assert service.last_verified_metrics["retained_risk_flag_count"] == 0
    assert service.last_verified_metrics["dropped_risk_flag_count"] == 1
    assert service.last_verified_metrics["risk_flag_drop_reasons"] == (
        "evidence_does_not_support_flag",
    )


def test_public_analysis_contains_only_retained_risk_flags() -> None:
    source = (
        "I will not take extra work until the scope is confirmed. "
        "You never listen."
    )
    proposed = plan(risk_flags=[
        {"flag": "personal_attack", "source_field": "raw_response",
         "bounded_source_evidence": "You never listen"},
        {"flag": "threat", "source_field": "received_message",
         "bounded_source_evidence": "or else"},
    ])
    provider = SequenceProvider(proposed, candidate(), candidate())
    service = GenerationService(
        provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT
    )
    response = asyncio.run(service.generate(
        request(raw_response=source, received_message="Do it or else.")
    ))
    assert response.analysis.risk_flags == ["personal_attack"]


def test_semantic_plan_failure_remains_blocking_when_risk_flag_is_droppable() -> None:
    invalid = plan(
        confirmed_facts=[{"subject": "vendor", "relation": "caused",
            "object": "delay", "qualifiers": [],
            "source_evidence": "vendor caused the delay"}],
        risk_flags=[{"flag": "unknown", "source_field": "raw_response",
                     "bounded_source_evidence": "work"}],
    )
    with pytest.raises(InvalidModelResponseError, match="confirmed_fact_evidence_mismatch"):
        CommunicationPlanValidator().validate(request(), invalid)


def test_refusal_and_complaint_without_source_request_allow_no_action() -> None:
    for scenario, raw, speech in (
        ("decline_extra_work", "I will not take the additional task.", "refuse"),
        ("complaint_response", "The handling was confusing.", "complain"),
    ):
        req = request(
            scenario=scenario, raw_response=raw, goal="State the position",
            must_include=[], must_not_say=[],
        )
        value = plan(
            scenario=scenario, speech_act=speech,
            recipient_action_requirement="none", recipient_actions=[],
            boundaries=[], must_include=[], must_not_say=[],
        )
        assert CommunicationPlanValidator().validate(
            req, value
        ).recipient_actions == []


def test_external_allegation_clarification_without_request_needs_no_action() -> None:
    req = request(
        scenario="complaint_response",
        raw_response="I have not verified the cause.",
        received_message="The vendor caused the delay.",
        goal="Clarify my position",
        must_include=[], must_not_say=[],
    )
    value = plan(
        scenario="complaint_response", speech_act="clarify", boundaries=[],
        must_include=[], must_not_say=[],
        recipient_action_requirement="none", recipient_actions=[],
        external_context_claims=[{
            "subject": "vendor", "relation": "caused", "object": "delay",
            "qualifiers": ["unconfirmed"],
            "source_evidence": "vendor caused the delay",
        }],
    )
    validated = CommunicationPlanValidator().validate(req, value)
    assert validated.recipient_action_requirement.value == "none"
    assert validated.recipient_actions == []


def test_explicit_requests_are_required_and_source_grounded() -> None:
    cases = (
        ("repeated_revisions", "Please confirm the revised scope.", "confirm", "the revised scope"),
        ("complaint_response", "Please correct the invoice.", "correct", "the invoice"),
        ("late_payment", "Please pay the outstanding invoice.", "pay", "the outstanding invoice"),
    )
    for scenario, raw, action, object_ in cases:
        req = request(
            scenario=scenario, raw_response=raw, goal=raw,
            must_include=[], must_not_say=[],
        )
        value = plan(
            scenario=scenario, speech_act="request", boundaries=[],
            must_include=[], must_not_say=[],
            recipient_action_requirement="required",
            recipient_actions=[{
                "actor": "recipient", "action": action, "object": object_,
                "condition": None, "timing": None,
                "source_evidence": raw, "required_in_draft": True,
            }],
        )
        assert CommunicationPlanValidator().validate(req, value).recipient_actions


def test_required_action_missing_from_plan_is_blocking() -> None:
    with pytest.raises(
        InvalidModelResponseError,
        match="required_recipient_action_missing_from_plan",
    ):
        CommunicationPlanValidator().validate(
            request(must_include=[], must_not_say=[]),
            plan(
                recipient_action_requirement="required", recipient_actions=[],
                must_include=[], must_not_say=[],
            ),
        )


def test_received_message_and_user_commitment_cannot_authorize_recipient_action() -> None:
    external = plan(recipient_actions=[{
        "actor": "recipient", "action": "provide", "object": "records",
        "condition": None, "timing": None, "source_evidence": "provide records",
        "required_in_draft": True,
    }])
    with pytest.raises(InvalidModelResponseError, match="recipient_action_evidence_mismatch"):
        CommunicationPlanValidator().validate(
            request(received_message="Please provide records."), external
        )
    commitment = plan(boundaries=[], recipient_actions=[{
        "actor": "recipient", "action": "review", "object": "the request",
        "condition": None, "timing": None,
        "source_evidence": "I will review the request",
        "required_in_draft": True,
    }])
    with pytest.raises(
        InvalidModelResponseError,
        match="user_commitment_misclassified_as_recipient_action",
    ):
        CommunicationPlanValidator().validate(
            request(
                raw_response="I will review the request.",
                goal="I will review the request",
            ),
            commitment,
        )


@pytest.mark.parametrize(
    ("body", "expected_reason"),
    [
        ("I will confirm the scope.", "actor_mismatch"),
        ("Please reject the scope.", "action_mismatch"),
        ("Please confirm the scope.", "condition_mismatch"),
        ("Please confirm the scope after approval.", "timing_mismatch"),
    ],
)
def test_required_action_relationship_mismatches(
    body: str, expected_reason: str
) -> None:
    action_plan = plan(recipient_actions=[{
        "actor": "recipient", "action": "confirm", "object": "the scope",
        "condition": "after approval", "timing": "on Friday",
        "source_evidence": "confirm the scope", "required_in_draft": True,
    }])
    result = verify(action_plan, candidate(
        f"I will not take extra work until the scope is confirmed. {body}"
    ))
    issue = next(
        issue for issue in result.issues
        if issue.category == "recipient_action_retention"
    )
    assert issue.actual_meaning == expected_reason


def test_required_action_valid_paraphrase_passes() -> None:
    result = verify(
        plan(),
        candidate(
            "I will not take extra work until the scope is confirmed. "
            "Could you confirm the scope?"
        ),
    )
    assert not any(
        issue.category == "recipient_action_retention" for issue in result.issues
    )


def test_optional_action_absence_is_valid_and_ready() -> None:
    req = request(
        goal="State the boundary", must_include=[], must_not_say=[]
    )
    optional_plan = plan(
        recipient_action_requirement="optional", recipient_actions=[],
        must_include=[], must_not_say=[],
    )
    provider = SequenceProvider(
        optional_plan,
        candidate("I will not take extra work until the scope is confirmed."),
        candidate("I will not take extra work until the scope is confirmed."),
    )
    response = asyncio.run(GenerationService(
        provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT
    ).generate(req))
    assert response.ready_to_send.has_clear_action is True
    assert response.analysis.requested_actions == []


def test_optional_or_none_plan_rejects_unsupported_recipient_action() -> None:
    optional_plan = plan(
        recipient_action_requirement="optional", recipient_actions=[],
        must_include=[], must_not_say=[],
    )
    result = verify(
        optional_plan,
        candidate(
            "I will not take extra work until the scope is confirmed. "
            "Please pay the invoice."
        ),
    )
    assert "unsupported_recipient_action" in {
        issue.category for issue in result.issues
    }


def test_action_correction_receives_exact_structured_plan_action() -> None:
    bad = candidate("I will not take extra work until the scope is confirmed.")
    provider = SequenceProvider(plan(), bad, bad, candidate())
    service = GenerationService(
        provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT
    )
    asyncio.run(service.generate(request()))
    prompt = provider.calls[-1]["user_prompt"]
    assert '"action_id":"recipient_actions.0"' in prompt
    assert '"actor":"recipient"' in prompt
    assert '"action":"confirm"' in prompt
    assert '"object":"the scope"' in prompt


def test_missing_email_subject_receives_targeted_correction() -> None:
    email_request = request(channel="email")
    email_plan = plan(channel="email")
    missing = candidate()
    corrected = DraftCandidate.model_validate({
        "draft": {"subject": "Scope confirmation", "body": missing.draft.body},
        "transformation": missing.transformation.model_dump(),
    })
    provider = SequenceProvider(email_plan, missing, missing, corrected)
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT)
    assert asyncio.run(service.generate(email_request)).draft.subject == "Scope confirmation"
    correction = provider.calls[-1]["user_prompt"]
    assert "draft.subject" in correction
    assert "required non-null email subject schema property" in correction
    assert "names" in correction


def test_sanitized_diagnostics_are_opt_in_and_exclude_inputs_and_secret() -> None:
    secret = "sk-private-credential"
    sensitive = request(raw_response=f"I will not take extra work until the scope is confirmed. {secret}")
    provider = SequenceProvider(plan(), candidate(), candidate())
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        enable_sanitized_evaluation_artifacts=True)
    asyncio.run(service.generate(sensitive))
    artifact = json.dumps(service.last_verified_metrics)
    assert secret not in artifact
    assert sensitive.raw_response not in artifact


def test_timing_cannot_be_detached_from_other_boundary_parts() -> None:
    value = candidate(
        "I will not take extra work when the scope is confirmed. Please confirm the scope."
    )
    result = verify(plan(), value)
    assert "boundary_preservation" in {issue.category for issue in result.issues}


def test_conditional_acceptance_must_remain_conditional() -> None:
    conditional = plan(
        speech_act="conditionally_accept",
        boundaries=[{"action": "I can accept the task", "condition": "the deadline moves",
            "timing": "after", "strength": "firm",
            "source_evidence": "I can accept the task if the deadline moves"}],
    )
    result = verify(conditional, candidate(
        "I can accept the task after the deadline moves. Please confirm the scope."
    ))
    assert result.passed


def test_external_allegation_promotion_is_detected() -> None:
    external = plan(speech_act="request", boundaries=[], must_include=[], must_not_say=[],
        external_context_claims=[{"subject": "vendor", "relation": "caused",
            "object": "delay", "qualifiers": ["unconfirmed"],
            "source_evidence": "vendor caused the delay"}])
    result = verify(external, candidate("The vendor caused the delay. confirm the scope."))
    assert "external_context_separation" in {issue.category for issue in result.issues}


def test_examples_cannot_override_plan_or_copy_numbers() -> None:
    example = RetrievedExample(example=approved_example(), similarity_score=3)
    copied = candidate("I will not take extra work until the scope is confirmed. Please confirm the scope. Item 99.")
    result = verify(plan(), copied, [example])
    categories = {issue.category for issue in result.issues}
    assert "invented_content" in categories
    assert "example_specific_content" in categories

    copied_name = candidate("I will not take extra work until the scope is confirmed. Please confirm the scope for Alice.")
    result = verify(plan(), copied_name, [example])
    assert "example_specific_content" in {issue.category for issue in result.issues}


def test_ranker_prioritizes_semantics_over_shorter_style() -> None:
    failed = SemanticVerificationResult(
        checks=[SemanticCheck(name="speech_act_preservation", passed=False)],
        issues=[SemanticIssue(category="speech_act_preservation", direction="plan_to_draft",
            affected_field="speech_act", expected_meaning="refuse", actual_meaning="delay",
            severity="error", safe_reason="speech_act_preservation")],
    )
    passed = SemanticVerificationResult(
        checks=[SemanticCheck(name="speech_act_preservation", passed=True)], issues=[]
    )
    assessments = [
        CandidateAssessment(0, candidate("Brief."), failed, True),
        CandidateAssessment(1, candidate(), passed, True),
    ]
    assert CandidateRanker().select(assessments).index == 1


def test_settings_keep_default_and_accept_verified_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings().generation_mode is GenerationMode.SINGLE_STAGE
    monkeypatch.setenv("GENERATION_MODE", "verified_plan_draft")
    monkeypatch.setenv("DRAFT_CANDIDATE_COUNT", "3")
    settings = Settings.from_env()
    assert settings.generation_mode is GenerationMode.VERIFIED_PLAN_DRAFT
    assert settings.draft_candidate_count == 3


def test_candidate_count_range_is_enforced() -> None:
    with pytest.raises(ValueError):
        GenerationService(SequenceProvider(), candidate_count=4)


def test_public_generate_contract_and_legacy_alias_are_unchanged() -> None:
    service = GenerationService(
        MockLLMProvider(),
        generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2,
    )
    app.dependency_overrides[get_generation_service] = lambda: service
    try:
        response = TestClient(app).post("/generate", json={
            "message": "Please confirm the scope.",
            "scenario": "general", "channel": "chat", "tone": "professional",
            "goal": "Request scope confirmation", "recipient": "manager", "language": "en",
        })
    finally:
        app.dependency_overrides.pop(get_generation_service, None)
    assert response.status_code == 200
    assert set(response.json()) == {
        "draft", "analysis", "transformation", "warnings", "ready_to_send"
    }


def test_safe_observability_contains_no_content_or_prompts() -> None:
    provider = SequenceProvider(plan(), candidate(), candidate())
    service = GenerationService(provider, generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT)
    asyncio.run(service.generate(request()))
    assert set(service.last_verified_metrics) == {
        "generation_mode", "retrieved_example_count", "candidate_count",
        "candidates_rejected", "selected_candidate_index", "correction_used",
        "validation_failure_categories", "semantic_verification_failure_categories",
        "provider_call_count", "total_latency_ms",
        "proposed_risk_flag_count", "retained_risk_flag_count",
        "dropped_risk_flag_count", "risk_flag_drop_reasons",
        "plan_patch_changed_paths", "plan_patch_preserved_paths",
        "candidates_same_semantic_reason",
    }
    serialized = json.dumps(service.last_verified_metrics)
    assert request().raw_response not in serialized

import asyncio
from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import (
    PlanPatch,
    SemanticCheck,
    SemanticIssue,
    SemanticRelationComponents,
    SemanticState,
    SemanticVerificationResult,
)
from backend.app.services.communication_plan_validator import CommunicationPlanValidator
from backend.app.services.examples import MockExampleRetriever
from backend.app.services.generation_service import GenerationService
from backend.app.services.plan_patch import PlanPatchService
from backend.app.services.semantic_verifier import LLMSemanticVerifier
from backend.tests.test_verified_plan_draft import (
    SequenceProvider,
    candidate,
    plan,
    request,
)


def patch(**changes: object) -> PlanPatch:
    value = {
        "target_field": "recipient_actions.0.source_evidence",
        "operation": "replace",
        "replacement_value": "confirm the scope",
        "source_evidence": "confirm the scope",
        "safe_reason": "repair only invalid action evidence",
    }
    value.update(changes)
    return PlanPatch.model_validate(value)


def ambiguous_result() -> SemanticVerificationResult:
    components = SemanticRelationComponents(
        subject="user",
        relation="refuses",
        object="extra work",
        condition="scope is confirmed",
        timing="until",
        negation=True,
    )
    return SemanticVerificationResult(
        checks=[
            SemanticCheck(
                name="boundary_preservation",
                state="ambiguous",
                affected_field="boundaries.0",
            )
        ],
        issues=[
            SemanticIssue(
                category="semantic_verification_ambiguous",
                direction="plan_to_draft",
                affected_field="boundaries.0",
                expected_meaning="bounded expected relation",
                actual_meaning="bounded observed relation",
                severity="warning",
                safe_reason="semantic_verification_ambiguous",
                diagnostic_classification="valid_paraphrase",
                expected_components=components,
                observed_components=components,
            )
        ],
    )


def apply(value: PlanPatch, *, allowed_target: str | None = None):
    return PlanPatchService(CommunicationPlanValidator()).apply(
        request(),
        plan(),
        value,
        allowed_target=allowed_target or value.target_field,
    )


def test_plan_patch_changes_only_invalid_field_and_preserves_other_fields_exactly() -> None:
    original = plan()
    invalid = original.model_copy(deep=True)
    invalid.recipient_actions[0].source_evidence = "bad grounding"
    result = PlanPatchService(CommunicationPlanValidator()).apply(
        request(), invalid, patch(),
        allowed_target="recipient_actions.0.source_evidence",
    )
    before = original.model_dump(mode="json")
    after = result.plan.model_dump(mode="json")
    assert after == before
    assert result.changed_paths == ("recipient_actions.0.source_evidence",)
    assert "boundaries" in result.preserved_paths


def test_required_action_survives_source_evidence_repair() -> None:
    invalid = plan().model_copy(deep=True)
    invalid.recipient_actions[0].source_evidence = "unsupported"
    result = PlanPatchService(CommunicationPlanValidator()).apply(
        request(), invalid, patch(),
        allowed_target="recipient_actions.0.source_evidence",
    )
    assert result.plan.recipient_action_requirement.value == "required"
    assert len(result.plan.recipient_actions) == 1
    assert result.plan.recipient_actions[0].required_in_draft is True


def test_unrelated_patch_and_valid_boundary_removal_are_rejected() -> None:
    with pytest.raises(InvalidModelResponseError, match="plan_patch_unrelated_field"):
        apply(
            patch(
                target_field="boundaries.0",
                operation="remove",
                replacement_value=None,
            ),
            allowed_target="recipient_actions.0.source_evidence",
        )


def test_patch_cannot_promote_received_message_content() -> None:
    incoming = request(received_message="The vendor caused the delay.")
    value = patch(
        target_field="confirmed_facts",
        operation="add",
        replacement_value={
            "subject": "vendor",
            "relation": "caused",
            "object": "delay",
            "qualifiers": [],
            "source_evidence": "vendor caused the delay",
        },
        source_evidence="vendor caused the delay",
    )
    with pytest.raises(InvalidModelResponseError, match="plan_patch_evidence_mismatch"):
        PlanPatchService(CommunicationPlanValidator()).apply(
            incoming, plan(), value, allowed_target="confirmed_facts"
        )


@pytest.mark.parametrize(
    ("verdict", "state", "severity"),
    [
        ("entails", SemanticState.PASS, None),
        ("contradicts", SemanticState.FAIL, "hard_failure"),
        ("reassigns", SemanticState.FAIL, "hard_failure"),
        ("insufficient_evidence", SemanticState.AMBIGUOUS, "warning"),
    ],
)
def test_bounded_ambiguity_verdict_mapping(
    verdict: str, state: SemanticState, severity: str | None
) -> None:
    provider = SequenceProvider()
    provider.generate_structured = AsyncMock(
        return_value=__import__(
            "backend.app.models.internal",
            fromlist=["SemanticAmbiguityDecision"],
        ).SemanticAmbiguityDecision.model_validate({
            "check_name": "boundaries.0",
            "verdict": verdict,
            "affected_component": "relation",
            "safe_reason": "bounded verdict",
        })
    )
    resolved = asyncio.run(
        LLMSemanticVerifier(provider).resolve_ambiguous(ambiguous_result())
    )
    assert resolved.checks[0].state is state
    assert (resolved.issues[0].severity if resolved.issues else None) == severity
    payload = provider.generate_structured.await_args.kwargs["user_prompt"]
    assert "raw_response" not in payload
    assert "received_message" not in payload
    assert "draft" not in payload


class StaticVerifier:
    def __init__(self, result: SemanticVerificationResult) -> None:
        self.result = result
        self.calls = 0

    async def verify(self, *args: object, **kwargs: object) -> SemanticVerificationResult:
        self.calls += 1
        return deepcopy(self.result)


class ResolvingVerifier:
    def __init__(self, result: SemanticVerificationResult) -> None:
        self.result = result
        self.calls = 0

    async def resolve_ambiguous(
        self, result: SemanticVerificationResult
    ) -> SemanticVerificationResult:
        assert result.has_ambiguous
        self.calls += 1
        return deepcopy(self.result)


def passed_result() -> SemanticVerificationResult:
    return SemanticVerificationResult(
        checks=[
            SemanticCheck(
                name="boundary_preservation",
                state="pass",
                affected_field="boundaries.0",
            )
        ],
        issues=[],
    )


def test_ambiguous_candidate_uses_verifier_before_selection_or_correction() -> None:
    deterministic = StaticVerifier(ambiguous_result())
    resolver = ResolvingVerifier(passed_result())
    provider = SequenceProvider(plan(), candidate(), candidate(), candidate())
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2,
        example_retriever=MockExampleRetriever(),
        semantic_verifier=deterministic,
        llm_semantic_verifier=resolver,
    )
    result = asyncio.run(service.generate(request()))
    assert result.draft == candidate().draft
    assert deterministic.calls == 2
    assert resolver.calls == 2
    assert len(provider.calls) == 3
    assert service.last_verified_metrics["correction_used"] is False


def test_unresolved_ambiguity_does_not_trigger_candidate_correction() -> None:
    provider = SequenceProvider(plan(), candidate(), candidate(), candidate())
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2,
        semantic_verifier=StaticVerifier(ambiguous_result()),
    )
    with pytest.raises(InvalidModelResponseError, match="semantic_verification_ambiguous"):
        asyncio.run(service.generate(request()))
    assert len(provider.calls) == 3


def test_hard_deterministic_failure_is_never_sent_to_ambiguity_verifier() -> None:
    hard = SemanticVerificationResult(
        checks=[
            SemanticCheck(
                name="unsupported_commitment",
                state="fail",
                affected_field="draft.body",
            )
        ],
        issues=[
            SemanticIssue(
                category="unsupported_commitment",
                direction="draft_to_plan",
                affected_field="draft.body",
                expected_meaning="no future commitment",
                actual_meaning="future commitment",
                severity="hard_failure",
                safe_reason="unsupported_commitment",
            )
        ],
    )
    resolver = ResolvingVerifier(passed_result())
    provider = SequenceProvider(plan(), candidate(), candidate(), candidate())
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2,
        semantic_verifier=StaticVerifier(hard),
        llm_semantic_verifier=resolver,
    )
    with pytest.raises(InvalidModelResponseError):
        asyncio.run(service.generate(request()))
    assert resolver.calls == 0
    assert len(provider.calls) == 4
    assert service.last_verified_metrics["correction_used"] is True
    assert service.last_verified_metrics["candidates_same_semantic_reason"] is True


def test_retrieval_can_be_disabled_without_removing_pipeline() -> None:
    provider = SequenceProvider(plan(), candidate(), candidate())
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        candidate_count=2,
        example_retriever=MockExampleRetriever(),
    )
    asyncio.run(service.generate(request()))
    assert service.last_verified_metrics["retrieved_example_count"] == 0

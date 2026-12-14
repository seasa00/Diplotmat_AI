import json
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from backend.app.core.exceptions import ApplicationError, InvalidModelResponseError
from backend.app.core.config import GenerationMode
from backend.app.models.internal import (
    AnchorClassificationBatch,
    AnchorRewriteCandidate,
    CommunicationPlan,
    DraftCandidate,
    DraftOnlyOutput,
    DraftGenerationResult,
    EditPlan,
    ExtractionResult,
    InsertUnitPatch,
    PlanPatch,
    PreservationMode,
    ReplaceUnitPatch,
    SemanticVerificationResult,
    SubjectPatch,
    RewriteContract,
    RewriteUnitType,
)
from backend.app.models.examples import RetrievedExample
from backend.app.models.diagnostics import SanitizedRelationComponents
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse, MessageAnalysis, ReadyToSend
from backend.app.models.responses import Draft
from backend.app.services.llm.base import LLMProvider
from backend.app.services.prompt_builder import PromptBuilder
from backend.app.services.relation_validator import RelationValidator
from backend.app.services.response_validator import ResponseValidator
from backend.app.services.communication_plan_validator import CommunicationPlanValidator
from backend.app.services.examples import ExampleRetriever, MockExampleRetriever
from backend.app.services.semantic_verifier import (
    DeterministicSemanticVerifier,
    SemanticVerifier,
)
from backend.app.services.candidate_ranker import CandidateAssessment, CandidateRanker
from backend.app.services.plan_patch import PlanPatchService
from backend.app.services.anchor_extractor import AnchorExtractor
from backend.app.services.anchor_validator import AnchorRewriteValidator
from backend.app.services.edit_rewrite import EditPlanValidator


T = TypeVar("T", bound=BaseModel)


@dataclass
class VerifiedPlanDraftMetrics:
    generation_mode: str = "verified_plan_draft"
    retrieved_example_count: int = 0
    candidate_count: int = 0
    candidates_rejected: int = 0
    selected_candidate_index: int | None = None
    correction_used: bool = False
    validation_failure_categories: tuple[str, ...] = ()
    semantic_verification_failure_categories: tuple[str, ...] = ()
    provider_call_count: int = 0
    total_latency_ms: float = 0.0
    sanitized_candidate_diagnostics: tuple[dict[str, object], ...] = ()
    risk_flag_provenance: tuple[dict[str, object], ...] = ()
    proposed_risk_flag_count: int = 0
    retained_risk_flag_count: int = 0
    dropped_risk_flag_count: int = 0
    risk_flag_drop_reasons: tuple[str, ...] = ()
    plan_patch_changed_paths: tuple[str, ...] = ()
    plan_patch_preserved_paths: tuple[str, ...] = ()
    candidates_same_semantic_reason: bool = False


class GenerationService:
    def __init__(
        self,
        provider: LLMProvider,
        prompt_builder: PromptBuilder | None = None,
        response_validator: ResponseValidator | None = None,
        relation_validator: RelationValidator | None = None,
        generation_mode: GenerationMode = GenerationMode.SINGLE_STAGE,
        example_retriever: ExampleRetriever | None = None,
        semantic_verifier: SemanticVerifier | None = None,
        llm_semantic_verifier: SemanticVerifier | None = None,
        candidate_ranker: CandidateRanker | None = None,
        communication_plan_validator: CommunicationPlanValidator | None = None,
        plan_patch_service: PlanPatchService | None = None,
        candidate_count: int = 2,
        enable_sanitized_evaluation_artifacts: bool = False,
        anchor_extractor: AnchorExtractor | None = None,
        anchor_validator: AnchorRewriteValidator | None = None,
        anchor_candidate_count: int = 1,
    ) -> None:
        if not 1 <= candidate_count <= 3:
            raise ValueError("candidate_count must be between 1 and 3")
        if not 1 <= anchor_candidate_count <= 2:
            raise ValueError("anchor_candidate_count must be between 1 and 2")
        self._provider = provider
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._response_validator = response_validator or ResponseValidator()
        self._relation_validator = relation_validator or RelationValidator()
        self._generation_mode = generation_mode
        self._example_retriever = example_retriever or MockExampleRetriever()
        self._semantic_verifier = semantic_verifier or DeterministicSemanticVerifier()
        self._llm_semantic_verifier = llm_semantic_verifier
        self._candidate_ranker = candidate_ranker or CandidateRanker()
        self._plan_validator = communication_plan_validator or CommunicationPlanValidator()
        self._plan_patch_service = plan_patch_service or PlanPatchService(
            self._plan_validator
        )
        self._candidate_count = candidate_count
        self._enable_diagnostics = enable_sanitized_evaluation_artifacts
        self._anchor_extractor = anchor_extractor or AnchorExtractor()
        self._anchor_validator = anchor_validator or AnchorRewriteValidator(
            enable_sanitized_evaluation_artifacts=(
                enable_sanitized_evaluation_artifacts
            )
        )
        self._anchor_candidate_count = anchor_candidate_count
        self._edit_plan_validator = EditPlanValidator()
        self.last_verified_metrics: dict[str, object] | None = None
        self.last_anchor_metrics: dict[str, object] | None = None

    async def generate(self, request: GenerateRequest) -> GenerateResponse:
        if self._generation_mode is GenerationMode.SINGLE_STAGE:
            return await self._generate_single_stage(request)
        if self._generation_mode is GenerationMode.TWO_STAGE:
            return await self._generate_two_stage(request)
        if self._generation_mode is GenerationMode.VERIFIED_PLAN_DRAFT:
            return await self._generate_verified_plan_draft(request)
        if self._generation_mode is GenerationMode.ANCHOR_REWRITE:
            return await self._generate_anchor_rewrite(request)
        if self._generation_mode is GenerationMode.EDIT_REWRITE:
            return await self._generate_edit_rewrite(request)
        raise RuntimeError("Unsupported generation mode")

    async def _generate_edit_rewrite(
        self, request: GenerateRequest
    ) -> GenerateResponse:
        source_plan = self._edit_plan_validator.source_plan(request.raw_response)
        try:
            plan = await self._provider.generate_structured(
                system_prompt=self._prompt_builder.build_edit_rewrite_system_prompt(),
                user_prompt=self._prompt_builder.build_edit_rewrite_prompt(
                    request, source_plan
                ),
                response_model=EditPlan,
                retry_allowed=False,
            )
        except InvalidModelResponseError as exc:
            if self._enable_diagnostics:
                diagnostics = getattr(exc, "sanitized_diagnostics", None)
                if isinstance(diagnostics, dict):
                    self.last_verified_metrics = {
                        "edit_rewrite_diagnostics": (diagnostics,)
                    }
                else:
                    self.last_verified_metrics = {"edit_rewrite_diagnostics": ({
                        "failure_stage": "provider_structured_output",
                        "parse_category": "unknown",
                        "http_status": None,
                        "response_content_type": None,
                        "response_length": None,
                        "pydantic_error_type": None,
                        "pydantic_error_count": 0,
                    },)}
            raise

        try:
            normalized_plan = self._edit_plan_validator.validate(
                request.raw_response, plan, request=request
            )
        except InvalidModelResponseError:
            if self._enable_diagnostics:
                self.last_verified_metrics = {
                    "edit_rewrite_diagnostics": self._edit_plan_validator.last_diagnostics
                }
            raise
        operation_counts = {
            operation_type: sum(
                operation.operation.value == operation_type
                for operation in normalized_plan.operations
            )
            for operation_type in ("keep", "delete", "replace")
        }
        self.last_verified_metrics = {
            "edit_rewrite_operation_counts": operation_counts,
            "edit_rewrite_style_accounting": (
                self._edit_plan_validator.last_style_rewrite_accounting.copy()
            ),
        }
        body = self._edit_plan_validator.assemble(normalized_plan)
        if not body:
            raise InvalidModelResponseError("edit_rewrite_empty_body")
        subject = self._edit_plan_validator.subject_for(request)
        kept = [
            (operation.replacement_text or span.text)
            for span, operation in zip(
                normalized_plan.spans, normalized_plan.operations
            )
            if operation.operation != "delete"
        ]
        removed = [
            span.text for span, operation in zip(
                normalized_plan.spans, normalized_plan.operations
            )
            if operation.operation == "delete"
        ]
        classifications = [
            self._edit_plan_validator.classify_span(span.text)
            for span in normalized_plan.spans
        ]
        kept_pairs = [
            ((operation.replacement_text or span.text), kind)
            for span, operation, kind in zip(
                normalized_plan.spans, normalized_plan.operations, classifications
            )
            if operation.operation != "delete"
        ]
        actions = [text for text, kind in kept_pairs if kind == "request"]
        boundaries = [
            span.text for span, kind in zip(normalized_plan.spans, classifications)
            if kind in {"refusal", "boundary", "condition"}
        ]
        emotions = [
            kind for kind in classifications
            if kind in {"emotional_expression", "personal_attack"}
        ]
        must_include_satisfied = all(
            self._edit_plan_validator._normalize(item)
            in self._edit_plan_validator._normalize(body)
            for item in request.must_include
        )
        must_not_say_satisfied = not any(
            self._edit_plan_validator._normalize(item)
            in self._edit_plan_validator._normalize(body)
            for item in request.must_not_say
        )
        try:
            return GenerateResponse(
                draft=Draft(subject=subject, body=body),
                analysis=MessageAnalysis(
                    emotions=emotions,
                    original_intent=(
                        request.goal
                        or "Preserve the meaning and boundaries of the original response."
                    ),
                    facts=[span.text for span, kind in zip(normalized_plan.spans, classifications)
                           if kind in {"fact", "complaint"}],
                    requested_actions=actions, boundaries=boundaries,
                    risk_flags=emotions,
                ),
                transformation={
                    "preserved_points": kept,
                    "removed_elements": removed,
                },
                warnings=[],
                ready_to_send=ReadyToSend(
                    has_clear_action=bool(actions), boundaries_preserved=bool(boundaries),
                    must_include_satisfied=must_include_satisfied,
                    must_not_say_satisfied=must_not_say_satisfied,
                    unsupported_facts_detected=False,
                    unsupported_commitments_detected=False,
                ),
            )
        except ValidationError as exc:
            raise InvalidModelResponseError("edit_rewrite_response_construction_failed") from exc

    async def _generate_anchor_rewrite(
        self, request: GenerateRequest
    ) -> GenerateResponse:
        started = time.perf_counter()
        calls = 0
        correction_used = False
        diagnostics: dict[str, object] | None = None
        contract, unresolved = self._anchor_extractor.extract_deterministic(request)
        if unresolved:
            calls += 1
            batch = await self._provider.generate_structured(
                system_prompt=self._prompt_builder.build_system_prompt(),
                user_prompt=self._prompt_builder.build_anchor_classification_prompt(
                    request, unresolved
                ),
                response_model=AnchorClassificationBatch,
                retry_allowed=False,
            )
            try:
                contract = self._anchor_extractor.merge_classifications(
                    request, contract, unresolved, batch
                )
            except InvalidModelResponseError:
                correction_used = True
                valid_before, _ = self._anchor_extractor.classification_partition(
                    request, unresolved, batch
                )
                calls += 1
                corrected = await self._provider.generate_structured(
                    system_prompt=self._prompt_builder.build_system_prompt(),
                    user_prompt=self._prompt_builder.build_anchor_classification_prompt(
                        request, unresolved
                    ) + "\nCorrect only invalid classifications; keep valid spans unchanged.",
                    response_model=AnchorClassificationBatch,
                    retry_allowed=False,
                )
                valid_after, _ = self._anchor_extractor.classification_partition(
                    request, unresolved, corrected
                )
                if any(
                    valid_after.get(span) != value
                    for span, value in valid_before.items()
                ):
                    raise InvalidModelResponseError(
                        "anchor_classification_correction_modified_valid_anchor"
                    )
                contract = self._anchor_extractor.merge_classifications(
                    request, contract, unresolved, corrected
                )

        calls += 1
        try:
            output = await self._provider.generate_structured(
                system_prompt=self._prompt_builder.build_system_prompt(),
                user_prompt=self._prompt_builder.build_anchor_rewrite_prompt(
                    request, contract
                ),
                response_model=DraftOnlyOutput,
                retry_allowed=False,
            )
        except InvalidModelResponseError as exc:
            self._store_anchor_metrics(
                calls, correction_used, started,
                initial_output_schema_status="failed",
                final_failure_category=str(exc),
            )
            raise
        candidate = AnchorRewriteCandidate(
            draft=Draft(subject=output.subject, body=output.body),
            realized_anchor_ids=[],
            removed_unit_ids=[],
        )
        try:
            candidate = self._anchor_validator.validate(
                request, contract, candidate
            )
        except InvalidModelResponseError as exc:
            if correction_used:
                self._store_anchor_metrics(
                    calls, correction_used, started,
                    final_failure_category=str(exc),
                )
                raise
            failed_unit = None
            correction_kind = "subject"
            subject_failures = {
                "email_subject_missing", "invalid_email_subject_patch",
                "email_subject_not_concise", "unsupported_subject_fact",
            }
            if str(exc) not in subject_failures:
                failed_unit = self._anchor_validator.failure_unit(exc)
                state = self._anchor_validator.last_anchor_state
                missing = list(state.missing_anchor_ids) if state else []
                if (
                    str(exc) in {
                        "required_anchor_omission", "protected_literal_missing",
                    }
                    and failed_unit
                    and missing == [failed_unit]
                ):
                    correction_kind = "insert"
                elif (
                    str(exc) in {
                        "negation_missing", "condition_missing", "timing_missing",
                    }
                    and failed_unit
                ):
                    correction_kind = "replace"
                else:
                    self._store_anchor_metrics(
                        calls, False, started,
                        final_failure_category=str(exc),
                    )
                    raise
            correction_used = True
            calls += 1
            try:
                if correction_kind == "subject":
                    candidate, diagnostics = await self._repair_email_subject(
                        request, contract, candidate, safe_reason=str(exc)
                    )
                elif correction_kind == "insert":
                    assert failed_unit is not None
                    candidate, diagnostics = await self._insert_missing_unit(
                        request, contract, candidate,
                        missing_unit_id=failed_unit, safe_reason=str(exc),
                    )
                else:
                    assert failed_unit is not None
                    candidate, diagnostics = await self._replace_draft_unit(
                        request, contract, candidate,
                        target_unit_id=failed_unit, safe_reason=str(exc),
                    )
                candidate = self._anchor_validator.validate(
                    request, contract, candidate
                )
                diagnostics["post_patch_validation_result"] = "pass"
            except Exception as patch_error:
                if diagnostics is not None:
                    diagnostics["post_patch_validation_result"] = "fail"
                self._store_anchor_metrics(
                    calls, correction_used, started,
                    correction_diagnostics=diagnostics,
                    final_failure_category=(
                        str(patch_error)
                        if isinstance(patch_error, ApplicationError)
                        else type(patch_error).__name__
                    ),
                )
                raise
        self._store_anchor_metrics(
            calls, correction_used, started,
            correction_diagnostics=diagnostics if correction_used else None,
        )
        return self._build_anchor_response(request, contract, candidate)

    async def _repair_email_subject(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
        *,
        safe_reason: str,
    ) -> tuple[AnchorRewriteCandidate, dict[str, object]]:
        original_body = candidate.draft.body
        patch = await self._provider.generate_structured(
            system_prompt=self._prompt_builder.build_system_prompt(),
            user_prompt=self._prompt_builder.build_subject_patch_prompt(
                request, contract, safe_reason=safe_reason
            ),
            response_model=SubjectPatch,
            retry_allowed=False,
        )
        if patch.safe_reason != safe_reason:
            raise InvalidModelResponseError("subject_patch_reason_mismatch")
        subject = self._anchor_validator.validate_subject_patch(
            request, contract, patch.subject
        )
        patched = candidate.model_copy(deep=True)
        patched.draft.subject = subject
        if patched.draft.body != original_body:
            raise InvalidModelResponseError("subject_patch_modified_body")
        return patched, {
            "correction_type": "SubjectPatch",
            "target_unit_id": None,
            "fields_allowed_to_change": ["draft.subject"],
            "fields_actually_changed": ["draft.subject"],
            "unrelated_field_mutation_detected": False,
        }

    async def _replace_draft_unit(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
        *,
        target_unit_id: str,
        safe_reason: str,
    ) -> tuple[AnchorRewriteCandidate, dict[str, object]]:
        start, end, current_span = self._target_body_span(
            contract, candidate, target_unit_id, safe_reason=safe_reason
        )
        patch = await self._provider.generate_structured(
            system_prompt=self._prompt_builder.build_system_prompt(),
            user_prompt=self._prompt_builder.build_replace_unit_patch_prompt(
                request, contract, target_unit_id=target_unit_id,
                current_span=current_span, safe_reason=safe_reason,
            ),
            response_model=ReplaceUnitPatch,
            retry_allowed=False,
        )
        if patch.target_unit_id != target_unit_id:
            raise InvalidModelResponseError("draft_patch_unrelated_unit")
        if patch.safe_reason != safe_reason:
            raise InvalidModelResponseError("draft_patch_reason_mismatch")
        replacement = patch.replacement_text
        target = next(
            unit for unit in contract.rewrite_units
            if unit.id == target_unit_id
        )
        self._anchor_validator.validate_draft_patch_text(
            request, contract, target, replacement
        )
        original_subject = candidate.draft.subject
        original_body = candidate.draft.body
        patched = candidate.model_copy(deep=True)
        patched.draft.body = original_body[:start] + replacement + original_body[end:]
        if patched.draft.subject != original_subject:
            raise InvalidModelResponseError("draft_patch_modified_subject")
        expected_body = original_body[:start] + replacement + original_body[end:]
        if patched.draft.body != expected_body:
            raise InvalidModelResponseError("draft_patch_modified_unrelated_span")
        return patched, {
            "correction_type": "ReplaceUnitPatch",
            "target_unit_id": target_unit_id,
            "fields_allowed_to_change": [f"draft.body:{start}-{end}"],
            "fields_actually_changed": [f"draft.body:{start}-{end}"],
            "unrelated_field_mutation_detected": False,
        }

    async def _insert_missing_unit(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
        *,
        missing_unit_id: str,
        safe_reason: str,
    ) -> tuple[AnchorRewriteCandidate, dict[str, object]]:
        state = self._anchor_validator.last_anchor_state
        if state is None or state.missing_anchor_ids != [missing_unit_id]:
            raise InvalidModelResponseError("insert_patch_missing_unit_unresolved")
        position, after_anchor_id = self._insertion_location(
            contract, candidate, missing_unit_id
        )
        patch = await self._provider.generate_structured(
            system_prompt=self._prompt_builder.build_system_prompt(),
            user_prompt=self._prompt_builder.build_insert_unit_patch_prompt(
                request, contract, missing_unit_id=missing_unit_id,
                insertion_position=position, after_anchor_id=after_anchor_id,
                safe_reason=safe_reason,
            ),
            response_model=InsertUnitPatch,
            retry_allowed=False,
        )
        if patch.missing_unit_id != missing_unit_id:
            raise InvalidModelResponseError("insert_patch_unrelated_unit")
        if patch.safe_reason != safe_reason:
            raise InvalidModelResponseError("insert_patch_reason_mismatch")
        if (
            patch.insertion_position != position
            or patch.after_anchor_id != after_anchor_id
        ):
            raise InvalidModelResponseError("insert_patch_location_mismatch")
        target = next(
            unit for unit in contract.rewrite_units
            if unit.id == missing_unit_id
        )
        self._anchor_validator.validate_draft_patch_text(
            request, contract, target, patch.insertion_text
        )
        original_subject = candidate.draft.subject
        original_body = candidate.draft.body
        if position == "body_start":
            insertion_index = 0
            prefix, suffix = "", "\n" if original_body else ""
        elif position == "body_end":
            insertion_index = len(original_body)
            prefix, suffix = "\n" if original_body else "", ""
        else:
            insertion_index = self._anchor_body_span(
                contract, candidate, after_anchor_id
            )[1]
            if (
                insertion_index
                and original_body[insertion_index - 1] in ".!?"
            ):
                insertion_index -= 1
            prefix, suffix = " ", ""
        inserted = prefix + patch.insertion_text + suffix
        patched = candidate.model_copy(deep=True)
        patched.draft.body = (
            original_body[:insertion_index]
            + inserted
            + original_body[insertion_index:]
        )
        if patched.draft.subject != original_subject:
            raise InvalidModelResponseError("insert_patch_modified_subject")
        return patched, {
            "correction_type": "InsertUnitPatch",
            "target_unit_id": missing_unit_id,
            "insertion_position": position,
            "after_anchor_id": after_anchor_id,
            "fields_allowed_to_change": [f"draft.body:{insertion_index}"],
            "fields_actually_changed": [f"draft.body:{insertion_index}"],
            "unrelated_field_mutation_detected": False,
        }

    def _target_body_span(
        self,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
        target_unit_id: str,
        *,
        safe_reason: str,
    ) -> tuple[int, int, str]:
        target = next(
            (unit for unit in contract.rewrite_units if unit.id == target_unit_id),
            None,
        )
        if target is None:
            raise InvalidModelResponseError("draft_patch_unrelated_unit")
        fields = [
            item for item in self._anchor_validator._bounded_fields(candidate)
            if item[0] == "draft.body"
        ]
        matches = [
            item for item in fields
            if self._anchor_validator._unit_matches(target, item[1])
        ]
        if not matches:
            group = next(
                (
                    members for members
                    in self._anchor_validator._anchor_groups(contract)
                    if target_unit_id in {unit.id for unit in members}
                ),
                [],
            )
            matches = [
                item for item in fields
                if any(
                    self._anchor_validator._unit_matches(unit, item[1])
                    for unit in group if unit.id != target_unit_id
                )
            ]
        if safe_reason == "duplicated_anchor" and len(matches) > 1:
            matches = [matches[-1]]
        if len(matches) != 1:
            raise InvalidModelResponseError("draft_patch_target_span_unresolved")
        _, value, start, end = matches[0]
        return start, end, value

    def _insertion_location(
        self,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
        missing_unit_id: str,
    ) -> tuple[str, str | None]:
        ids = [unit.id for unit in contract.rewrite_units]
        missing_index = ids.index(missing_unit_id)
        realized = set(self._anchor_validator.last_detected_anchor_ids)
        for anchor_id in reversed(ids[:missing_index]):
            if anchor_id in realized:
                try:
                    self._anchor_body_span(contract, candidate, anchor_id)
                except InvalidModelResponseError:
                    continue
                return "after_anchor", anchor_id
        return ("body_end", None) if candidate.draft.body else ("body_start", None)

    def _anchor_body_span(
        self,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
        anchor_id: str | None,
    ) -> tuple[int, int, str]:
        unit = next(
            (item for item in contract.rewrite_units if item.id == anchor_id),
            None,
        )
        if unit is None:
            raise InvalidModelResponseError("insert_patch_after_anchor_unresolved")
        matches = [
            (start, end, value)
            for name, value, start, end
            in self._anchor_validator._bounded_fields(candidate)
            if name == "draft.body"
            and self._anchor_validator._unit_matches(unit, value)
        ]
        if len(matches) != 1:
            raise InvalidModelResponseError("insert_patch_after_anchor_unresolved")
        return matches[0]

    def _store_anchor_metrics(
        self, calls: int, correction_used: bool, started: float,
        *, correction_diagnostics: dict[str, object] | None = None,
        initial_output_schema_status: str = "passed",
        final_failure_category: str | None = None,
    ) -> None:
        state = self._anchor_validator.last_anchor_state
        self.last_anchor_metrics = {
            "generation_mode": "anchor_rewrite",
            "provider_call_count": calls,
            "correction_used": correction_used,
            "total_latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "initial_output_schema_status": initial_output_schema_status,
            "server_anchor_state": (
                state.model_dump(mode="json") if state else None
            ),
            "correction_diagnostics": correction_diagnostics,
            "post_patch_anchor_state": (
                state.model_dump(mode="json")
                if correction_used and state else None
            ),
            "final_failure_category": final_failure_category,
        }
        if self._enable_diagnostics:
            self.last_anchor_metrics["protected_name_failure_diagnostics"] = (
                tuple(
                    self._anchor_validator.last_diagnostics.get(
                        "protected_name_failures", ()
                    )
                )
            )

    def _build_anchor_response(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
    ) -> GenerateResponse:
        facts = [
            unit.source_span for unit in contract.rewrite_units
            if unit.unit_type in {
                RewriteUnitType.FACT, RewriteUnitType.COMPLAINT,
                RewriteUnitType.CLARIFICATION, RewriteUnitType.TIMING,
            }
        ]
        actions = [
            unit.source_span for unit in contract.rewrite_units
            if unit.unit_type in {RewriteUnitType.REQUEST, RewriteUnitType.ESCALATION}
        ]
        boundaries = [
            unit.source_span for unit in contract.rewrite_units
            if unit.unit_type in {RewriteUnitType.REFUSAL, RewriteUnitType.BOUNDARY}
        ]
        removed = [
            unit.unit_type.value for unit in contract.rewrite_units
            if unit.id in candidate.removed_unit_ids
        ]
        detected_ids = set(self._anchor_validator.last_detected_anchor_ids)
        required_ids = {
            unit.id for unit in contract.rewrite_units
            if unit.preservation_mode is not PreservationMode.REMOVABLE
        }
        server_coverage_complete = required_ids <= detected_ids
        return GenerateResponse(
            draft=candidate.draft,
            analysis=MessageAnalysis(
                emotions=[],
                original_intent=request.goal,
                facts=facts,
                requested_actions=actions,
                boundaries=boundaries,
                risk_flags=removed,
            ),
            transformation={
                "preserved_points": [
                    unit.source_span for unit in contract.rewrite_units
                    if unit.id in detected_ids
                ],
                "removed_elements": removed,
            },
            warnings=[],
            ready_to_send=ReadyToSend(
                has_clear_action=server_coverage_complete and (
                    bool(actions) or request.scenario.value == "general"
                ),
                boundaries_preserved=server_coverage_complete,
                must_include_satisfied=server_coverage_complete,
                must_not_say_satisfied=server_coverage_complete,
                unsupported_facts_detected=False,
                unsupported_commitments_detected=False,
            ),
        )

    async def _generate_verified_plan_draft(
        self, request: GenerateRequest
    ) -> GenerateResponse:
        started = time.perf_counter()
        metrics = VerifiedPlanDraftMetrics()
        validation_failures: list[str] = []
        semantic_failures: list[str] = []
        system_prompt = self._prompt_builder.build_system_prompt()

        plan_prompt = self._prompt_builder.build_communication_plan_prompt(request)
        metrics.provider_call_count += 1
        plan = await self._provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=plan_prompt,
            response_model=CommunicationPlan,
        )
        metrics.provider_call_count += getattr(self._provider, "last_retry_count", 0)
        try:
            plan = self._plan_validator.validate(request, plan)
        except InvalidModelResponseError as exc:
            if getattr(self._provider, "last_retry_count", 0):
                raise
            target_field = self._safe_detail_field(exc)
            metrics.provider_call_count += 1
            patch = await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=self._prompt_builder.build_plan_patch_prompt(
                    request, plan, target_field=target_field,
                    safe_reason=str(exc),
                ),
                response_model=PlanPatch,
                retry_allowed=False,
            )
            patch_result = self._plan_patch_service.apply(
                request, plan, patch, allowed_target=target_field
            )
            plan = patch_result.plan
            metrics.plan_patch_changed_paths = patch_result.changed_paths
            metrics.plan_patch_preserved_paths = patch_result.preserved_paths

        examples = self._example_retriever.retrieve(plan, limit=3)
        retained_risk_flags = [item.flag for item in plan.risk_flags if item.flag]
        metrics.proposed_risk_flag_count = plan._proposed_risk_flag_count
        metrics.retained_risk_flag_count = len(retained_risk_flags)
        metrics.dropped_risk_flag_count = len(plan._risk_flag_drops)
        metrics.risk_flag_drop_reasons = tuple(
            item.safe_reason for item in plan._risk_flag_drops
        )
        if self._enable_diagnostics:
            metrics.risk_flag_provenance = tuple(
                item.model_dump()
                for item in self._response_validator.risk_flag_provenance(
                    request, retained_risk_flags
                )
            )
        metrics.retrieved_example_count = len(examples)
        assessments: list[CandidateAssessment] = []
        corrected_index: int | None = None
        for index in range(self._candidate_count):
            metrics.provider_call_count += 1
            try:
                candidate = await self._provider.generate_structured(
                    system_prompt=system_prompt,
                    user_prompt=self._prompt_builder.build_candidate_prompt(
                        request, plan, examples
                    ),
                    response_model=DraftCandidate,
                    retry_allowed=False,
                )
            except InvalidModelResponseError as exc:
                validation_failures.append("provider_structured_output_error")
                assessments.append(
                    CandidateAssessment(
                        index=index,
                        candidate=None,
                        verification=SemanticVerificationResult(checks=[], issues=[]),
                        application_valid=False,
                        validation_reason=str(exc),
                        failure_type="provider_structured_output_error",
                    )
                )
                continue
            assessments.append(
                await self._assess_candidate(
                    index, request, plan, candidate, examples,
                    validation_failures, semantic_failures, metrics,
                )
            )
        metrics.candidate_count = len(assessments)
        semantic_signatures = [
            tuple(sorted(issue.category for issue in item.verification.issues))
            for item in assessments if item.candidate is not None
        ]
        metrics.candidates_same_semantic_reason = (
            len(semantic_signatures) > 1
            and len(set(semantic_signatures)) == 1
        )
        selected = self._candidate_ranker.select(assessments)

        if selected is None:
            available = [item for item in assessments if item.candidate is not None]
            if any(item.verification.has_ambiguous for item in available):
                self._store_verified_metrics(
                    metrics, assessments, plan, validation_failures,
                    semantic_failures, started, corrected_index,
                )
                raise InvalidModelResponseError(
                    "semantic_verification_ambiguous",
                    validation_details=({
                        "field_path": "draft",
                        "error_type": "semantic_verification_ambiguous",
                        "issue": "unresolved",
                    },),
                )
            if not available or not all(
                self._candidate_failure_is_correctable(item) for item in available
            ):
                self._store_verified_metrics(
                    metrics, assessments, plan, validation_failures,
                    semantic_failures, started, corrected_index,
                )
                raise InvalidModelResponseError(
                    "candidate_failure_not_correctable",
                    validation_details=({
                        "field_path": "draft",
                        "error_type": "semantic_verification_failed",
                        "issue": "invalid",
                    },),
                )
            closest = self._candidate_ranker.closest(assessments)
            issue = next(
                (item for item in closest.verification.issues if item.severity == "hard_failure"),
                None,
            ) or next(iter(closest.verification.issues), None)
            safe_reason = (
                closest.validation_reason if closest.failure_type == "provider_structured_output_error"
                else issue.safe_reason if issue else closest.validation_reason or "candidate_invalid"
            )
            subject_missing = closest.validation_reason == "email_subject_missing"
            affected_field = (
                "draft.subject" if subject_missing
                else issue.affected_field if issue else "draft"
            )
            expected = (
                "required non-null email subject schema property" if subject_missing
                else issue.expected_components.model_dump()
                if issue and issue.expected_components
                else issue.expected_meaning if issue
                else "valid DraftCandidate schema and validated plan meaning"
            )
            failure_category = (
                "missing_required_subject" if subject_missing
                else issue.category if issue
                else closest.validation_reason or "candidate_invalid"
            )
            metrics.provider_call_count += 1
            metrics.correction_used = True
            corrected = await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=self._prompt_builder.build_candidate_correction_prompt(
                    request,
                    plan,
                    closest.candidate,
                    safe_reason=safe_reason,
                    affected_field=affected_field,
                    expected_meaning=expected,
                    failure_category=failure_category,
                    required_action=self._required_action_guidance(
                        plan, affected_field
                    ),
                ),
                response_model=DraftCandidate,
                retry_allowed=False,
            )
            selected = await self._assess_candidate(
                closest.index, request, plan, corrected, examples,
                validation_failures, semantic_failures, metrics,
            )
            corrected_index = closest.index
            assessments[closest.index] = selected
            if selected.hard_failure or not selected.verification.passed:
                self._store_verified_metrics(
                    metrics, assessments, plan, validation_failures,
                    semantic_failures, started, corrected_index,
                )
                raise InvalidModelResponseError(
                    safe_reason,
                    validation_details=({
                        "field_path": affected_field,
                        "error_type": "semantic_verification_failed",
                        "issue": "invalid",
                    },),
                )

        metrics.selected_candidate_index = selected.index
        self._store_verified_metrics(
            metrics, assessments, plan, validation_failures,
            semantic_failures, started, corrected_index,
        )
        assert selected.candidate is not None
        return self._build_plan_response(request, plan, selected.candidate)

    def _store_verified_metrics(
        self,
        metrics: VerifiedPlanDraftMetrics,
        assessments: list[CandidateAssessment],
        plan: CommunicationPlan,
        validation_failures: list[str],
        semantic_failures: list[str],
        started: float,
        corrected_index: int | None,
    ) -> None:
        metrics.candidates_rejected = sum(
            item.hard_failure or not item.verification.passed
            for item in assessments
        )
        metrics.validation_failure_categories = tuple(
            sorted(set(validation_failures))
        )
        metrics.semantic_verification_failure_categories = tuple(
            sorted(set(semantic_failures))
        )
        if self._enable_diagnostics:
            metrics.sanitized_candidate_diagnostics = tuple(
                self._candidate_diagnostic(
                    item, plan, corrected=item.index == corrected_index
                )
                for item in assessments
            )
        metrics.total_latency_ms = round(
            (time.perf_counter() - started) * 1000, 2
        )
        self.last_verified_metrics = asdict(metrics)
        if not self._enable_diagnostics:
            self.last_verified_metrics.pop(
                "sanitized_candidate_diagnostics", None
            )
            self.last_verified_metrics.pop("risk_flag_provenance", None)

    @staticmethod
    def _candidate_diagnostic(
        item: CandidateAssessment, plan: CommunicationPlan, *, corrected: bool
    ) -> dict[str, object]:
        candidate = item.candidate
        reasons = [issue.safe_reason[:80] for issue in item.verification.issues]
        required_ids = [
            f"recipient_actions.{index}"
            for index, action in enumerate(plan.recipient_actions)
            if action.required_in_draft
        ]
        missing_ids = [
            issue.affected_field for issue in item.verification.issues
            if issue.category == "recipient_action_retention"
        ]
        expected = [
            SanitizedRelationComponents(
                subject=f"confirmed_facts.{index}.subject",
                action_or_relation=f"confirmed_facts.{index}.relation",
                object=f"confirmed_facts.{index}.object",
                uncertainty=(
                    f"qualifier_count:{len(fact.qualifiers)}"
                    if fact.qualifiers else None
                ),
                negation=bool(re.search(r"\b(?:not|no|never)\b|ไม่", fact.source_evidence, re.I)),
            ).model_dump()
            for index, fact in enumerate(plan.confirmed_facts[:20])
        ]
        expected.extend(
            SanitizedRelationComponents(
                action_or_relation=f"boundaries.{index}.action",
                condition=f"boundaries.{index}.condition" if boundary.condition else None,
                timing=f"boundaries.{index}.timing" if boundary.timing else None,
                negation=bool(re.search(r"\b(?:not|no|never)\b|ไม่", boundary.source_evidence, re.I)),
            ).model_dump()
            for index, boundary in enumerate(
                plan.boundaries[: max(0, 20 - len(expected))]
            )
        )
        classified_issues = [
            issue for issue in item.verification.issues
            if issue.diagnostic_classification is not None
        ]
        observed = [
            SanitizedRelationComponents(
                subject=issue.affected_field,
                action_or_relation=issue.diagnostic_classification,
            ).model_dump()
            for issue in classified_issues[:20]
        ]
        return {
            "candidate_index": item.index,
            "subject_present": bool(candidate and candidate.draft.subject),
            "sentence_count": len(re.findall(r"[^.!?]+[.!?]?", candidate.draft.body)) if candidate else None,
            "normalized_semantic_claims": [check.name[:80] for check in item.verification.checks],
            "referenced_plan_item_ids": [check.affected_field[:80] for check in item.verification.checks],
            "validation_reason": (item.validation_reason or "")[:80] or None,
            "semantic_verification_reasons": reasons,
            "semantic_relation_classifications": [
                issue.diagnostic_classification for issue in classified_issues
            ],
            "expected_relation_components": expected,
            "observed_relation_components": observed,
            "structured_output_error": item.failure_type if item.failure_type == "provider_structured_output_error" else None,
            "correction_result": (
                "pass" if corrected and item.verification.passed and item.application_valid
                else "fail" if corrected else None
            ),
            "recipient_action_requirement": plan.recipient_action_requirement.value,
            "plan_recipient_action_count": len(plan.recipient_actions),
            "required_action_ids": required_ids,
            "candidate_realized_action_ids": [
                action_id for action_id in required_ids if action_id not in missing_ids
            ],
            "missing_action_ids": missing_ids,
            "action_mismatch_categories": [
                issue.actual_meaning for issue in item.verification.issues
                if issue.category == "recipient_action_retention"
            ],
            "correction_action_ids": missing_ids if corrected else [],
        }

    async def _assess_candidate(
        self,
        index: int,
        request: GenerateRequest,
        plan: CommunicationPlan,
        candidate: DraftCandidate,
        examples: list[RetrievedExample],
        validation_failures: list[str],
        semantic_failures: list[str],
        metrics: VerifiedPlanDraftMetrics,
    ) -> CandidateAssessment:
        public = self._build_plan_response(request, plan, candidate, validate=False)
        application_valid = True
        validation_reason = None
        required = plan.recipient_action_requirement.value == "required"
        try:
            self._response_validator.validate(
                request, public, action_required=False,
                required_actions_preserved=True,
            )
        except InvalidModelResponseError as exc:
            application_valid = False
            validation_reason = str(exc)
            validation_failures.append(validation_reason)
        verification = await self._semantic_verifier.verify(
            plan, candidate, retrieved_examples=examples
        )
        llm_verified = False
        if verification.has_ambiguous and self._llm_semantic_verifier is not None:
            ambiguous_count = sum(
                check.state.value == "ambiguous" for check in verification.checks
            )
            metrics.provider_call_count += min(ambiguous_count, 3)
            resolver = getattr(self._llm_semantic_verifier, "resolve_ambiguous", None)
            verification = await resolver(verification) if resolver else verification
            llm_verified = not verification.has_ambiguous
        if required and any(
            issue.category == "recipient_action_retention"
            for issue in verification.issues
        ):
            application_valid = False
            validation_reason = "clear_recipient_action_missing"
            validation_failures.append(validation_reason)
        semantic_failures.extend(issue.category for issue in verification.issues)
        return CandidateAssessment(
            index=index,
            candidate=candidate,
            verification=verification,
            application_valid=application_valid,
            validation_reason=validation_reason,
            failure_type="semantic_verification_ambiguous" if verification.has_ambiguous else None,
            llm_verified=llm_verified,
        )

    @staticmethod
    def _candidate_failure_is_correctable(item: CandidateAssessment) -> bool:
        correctable_validation = {
            None, "email_subject_missing", "clear_recipient_action_missing",
            "must_include_missing",
        }
        correctable_semantic = {
            "fact_preservation", "recipient_action_retention",
            "boundary_preservation", "must_include",
            "unsupported_commitment", "unsupported_apology",
        }
        if item.validation_reason == "email_subject_missing":
            correctable_semantic.add("language_channel")
        if item.validation_reason not in correctable_validation:
            return False
        return bool(item.verification.issues) and all(
            issue.category in correctable_semantic
            for issue in item.verification.issues
        )

    def _build_plan_response(
        self,
        request: GenerateRequest,
        plan: CommunicationPlan,
        candidate: DraftCandidate,
        *,
        validate: bool = True,
    ) -> GenerateResponse:
        boundaries = [
            " | ".join(filter(None, (
                item.action,
                f"condition: {item.condition}" if item.condition else None,
                f"timing: {item.timing}" if item.timing else None,
                f"strength: {item.strength}",
            )))
            for item in plan.boundaries
        ]
        response = GenerateResponse(
            draft=candidate.draft.model_copy(deep=True),
            analysis=MessageAnalysis(
                emotions=[],
                original_intent=(
                    f"{plan.speech_act.value}: "
                    + (
                        "; ".join(self._display_action(item) for item in plan.recipient_actions)
                        or "; ".join(boundaries) or request.goal
                    )
                ),
                facts=[self._display_fact(item) for item in plan.confirmed_facts],
                requested_actions=[
                    self._display_action(item) for item in plan.recipient_actions
                ],
                boundaries=boundaries,
                risk_flags=[item.flag for item in plan.risk_flags if item.flag],
            ),
            transformation=candidate.transformation,
            warnings=[],
        )
        if not validate:
            return response
        return self._response_validator.validate(
            request,
            response,
            action_required=plan.recipient_action_requirement.value == "required",
            required_actions_preserved=True,
        )

    @staticmethod
    def _display_action(action) -> str:
        return " | ".join(filter(None, (
            f"actor: {action.actor}",
            f"action: {action.action}",
            f"object: {action.object}",
            f"condition: {action.condition}" if action.condition else None,
            f"timing: {action.timing}" if action.timing else None,
        )))

    @staticmethod
    def _required_action_guidance(
        plan: CommunicationPlan, affected_field: str
    ) -> dict[str, object] | None:
        match = re.fullmatch(r"recipient_actions\.(\d+)", affected_field)
        if not match:
            return None
        index = int(match.group(1))
        if index >= len(plan.recipient_actions):
            return None
        action = plan.recipient_actions[index]
        if not action.required_in_draft:
            return None
        return {
            "action_id": affected_field,
            "actor": action.actor[:80],
            "action": action.action[:80],
            "object": action.object[:80],
            "condition": action.condition[:80] if action.condition else None,
            "timing": action.timing[:80] if action.timing else None,
            "affected_field": "draft.body",
        }

    @staticmethod
    def _safe_detail_field(error: InvalidModelResponseError) -> str:
        if error.validation_details:
            return str(error.validation_details[0].get("field_path", "CommunicationPlan"))
        return "CommunicationPlan"

    async def _generate_single_stage(
        self, request: GenerateRequest
    ) -> GenerateResponse:
        system_prompt = self._prompt_builder.build_system_prompt()
        user_prompt = self._prompt_builder.build_user_prompt(request)
        response = await self._provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=GenerateResponse,
        )
        try:
            return self._response_validator.validate(request, response)
        except InvalidModelResponseError as exc:
            if getattr(self._provider, "last_retry_count", 0):
                raise
            correction_prompt = (
                f"{user_prompt}\n\nYour previous response failed application "
                "validation. Return corrected JSON only, with no Markdown fence or "
                "surrounding prose. Preserve every fact, request, condition, and "
                "boundary. Do not invent facts, apologies, promises, commitments, "
                "dates, numbers, or risk flags. "
                f"{self._single_stage_correction_guidance(exc)} JSON Schema: "
                f"{json.dumps(GenerateResponse.model_json_schema(), ensure_ascii=False, separators=(',', ':'))}\n"
                f"Validation error: {exc}"
            )
            corrected = await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=correction_prompt,
                response_model=GenerateResponse,
                retry_allowed=False,
            )
            return self._response_validator.validate(request, corrected)

    async def _generate_two_stage(self, request: GenerateRequest) -> GenerateResponse:
        system_prompt = self._prompt_builder.build_system_prompt()

        extraction_prompt = self._prompt_builder.build_extraction_prompt(request)
        extraction = await self._generate_stage(
            system_prompt=system_prompt,
            prompt=extraction_prompt,
            response_model=ExtractionResult,
            validate=lambda value: self._relation_validator.validate_extraction(
                request, value
            ),
            stage="extraction",
        )

        draft_prompt = self._prompt_builder.build_draft_prompt(request, extraction)
        generated = await self._generate_stage(
            system_prompt=system_prompt,
            prompt=draft_prompt,
            response_model=DraftGenerationResult,
            validate=lambda value: self._relation_validator.validate_generation(
                extraction, value
            ),
            stage="draft",
        )

        response = GenerateResponse(
            draft=generated.draft,
            analysis=MessageAnalysis(
                emotions=extraction.emotions,
                original_intent=extraction.original_intent,
                facts=[self._display_fact(fact) for fact in extraction.atomic_facts],
                requested_actions=extraction.requested_actions,
                boundaries=extraction.boundaries,
                risk_flags=extraction.risk_flags,
            ),
            transformation=generated.transformation,
            warnings=generated.warnings,
            ready_to_send=ReadyToSend(
                has_clear_action=False,
                boundaries_preserved=False,
                must_include_satisfied=False,
                must_not_say_satisfied=False,
                unsupported_facts_detected=False,
                unsupported_commitments_detected=False,
            ),
        )
        return self._response_validator.validate(request, response)

    @staticmethod
    def _single_stage_correction_guidance(
        error: InvalidModelResponseError,
    ) -> str:
        reason = error.args[0] if error.args else None
        field, relationship = GenerationService._safe_failure_context(reason)
        context = (
            f"Affected field: {field}. Semantic relationship to preserve: "
            f"{relationship}. "
        )
        if reason == "unsupported_fact_claim":
            return context + (
                "Remove any claim or implication of a prior agreement or discussion, "
                "including 'as agreed', 'ตามข้อตกลง', and 'ตามที่ตกลงไว้', unless "
                "the source explicitly states it."
            )
        if reason == "unsupported_future_commitment":
            details = json.dumps(
                error.validation_details,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            return context + (
                "Remove the exact unsupported future commitment identified in the "
                "safe validation details below; do not replace it with another user "
                "promise or planned action. Treat received_message_external_context "
                "only as an unconfirmed external claim. Preserve the user's stated "
                "uncertainty and recipient request without confirming that claim or "
                f"creating a user commitment. Safe validation details: {details}."
            )
        return context + "Correct only the reported validation failure."

    @staticmethod
    def _safe_failure_context(reason: object) -> tuple[str, str]:
        contexts = {
            "email_subject_missing": ("draft.subject", "email output requires a subject"),
            "chat_subject_present": ("draft.subject", "chat output must not have a subject"),
            "unsupported_apology": ("draft.body", "user stance without an unauthorized apology"),
            "unsupported_future_commitment": ("draft.body", "no first-person future action without user authorization"),
            "explicit_refusal_weakened": ("draft.body", "explicit refusal modality must remain an equally firm refusal"),
            "firm_boundary_missing": ("draft.body", "firm refusal action must remain explicit"),
            "firm_boundary_weakened": ("draft.body", "firm refusal must not become temporary inability"),
            "boundary_condition_detached": ("draft.body", "boundary action, condition, and timing must remain attached"),
            "source_qualifier_missing": ("draft.body", "explicit numeric/date/amount qualifier must remain attached to its fact"),
            "causal_direction_changed": ("draft.body", "source cause, effect, and causal direction must remain unchanged"),
            "must_include_missing": ("draft.body", "every controlled required point must remain in the draft"),
            "must_not_say_present": ("draft.body", "controlled forbidden meaning must remain excluded"),
            "unclear_details_fact_missing": ("draft.body and analysis.facts", "uncertainty about requirements must remain an explicit fact"),
            "clear_recipient_action_missing": ("analysis.requested_actions", "recipient action requested by the user must remain explicit"),
            "unsupported_risk_flag": ("analysis.risk_flags", "risk flags must be backed by risky source wording"),
        }
        return contexts.get(
            str(reason),
            ("GenerateResponse", "all source facts, intent, actions, conditions, and boundaries"),
        )

    async def _generate_stage(
        self,
        *,
        system_prompt: str,
        prompt: str,
        response_model: type[T],
        validate: Callable[[T], T],
        stage: str,
    ) -> T:
        value = await self._provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=prompt,
            response_model=response_model,
        )
        try:
            return validate(value)
        except InvalidModelResponseError as exc:
            if getattr(self._provider, "last_retry_count", 0):
                raise
            correction = (
                f"{prompt}\n\nYour previous {stage} result failed relationship "
                "validation. Correct only the reported mismatch. Preserve every exact "
                "subject-relation-object-qualifier relationship, causal direction, "
                "action condition, and boundary attachment. Do not add facts. Return "
                "strict JSON only. JSON Schema: "
                f"{json.dumps(response_model.model_json_schema(), ensure_ascii=False, separators=(',', ':'))}\n"
                f"Validation error: {exc}; details: "
                f"{json.dumps(exc.validation_details, separators=(',', ':'))}"
            )
            corrected = await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=correction,
                response_model=response_model,
                retry_allowed=False,
            )
            return validate(corrected)

    @staticmethod
    def _display_fact(fact: object) -> str:
        subject = getattr(fact, "subject")
        relation = getattr(fact, "relation")
        object_ = getattr(fact, "object")
        qualifiers = getattr(fact, "qualifiers")
        suffix = f" ({'; '.join(qualifiers)})" if qualifiers else ""
        return f"{subject} {relation} {object_}{suffix}"

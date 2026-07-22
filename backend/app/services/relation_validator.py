from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import (
    AtomicFact,
    DraftGenerationResult,
    ExtractionResult,
)
from backend.app.models.requests import GenerateRequest


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _fact_signature(fact: AtomicFact) -> tuple[str, str, str, tuple[str, ...]]:
    return (
        _normalize(fact.subject),
        _normalize(fact.relation),
        _normalize(fact.object),
        tuple(_normalize(item) for item in fact.qualifiers),
    )


class RelationValidator:
    """Validates source evidence and exact fact/action/boundary relationships."""

    def validate_extraction(
        self, request: GenerateRequest, extraction: ExtractionResult
    ) -> ExtractionResult:
        source = f"{request.message} {request.goal}"
        normalized_source = _normalize(source)
        for index, fact in enumerate(extraction.atomic_facts):
            if _normalize(fact.source_evidence) not in normalized_source:
                raise InvalidModelResponseError(
                    "atomic_fact_evidence_missing",
                    validation_details=({
                        "field_path": f"atomic_facts.{index}.source_evidence",
                        "error_type": "source_mismatch",
                        "issue": "invalid",
                    },),
                )
        return extraction

    def validate_generation(
        self,
        extraction: ExtractionResult,
        generated: DraftGenerationResult,
    ) -> DraftGenerationResult:
        expected = [_fact_signature(fact) for fact in extraction.atomic_facts]
        realized = [_fact_signature(fact) for fact in generated.realized_atomic_facts]
        if realized != expected:
            issue = self._relationship_issue(expected, realized)
            raise InvalidModelResponseError(
                issue,
                validation_details=({
                    "field_path": "realized_atomic_facts",
                    "error_type": "relationship_mismatch",
                    "issue": "invalid",
                },),
            )
        if generated.realized_requested_actions != extraction.requested_actions:
            self._reject("requested_action_relationship_changed", "realized_requested_actions")
        if generated.realized_boundaries != extraction.boundaries:
            self._reject("boundary_relationship_changed", "realized_boundaries")
        return generated

    @staticmethod
    def _relationship_issue(
        expected: list[tuple[str, str, str, tuple[str, ...]]],
        realized: list[tuple[str, str, str, tuple[str, ...]]],
    ) -> str:
        if len(expected) != len(realized):
            return "atomic_fact_added_or_omitted"
        for left, right in zip(expected, realized, strict=True):
            if left[0] != right[0]:
                return "atomic_fact_subject_replaced"
            if left[1] != right[1]:
                return "atomic_fact_relation_changed"
            if left[2] != right[2]:
                return "atomic_fact_object_reassigned"
            if left[3] != right[3]:
                return "atomic_fact_qualifier_changed"
        return "atomic_fact_order_changed"

    @staticmethod
    def _reject(reason: str, field: str) -> None:
        raise InvalidModelResponseError(
            reason,
            validation_details=({
                "field_path": field,
                "error_type": "relationship_mismatch",
                "issue": "invalid",
            },),
        )

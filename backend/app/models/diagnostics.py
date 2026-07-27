from pydantic import Field

from backend.app.models.internal import InternalModel, NonEmptyText


class SanitizedRelationComponents(InternalModel):
    subject: str | None = Field(default=None, max_length=80)
    action_or_relation: str | None = Field(default=None, max_length=80)
    object: str | None = Field(default=None, max_length=80)
    cause: str | None = Field(default=None, max_length=80)
    condition: str | None = Field(default=None, max_length=80)
    timing: str | None = Field(default=None, max_length=80)
    ownership: str | None = Field(default=None, max_length=80)
    uncertainty: str | None = Field(default=None, max_length=80)
    negation: bool | None = None


class RiskFlagProvenance(InternalModel):
    risk_flag: NonEmptyText
    source_field: str | None
    bounded_source_evidence: str | None = Field(default=None, max_length=80)
    supported_by_raw_response: bool


class CandidateDiagnostic(InternalModel):
    candidate_index: int = Field(ge=0, le=2)
    subject_present: bool | None
    sentence_count: int | None = Field(default=None, ge=0, le=50)
    normalized_semantic_claims: list[str] = Field(default_factory=list, max_length=20)
    referenced_plan_item_ids: list[str] = Field(default_factory=list, max_length=30)
    validation_reason: str | None = None
    semantic_verification_reasons: list[str] = Field(default_factory=list, max_length=30)
    semantic_relation_classifications: list[str] = Field(default_factory=list, max_length=30)
    expected_relation_components: list[SanitizedRelationComponents] = Field(default_factory=list, max_length=20)
    observed_relation_components: list[SanitizedRelationComponents] = Field(default_factory=list, max_length=20)
    structured_output_error: str | None = None
    correction_result: str | None = None
    recipient_action_requirement: str | None = None
    plan_recipient_action_count: int = 0
    required_action_ids: list[str] = Field(default_factory=list, max_length=20)
    candidate_realized_action_ids: list[str] = Field(default_factory=list, max_length=20)
    missing_action_ids: list[str] = Field(default_factory=list, max_length=20)
    action_mismatch_categories: list[str] = Field(default_factory=list, max_length=20)
    correction_action_ids: list[str] = Field(default_factory=list, max_length=20)

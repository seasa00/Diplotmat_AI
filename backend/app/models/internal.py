from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from backend.app.models.responses import Draft, TransformationSummary


NonEmptyText = Annotated[str, Field(min_length=1)]


class InternalModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AtomicFact(InternalModel):
    subject: NonEmptyText
    relation: NonEmptyText
    object: NonEmptyText
    qualifiers: list[NonEmptyText] = Field(default_factory=list)
    source_evidence: NonEmptyText


class ExtractionResult(InternalModel):
    emotions: list[NonEmptyText]
    original_intent: NonEmptyText
    atomic_facts: list[AtomicFact]
    requested_actions: list[NonEmptyText]
    boundaries: list[NonEmptyText]
    risk_flags: list[NonEmptyText]


class DraftGenerationResult(InternalModel):
    draft: Draft
    transformation: TransformationSummary
    warnings: list[NonEmptyText] = Field(default_factory=list)
    realized_atomic_facts: list[AtomicFact]
    realized_requested_actions: list[NonEmptyText]
    realized_boundaries: list[NonEmptyText]


class SpeechAct(str, Enum):
    INFORM = "inform"
    REQUEST = "request"
    CLARIFY = "clarify"
    REFUSE = "refuse"
    CONDITIONALLY_ACCEPT = "conditionally_accept"
    DELAY = "delay"
    COMPLAIN = "complain"
    ESCALATE = "escalate"


class PlanBoundary(InternalModel):
    action: NonEmptyText
    condition: NonEmptyText | None = None
    timing: NonEmptyText | None = None
    strength: Literal["soft", "firm", "absolute"]
    source_evidence: NonEmptyText


class RecipientActionRequirement(str, Enum):
    REQUIRED = "required"
    OPTIONAL = "optional"
    NONE = "none"


class RecipientAction(InternalModel):
    actor: NonEmptyText
    action: NonEmptyText
    object: NonEmptyText
    condition: NonEmptyText | None = None
    timing: NonEmptyText | None = None
    source_evidence: NonEmptyText
    required_in_draft: bool


class AllowedRiskFlag(str, Enum):
    ACCUSATORY_LANGUAGE = "accusatory_language"
    PERSONAL_ATTACK = "personal_attack"
    SARCASM = "sarcasm"
    AGGRESSIVE_TONE = "aggressive_tone"
    THREAT = "threat"
    PROFANITY = "profanity"


class ProposedRiskFlag(InternalModel):
    flag: str | None = None
    source_field: str | None = None
    bounded_source_evidence: str | None = None


class RiskFlagDrop(InternalModel):
    proposed_index: int = Field(ge=0)
    safe_reason: Literal[
        "invalid_enum",
        "invalid_source_field",
        "missing_evidence",
        "evidence_too_long",
        "evidence_not_in_raw_response",
        "evidence_does_not_support_flag",
    ]


class CommunicationPlan(InternalModel):
    language: Literal["th", "en"]
    channel: Literal["email", "chat"]
    scenario: NonEmptyText
    speech_act: SpeechAct
    tone: NonEmptyText
    confirmed_facts: list[AtomicFact]
    external_context_claims: list[AtomicFact]
    recipient_action_requirement: RecipientActionRequirement
    recipient_actions: list[RecipientAction]
    boundaries: list[PlanBoundary]
    must_include: list[NonEmptyText]
    must_not_say: list[NonEmptyText]
    forbidden_commitments: list[NonEmptyText]
    forbidden_apologies: list[NonEmptyText]
    risk_flags: list[ProposedRiskFlag] = Field(default_factory=list)
    _risk_flag_drops: list[RiskFlagDrop] = PrivateAttr(default_factory=list)
    _proposed_risk_flag_count: int = PrivateAttr(default=0)


class PlanPatch(InternalModel):
    target_field: NonEmptyText
    operation: Literal["replace", "remove", "add"]
    replacement_value: Any = None
    source_evidence: NonEmptyText
    safe_reason: NonEmptyText


class SemanticRelationComponents(InternalModel):
    subject: str | None = Field(default=None, max_length=80)
    relation: str | None = Field(default=None, max_length=80)
    object: str | None = Field(default=None, max_length=120)
    condition: str | None = Field(default=None, max_length=80)
    timing: str | None = Field(default=None, max_length=80)
    ownership: str | None = Field(default=None, max_length=80)
    uncertainty: str | None = Field(default=None, max_length=80)
    negation: bool | None = None


class DraftCandidate(InternalModel):
    draft: Draft
    transformation: TransformationSummary

    @model_validator(mode="before")
    @classmethod
    def default_missing_candidate_arrays(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        transformation = normalized.get("transformation")
        if isinstance(transformation, dict):
            transformation = dict(transformation)
            transformation.setdefault("preserved_points", [])
            transformation.setdefault("removed_elements", [])
            normalized["transformation"] = transformation
        return normalized


class RewriteUnitType(str, Enum):
    FACT = "fact"
    REQUEST = "request"
    REFUSAL = "refusal"
    BOUNDARY = "boundary"
    CONDITION = "condition"
    TIMING = "timing"
    COMPLAINT = "complaint"
    CLARIFICATION = "clarification"
    ESCALATION = "escalation"
    EMOTIONAL_EXPRESSION = "emotional_expression"
    PERSONAL_ATTACK = "personal_attack"


class PreservationMode(str, Enum):
    EXACT = "exact"
    SEMANTIC = "semantic"
    REMOVABLE = "removable"


class RewriteUnit(InternalModel):
    id: NonEmptyText
    source_span: NonEmptyText
    unit_type: RewriteUnitType
    preservation_mode: PreservationMode
    actor: str | None = None
    action: str | None = None
    object: str | None = None
    condition: str | None = None
    timing: str | None = None
    negation: bool = False
    qualifiers: list[NonEmptyText] = Field(default_factory=list)


class ProtectedNameAnchor(InternalModel):
    id: NonEmptyText
    value: NonEmptyText


class RewriteContract(InternalModel):
    language: Literal["th", "en"]
    channel: Literal["email", "chat"]
    scenario: NonEmptyText
    rewrite_units: list[RewriteUnit]
    protected_literals: list[NonEmptyText]
    protected_names: list[ProtectedNameAnchor] = Field(default_factory=list)
    must_include: list[NonEmptyText]
    must_not_say: list[NonEmptyText]
    forbidden_additions: list[NonEmptyText]


class AnchorClassification(InternalModel):
    source_span: NonEmptyText
    unit_type: RewriteUnitType
    preservation_mode: PreservationMode
    actor: str | None = None
    action: str | None = None
    object: str | None = None
    condition: str | None = None
    timing: str | None = None
    negation: bool = False
    qualifiers: list[NonEmptyText] = Field(default_factory=list)


class AnchorClassificationBatch(InternalModel):
    classifications: list[AnchorClassification]


class AnchorRewriteCandidate(InternalModel):
    draft: Draft
    realized_anchor_ids: list[NonEmptyText]
    removed_unit_ids: list[NonEmptyText]


class DraftOnlyOutput(InternalModel):
    subject: str | None = None
    body: NonEmptyText


class TextSpan(InternalModel):
    id: NonEmptyText
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    text: NonEmptyText


class EditOperationType(str, Enum):
    KEEP = "keep"
    DELETE = "delete"
    REPLACE = "replace"


class EditOperation(InternalModel):
    span_id: NonEmptyText
    operation: EditOperationType
    replacement_text: str | None = None
    # Used only for server-required Thai style rewrites. It is never exposed by
    # the public response or persisted in diagnostics.
    conservative_replacement_text: str | None = None


class EditPlan(InternalModel):
    spans: list[TextSpan]
    operations: list[EditOperation]


class AnchorServerState(InternalModel):
    realized_anchor_ids: list[NonEmptyText]
    missing_anchor_ids: list[NonEmptyText]
    duplicated_anchor_ids: list[NonEmptyText]
    removed_unit_ids: list[NonEmptyText]
    non_removable_omitted_ids: list[NonEmptyText]
    protected_literals_preserved: bool
    refusal_preserved: bool
    action_condition_timing_preserved: bool
    unsupported_additions: list[NonEmptyText]


class SubjectPatch(InternalModel):
    subject: NonEmptyText = Field(max_length=120)
    safe_reason: NonEmptyText


class ReplaceUnitPatch(InternalModel):
    operation: Literal["replace"]
    target_unit_id: NonEmptyText
    replacement_text: NonEmptyText = Field(max_length=1000)
    safe_reason: NonEmptyText


class InsertUnitPatch(InternalModel):
    operation: Literal["insert"]
    missing_unit_id: NonEmptyText
    insertion_position: Literal["body_start", "body_end", "after_anchor"]
    after_anchor_id: str | None = None
    insertion_text: NonEmptyText = Field(max_length=1000)
    safe_reason: NonEmptyText


class SemanticIssue(InternalModel):
    category: NonEmptyText
    direction: Literal["plan_to_draft", "draft_to_plan"]
    affected_field: NonEmptyText
    expected_meaning: NonEmptyText
    actual_meaning: NonEmptyText
    severity: Literal["warning", "error", "hard_failure"]
    safe_reason: NonEmptyText
    diagnostic_classification: Literal[
        "omission",
        "subject_reassignment",
        "ownership_change",
        "relation_change",
        "qualifier_loss",
        "valid_paraphrase",
        "unavailable",
    ] | None = None
    expected_components: SemanticRelationComponents | None = None
    observed_components: SemanticRelationComponents | None = None


class SemanticState(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    AMBIGUOUS = "ambiguous"


class SemanticCheck(InternalModel):
    name: NonEmptyText
    state: SemanticState
    affected_field: NonEmptyText = "draft"

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_passed(cls, value: object) -> object:
        if isinstance(value, dict) and "state" not in value and "passed" in value:
            value = dict(value)
            value["state"] = "pass" if value.pop("passed") else "fail"
        return value

    @property
    def passed(self) -> bool:
        return self.state is SemanticState.PASS


class SemanticVerificationResult(InternalModel):
    checks: list[SemanticCheck]
    issues: list[SemanticIssue]

    @property
    def passed(self) -> bool:
        return (
            all(check.state is SemanticState.PASS for check in self.checks)
            and not any(issue.severity in {"error", "hard_failure"} for issue in self.issues)
        )

    @property
    def has_hard_failure(self) -> bool:
        return any(issue.severity == "hard_failure" for issue in self.issues)

    @property
    def has_ambiguous(self) -> bool:
        return any(check.state is SemanticState.AMBIGUOUS for check in self.checks)


class AmbiguityVerdict(str, Enum):
    ENTAILS = "entails"
    CONTRADICTS = "contradicts"
    OMITS = "omits"
    REASSIGNS = "reassigns"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class SemanticAmbiguityDecision(InternalModel):
    check_name: NonEmptyText
    verdict: AmbiguityVerdict
    affected_component: Literal[
        "subject", "relation", "object", "condition", "timing",
        "ownership", "uncertainty", "negation", "multiple",
    ]
    safe_reason: NonEmptyText

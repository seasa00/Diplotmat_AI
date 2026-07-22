from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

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

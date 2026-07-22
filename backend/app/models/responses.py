from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


NonEmptyText = Annotated[str, Field(min_length=1)]


class ResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Draft(ResponseModel):
    subject: NonEmptyText | None = None
    body: NonEmptyText


class MessageAnalysis(ResponseModel):
    emotions: list[NonEmptyText]
    original_intent: NonEmptyText
    facts: list[NonEmptyText]
    requested_actions: list[NonEmptyText]
    boundaries: list[NonEmptyText]
    risk_flags: list[NonEmptyText]


class TransformationSummary(ResponseModel):
    preserved_points: list[NonEmptyText]
    removed_elements: list[NonEmptyText]


class ReadyToSend(ResponseModel):
    has_clear_action: bool
    boundaries_preserved: bool
    must_include_satisfied: bool
    must_not_say_satisfied: bool
    unsupported_facts_detected: bool
    unsupported_commitments_detected: bool


class GenerateResponse(ResponseModel):
    draft: Draft
    analysis: MessageAnalysis
    transformation: TransformationSummary
    warnings: list[NonEmptyText] = Field(default_factory=list)
    ready_to_send: ReadyToSend = Field(
        default_factory=lambda: ReadyToSend(
            has_clear_action=False,
            boundaries_preserved=False,
            must_include_satisfied=False,
            must_not_say_satisfied=False,
            unsupported_facts_detected=False,
            unsupported_commitments_detected=False,
        )
    )

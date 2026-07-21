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


class GenerateResponse(ResponseModel):
    draft: Draft
    analysis: MessageAnalysis
    transformation: TransformationSummary
    warnings: list[NonEmptyText] = Field(default_factory=list)

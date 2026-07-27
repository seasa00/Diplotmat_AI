from typing import Literal

from pydantic import ConfigDict

from backend.app.models.internal import CommunicationPlan, Draft, InternalModel, NonEmptyText


class ApprovedExample(InternalModel):
    model_config = ConfigDict(extra="forbid")
    id: NonEmptyText
    language: Literal["th", "en"]
    channel: Literal["email", "chat"]
    scenario: NonEmptyText
    speech_act: NonEmptyText
    boundary_strength: Literal["none", "soft", "firm", "absolute"]
    has_external_context: bool
    communication_plan: CommunicationPlan
    approved_draft: Draft
    approval_status: Literal["approved", "draft", "rejected"]


class RetrievedExample(InternalModel):
    example: ApprovedExample
    similarity_score: float

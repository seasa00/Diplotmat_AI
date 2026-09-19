from enum import Enum
from typing import Annotated

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


ControlledPoint = Annotated[str, Field(min_length=1, max_length=500)]


class Channel(str, Enum):
    EMAIL = "email"
    CHAT = "chat"


class Tone(str, Enum):
    DIPLOMATIC = "diplomatic"
    PROFESSIONAL = "professional"
    FIRM = "firm"
    FINAL_WARNING = "final_warning"
    SOFT = "soft"
    BALANCED = "balanced"


class DeliveryStyle(str, Enum):
    SOFT = "soft"
    BALANCED = "balanced"
    FIRM = "firm"


class Recipient(str, Enum):
    CLIENT = "client"
    MANAGER = "manager"
    COWORKER = "coworker"
    EMPLOYEE = "employee"
    INSTRUCTOR = "instructor"
    VENDOR = "vendor"
    OTHER = "other"


class Language(str, Enum):
    THAI = "th"
    ENGLISH = "en"


class Scenario(str, Enum):
    GENERAL = "general"
    UNCLEAR_REQUIREMENTS = "unclear_requirements"
    DECLINE_EXTRA_WORK = "decline_extra_work"
    LATE_PAYMENT = "late_payment"
    DEADLINE_CONFLICT = "deadline_conflict"
    REPEATED_REVISIONS = "repeated_revisions"
    COMPLAINT_RESPONSE = "complaint_response"
    ESCALATION = "escalation"


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    received_message: str | None = Field(default=None, max_length=5000)
    raw_response: str = Field(
        min_length=1,
        max_length=5000,
        validation_alias=AliasChoices("raw_response", "message"),
    )
    scenario: Scenario = Scenario.GENERAL
    must_include: list[ControlledPoint] = Field(default_factory=list, max_length=20)
    must_not_say: list[ControlledPoint] = Field(default_factory=list, max_length=20)
    channel: Channel
    tone: Tone = Tone.BALANCED
    goal: str = Field(default="", max_length=500)
    recipient: Recipient
    language: Language

    @property
    def message(self) -> str:
        """Compatibility accessor for existing internal safeguards."""
        return self.raw_response

    @property
    def edit_rewrite_delivery_style(self) -> DeliveryStyle:
        """Map legacy tones to the balanced edit-rewrite delivery style."""
        if self.tone is Tone.SOFT:
            return DeliveryStyle.SOFT
        if self.tone is Tone.FIRM:
            return DeliveryStyle.FIRM
        return DeliveryStyle.BALANCED

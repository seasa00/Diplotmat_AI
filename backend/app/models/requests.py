from enum import Enum

from pydantic import BaseModel, Field


class Channel(str, Enum):
    EMAIL = "email"
    CHAT = "chat"


class Tone(str, Enum):
    DIPLOMATIC = "diplomatic"
    PROFESSIONAL = "professional"
    FIRM = "firm"
    FINAL_WARNING = "final_warning"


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


class GenerateRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    channel: Channel
    tone: Tone
    goal: str = Field(min_length=1, max_length=500)
    recipient: Recipient
    language: Language


"""Opt-in offline/evaluation service; intentionally absent from the API factory."""
import json
import re

from pydantic import BaseModel, ConfigDict

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import Channel, GenerateRequest, Language
from backend.app.models.responses import Draft, GenerateResponse, MessageAnalysis, TransformationSummary
from backend.app.services.direct_rewrite_semantics import validate_semantics
from backend.app.services.edit_rewrite import _has_hostility, _DATE_TIME
from backend.app.services.llm.base import LLMProvider


class StructuredDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: Draft

SYSTEM_PROMPT = """Write a message that the USER will send to the recipient.
raw_response is the user's intended reply and the sole authority for facts,
criticism, requests, refusals, conditions, numbers, deadlines and boundaries.
received_message is what the OTHER PERSON said: context only. Never answer as
that person or adopt their requests, deadlines or promises as the user's position.
Ground intent privately, then rewrite the complete message. Do not output reasoning.
Return only StructuredDraft JSON with draft.subject and draft.body.
Preserve every substantive fact, actor, number, date, deadline, request, condition
and boundary. Keep an explicit refusal equally definite, and preserve inability
separately when both appear. Keep a permanent refusal permanent. Preserve ambiguity.
Remove insults, profanity, sarcasm, threats and rhetorical hostility entirely.
Reframe blame as a neutral statement of the same problem, or organize existing
facts, prerequisites and authorized actions in a clearer order. Keep legitimate
criticism and responsibility. Do not turn a complaint into an unsupported request,
a prerequisite into a promise, or an investigation into a promise to fix the issue.
Never add an apology, agreement, benefit, action, commitment, deadline, cause or
fact. Do not invent names or placeholders. Preserve the user's pronoun. Never use
alternatives like ผม/ดิฉัน or ครับ/ค่ะ.
Thai: use contemporary workplace Thai with natural sentence rhythm and phrasing.
Keep terms like Requirement when natural. Avoid bureaucratic wording, repeated
politeness particles and routine greetings. Use forms of address supported by the source.
English: use natural professional English in the original speaker's voice.
Email has a concise subject and natural body. Chat has null subject and concise body.

Delivery style changes emphasis and structure as well as wording:
- Soft: relationship-oriented, tactful and cooperative. Lead with a shared task or
  a courteous request when supported. State boundaries indirectly but unambiguously.
  Avoid invented benefits or commitments.
- Balanced (default): put the facts first, then prerequisites and any authorized
  workflow steps in order. Be concise, polished and professional. Avoid repetition
  and omit next steps the user did not authorize.
- Firm: foreground explicit boundaries and conditions. Be respectful and direct,
  with minimal hedging. Keep the supporting facts and requests.

Balanced style reference for rhythm and workflow sequence:
งานส่วนนี้ผ่านการแก้ไขมาแล้ว 4 รอบครับ
รบกวนช่วยสรุป Requirement ทั้งหมดให้ชัดเจนก่อนนะครับ
เมื่อได้ข้อสรุปเรียบร้อยแล้ว
ผมจะเริ่มดำเนินการแก้ไขในรอบถัดไปให้ครับ
The final line illustrates a next step only when the source explicitly authorizes
it. A refusal to revise until requirements are clear does not by itself authorize
a promise to revise later. Carry over no facts, actors or actions from examples.

Three styles for one source with no promise to resume:
Raw: ผมแก้ไป 4 รอบแล้ว สั่งงานกันไม่รู้เรื่องเลย ช่วยสรุป Requirement ให้ชัดเจนด้วย ถ้ายังไม่ชัดผมจะไม่แก้ต่อ
Soft: รบกวนช่วยสรุป Requirement ให้ชัดเจนหน่อยนะครับ ผมแก้ไปแล้ว 4 รอบ ระหว่างที่ยังไม่ได้ข้อสรุป ผมขอพักการแก้ไขไว้ก่อนครับ
Balanced: ผมแก้ไปแล้ว 4 รอบครับ รบกวนช่วยสรุป Requirement ให้ชัดเจนก่อน ระหว่างนี้ผมจะยังไม่แก้ต่อครับ
Firm: ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปเรื่อง Requirement ที่ชัดเจนครับ ผมแก้ไปแล้ว 4 รอบ ขอให้ช่วยสรุป Requirement ให้ชัดเจนครับ
"""


def build_user_prompt(request: GenerateRequest) -> str:
    language = "Thai (ภาษาไทย)" if request.language is Language.THAI else "English"
    payload = {
        "output_language_mandatory": language,
        "speaker": "the user who wrote raw_response",
        "recipient": request.recipient.value,
        "channel": request.channel.value,
        "delivery_style": request.edit_rewrite_delivery_style.value,
        "received_message_context_only": request.received_message,
        "raw_response_authoritative": request.raw_response,
        "desired_outcome_context_only": request.goal,
        "must_include_from_raw_response_only": request.must_include,
        "must_not_say": request.must_not_say,
    }
    return (f"Write the USER'S outgoing {request.channel.value} in {language}. "
            f"Use {request.edit_rewrite_delivery_style.value} delivery. "
            "The body must be in the selected language. Do not answer the user. "
            "Return only draft.subject and draft.body.\n"
            + json.dumps(payload, ensure_ascii=False))


_NUMBER = re.compile(r"(?<!\w)\d+(?:[.,:/-]\d+)*(?!\w)")
_APOLOGY = re.compile(r"\b(?:sorry|apologize|apologise)\b|ขอโทษ|ขออภัย", re.I)
_COMMITMENT = re.compile(r"\b(?:I|we) (?:will|shall) (?!not\b|need\b)|\b(?:I'll|we'll) (?!need\b)|(?:สัญญา|ยินดีดำเนินการ)", re.I)
_PLACEHOLDER = re.compile(r"\[[^]]+\]|ผม/ดิฉัน|ครับ/ค่ะ|นะคะ/นะครับ", re.I)


def validate_draft(request: GenerateRequest, candidate: StructuredDraft) -> None:
    subject, body = candidate.draft.subject, candidate.draft.body
    draft = " ".join(filter(None, (subject, body)))
    source = request.raw_response
    if (request.channel is Channel.CHAT and subject is not None) or (request.channel is Channel.EMAIL and not subject):
        raise InvalidModelResponseError("direct_channel_contract")
    if _PLACEHOLDER.search(draft) or _has_hostility(draft):
        raise InvalidModelResponseError("direct_placeholder_or_hostility")
    if request.language is Language.THAI and not re.search(r"[ก-๙]", body):
        raise InvalidModelResponseError("direct_wrong_language")
    if request.language is Language.ENGLISH and re.search(r"[ก-๙]", body):
        raise InvalidModelResponseError("direct_wrong_language")
    if ("ผม" in source and "ผม" not in body) or (re.search(r"\bI\b", source) and not re.search(r"\bI\b", body)):
        raise InvalidModelResponseError("direct_speaker_changed")
    source_numbers = {value.replace(",", "") for value in _NUMBER.findall(source)}
    draft_numbers = {value.replace(",", "") for value in _NUMBER.findall(draft)}
    if source_numbers != draft_numbers:
        raise InvalidModelResponseError("direct_numeric_mismatch")
    if set(_DATE_TIME.findall(source.casefold())) != set(_DATE_TIME.findall(draft.casefold())):
        raise InvalidModelResponseError("direct_deadline_mismatch")
    if _APOLOGY.search(draft) and not _APOLOGY.search(source):
        raise InvalidModelResponseError("direct_unsupported_apology")
    if _COMMITMENT.search(draft) and not _COMMITMENT.search(source):
        raise InvalidModelResponseError("direct_unsupported_commitment")
    validate_semantics(source, body, draft, request.language)
    for item in request.must_include:
        if item.casefold() not in draft.casefold():
            raise InvalidModelResponseError("direct_must_include_missing")
    for item in request.must_not_say:
        if item.casefold() in draft.casefold():
            raise InvalidModelResponseError("direct_must_not_say_present")


class DirectRewriteExperiment:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    async def generate(self, request: GenerateRequest) -> GenerateResponse:
        candidate = await self.provider.generate_structured(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_user_prompt(request),
            response_model=StructuredDraft,
            retry_allowed=False,
        )
        candidate = StructuredDraft.model_validate(candidate.model_dump())
        validate_draft(request, candidate)
        return GenerateResponse(
            draft=candidate.draft,
            analysis=MessageAnalysis(emotions=[], original_intent=request.raw_response,
                                     facts=[], requested_actions=[], boundaries=[], risk_flags=[]),
            transformation=TransformationSummary(preserved_points=[], removed_elements=[]),
            warnings=["Experimental rewrite. Review meaning and commitments before sending."],
        )

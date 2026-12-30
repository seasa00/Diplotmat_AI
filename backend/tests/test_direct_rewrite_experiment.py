import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.responses import Draft
from backend.app.services.direct_rewrite_experiment import (
    DirectRewriteExperiment, StructuredDraft, build_user_prompt,
)
from backend.tests.test_response_validator import request


def generate(raw: str, body: str, *, subject: str | None = None,
             language: str = "en", channel: str = "chat", tone: str = "balanced",
             received_message: str | None = None):
    provider = SimpleNamespace(generate_structured=AsyncMock(
        return_value=StructuredDraft(draft=Draft(subject=subject, body=body))))
    spec = request(raw_response=raw, language=language, channel=channel,
                   tone=tone, received_message=received_message, goal="")
    return provider, spec


def test_thai_email_language_speaker_and_one_call() -> None:
    provider, spec = generate("ผมแก้ไป 4 รอบแล้ว ผมจะไม่แก้ต่อ", "ผมแก้ไปแล้ว 4 รอบครับ ผมจะไม่แก้ต่อ",
                              subject="ขอพักการแก้ไข", language="th", channel="email",
                              received_message="ช่วยแก้ให้เสร็จพรุ่งนี้")
    result = asyncio.run(DirectRewriteExperiment(provider).generate(spec))
    assert result.draft.subject == "ขอพักการแก้ไข"
    assert "Thai (ภาษาไทย)" in build_user_prompt(spec)
    assert "received_message_context_only" in build_user_prompt(spec)
    provider.generate_structured.assert_awaited_once()
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False
    assert provider.generate_structured.await_args.kwargs["response_model"] is StructuredDraft


@pytest.mark.parametrize(("raw", "body", "reason"), [
    ("ผมจะไม่รับงานเพิ่ม", "I will not accept more work.", "direct_wrong_language"),
    ("I will not accept more work.", "You will not accept more work.", "direct_speaker_changed"),
    ("ผมจะไม่รับงานเพิ่ม", "ดิฉันจะไม่รับงานเพิ่ม", "direct_speaker_changed"),
    ("I cannot finish tonight. I will not accept extra work.", "I cannot finish tonight.", "direct_refusal_missing"),
    ("I cannot finish tonight. I will not accept extra work.", "I will not accept extra work.", "direct_inability_missing"),
    ("I cannot finish tonight. I will not accept extra work.", "I cannot finish tonight. I won't be able to take on extra work.", "direct_refusal_weakened"),
    ("I will not start until you confirm the scope.", "I will not start. Please confirm the scope.", "direct_condition_missing"),
    ("I need $15000.", "I need $14000.", "direct_numeric_mismatch"),
    ("I need the brief clarified.", "I will clarify the brief.", "direct_unsupported_commitment"),
    ("I need the brief clarified.", "Sorry, I need the brief clarified.", "direct_unsupported_apology"),
    ("I need the brief clarified.", "I need the brief clarified, idiot.", "direct_placeholder_or_hostility"),
    ("ผมขอข้อมูลเพิ่มเติม", "ผม/ดิฉันขอข้อมูลเพิ่มเติม", "direct_placeholder_or_hostility"),
])
def test_essential_rejections(raw: str, body: str, reason: str) -> None:
    provider, spec = generate(raw, body, language="th" if any("ก" <= c <= "๙" for c in raw) else "en")
    with pytest.raises(InvalidModelResponseError, match=reason):
        asyncio.run(DirectRewriteExperiment(provider).generate(spec))
    provider.generate_structured.assert_awaited_once()


def test_refusal_and_inability_can_coexist() -> None:
    provider, spec = generate("I cannot finish tonight. I will not accept extra work.",
                              "I cannot finish tonight, and I will not accept extra work.")
    assert asyncio.run(DirectRewriteExperiment(provider).generate(spec)).draft.body


def test_need_is_not_a_promise() -> None:
    provider, spec = generate("The order number is missing. Please provide it before I investigate.",
                              "I'll need the order number before I investigate.")
    assert asyncio.run(DirectRewriteExperiment(provider).generate(spec)).draft.body


def test_channel_subject_contract() -> None:
    provider, spec = generate("Please clarify the brief.", "Please clarify the brief.", subject="Brief")
    with pytest.raises(InvalidModelResponseError, match="direct_channel_contract"):
        asyncio.run(DirectRewriteExperiment(provider).generate(spec))


def test_default_generation_path_is_separate() -> None:
    from backend.app.core.config import GenerationMode
    from backend.app.services.generation_service import GenerationService
    provider, _ = generate("Please clarify the brief.", "Please clarify the brief.")
    assert GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)._generation_mode is GenerationMode.EDIT_REWRITE


@pytest.mark.parametrize("tone", ["soft", "balanced", "firm"])
def test_reframing_prompt_selects_distinct_styles(tone: str) -> None:
    import json

    provider, spec = generate("ผมจะไม่รับงานเพิ่ม", "ผมจะไม่รับงานเพิ่มครับ",
                              language="th", tone=tone)
    asyncio.run(DirectRewriteExperiment(provider).generate(spec))

    prompts = provider.generate_structured.await_args.kwargs
    settings = json.loads(prompts["user_prompt"].split("\n", 1)[1])
    assert settings["delivery_style"] == tone
    assert settings["raw_response_authoritative"] == spec.raw_response
    system = prompts["system_prompt"]
    assert "- Soft: relationship-oriented" in system
    assert "- Balanced (default): put the facts first" in system
    assert "- Firm: foreground explicit boundaries" in system
    assert """งานส่วนนี้ผ่านการแก้ไขมาแล้ว 4 รอบครับ
รบกวนช่วยสรุป Requirement ทั้งหมดให้ชัดเจนก่อนนะครับ
เมื่อได้ข้อสรุปเรียบร้อยแล้ว
ผมจะเริ่มดำเนินการแก้ไขในรอบถัดไปให้ครับ""" in system
    assert "only when the source explicitly authorizes" in system

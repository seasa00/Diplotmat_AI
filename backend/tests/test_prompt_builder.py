import json

from backend.app.models.requests import GenerateRequest
from backend.app.services.prompt_builder import PromptBuilder


def latest_thai_request() -> GenerateRequest:
    return GenerateRequest(
        message="จะไม่แก้ให้แล้ว งานก็สั่งไม่รู้เรื่อง เงินก็ยังไม่จ่าย",
        channel="email",
        tone="firm",
        goal="ขอให้ชี้แจงขอบเขตงานและชำระเงินก่อนแก้ไขเพิ่มเติม",
        recipient="client",
        language="th",
    )


def test_user_prompt_preserves_latest_thai_example_and_settings() -> None:
    prompt = PromptBuilder().build_user_prompt(latest_thai_request())
    payload = json.loads(prompt.split("\n", maxsplit=1)[1])

    assert payload == {
        "received_message_external_context": None,
        "raw_response": "จะไม่แก้ให้แล้ว งานก็สั่งไม่รู้เรื่อง เงินก็ยังไม่จ่าย",
        "scenario": "general",
        "must_include": [],
        "must_not_say": [],
        "channel": "email",
        "recipient": "client",
        "tone": "firm",
        "desired_outcome": "ขอให้ชี้แจงขอบเขตงานและชำระเงินก่อนแก้ไขเพิ่มเติม",
        "output_language": "th",
    }


def test_system_prompt_guards_against_observed_live_output_failures() -> None:
    prompt = PromptBuilder().build_system_prompt().lower()

    required_rules = (
        "never invent or imply dates",
        "file was attached",
        "never insert placeholders",
        "do not add an apology",
        "preserve every explicit fact, request, objection, condition, and boundary",
        "keep it out of the draft",
        "clear, grammatical, actionable warning",
        "for chat, set subject to null",
        "no unsupported facts, promises, apologies, placeholders",
        "preserve explicit refusals",
        "currently unable",
        "as previously discussed",
        "ตามที่ตกลงไว้",
        "actual newline characters",
        "accusatory_language",
        "not facts, delays, refusals, boundaries",
    )
    for rule in required_rules:
        assert rule in prompt


def test_two_stage_prompts_separate_extraction_from_drafting() -> None:
    from backend.app.models.internal import ExtractionResult

    builder = PromptBuilder()
    extraction_prompt = builder.build_extraction_prompt(latest_thai_request())
    assert "Do not draft a message" in extraction_prompt
    assert "subject, relation, object, qualifiers" in extraction_prompt

    ledger = ExtractionResult.model_validate({
        "emotions": [], "original_intent": "ขอความชัดเจน",
        "atomic_facts": [{"subject": "คำสั่งงาน", "relation": "ไม่ชัดเจน", "object": "รายละเอียด", "qualifiers": [], "source_evidence": "งานก็สั่งไม่รู้เรื่อง"}],
        "requested_actions": ["ชี้แจงขอบเขตงาน"], "boundaries": ["ไม่แก้ไขจนกว่าจะชี้แจง"], "risk_flags": ["accusatory_language"],
    })
    draft_prompt = builder.build_draft_prompt(latest_thai_request(), ledger)
    assert "fact_ledger is the sole authority" in draft_prompt
    assert "raw_message_for_tone_only" in draft_prompt

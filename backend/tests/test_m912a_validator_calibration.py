import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.responses import Draft
from backend.app.services.direct_rewrite_experiment import StructuredDraft, validate_draft
from backend.tests.test_response_validator import request
from evaluation.m912a_validator_replay import replay


@pytest.mark.parametrize(("raw", "body", "language"), [
    (
        "I cannot complete the schedule today. I refuse to take on another task.",
        "Unfortunately, I am unable to complete the schedule today, and won’t accept another task.",
        "en",
    ),
    (
        "ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "ผมจะยังไม่ส่งเอกสารจนกว่าจะได้รับหลักฐานครับ",
        "th",
    ),
    (
        "คุณยังไม่ได้ส่งเอกสาร ผมจะไม่รับงานเพิ่ม",
        "คุณยังไม่ส่งเอกสารครับ ผมจะยังไม่รับงานเพิ่ม",
        "th",
    ),
    (
        "ผมทำงานนี้ไม่ทันวันจันทร์ และจะไม่รับงานเพิ่มในสัปดาห์นี้",
        "ผมไม่สามารถทำงานนี้ให้เสร็จทันวันจันทร์ได้ และในสัปดาห์นี้ผมจะไม่รับงานเพิ่ม",
        "th",
    ),
    (
        "งานยังไม่ชัดเจน ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ",
        "รบกวนช่วยสรุปขอบเขตให้ชัดเจนก่อนนะครับ ระหว่างนี้ผมขอพักการแก้ไขครับ",
        "th",
    ),
    (
        "ผมยังต้องวางแผน รบกวนแจ้งว่าต้องแก้อีกกี่รอบครับ",
        "ผมยังต้องวางแผน รบกวนแจ้งว่าต้องแก้อีกกี่รอบครับ",
        "th",
    ),
    (
        "The tracking number is missing. Please provide it before I investigate.",
        "Please send the tracking number. I need it to begin the investigation.",
        "en",
    ),
])
def test_preserves_supported_paraphrases(raw, body, language):
    validate_draft(request(raw_response=raw, language=language, channel="chat"),
                   StructuredDraft(draft=Draft(body=body)))


@pytest.mark.parametrize(("raw", "body", "language", "reason"), [
    (
        "I cannot complete the schedule today. I will not accept more work.",
        "I cannot complete the schedule today, but you will not accept more work.",
        "en", "direct_boundary_actor_changed",
    ),
    (
        "I cannot complete the schedule today. I will not accept more work.",
        "I cannot complete the schedule, and will not accept more work today.",
        "en", "direct_boundary_timing_changed",
    ),
    (
        "I cannot finish the schedule tonight. I will not accept any additional work.",
        "I cannot finish the schedule. I will not accept any additional work.",
        "en", "direct_boundary_timing_changed",
    ),
    (
        "I cannot finish by Friday.",
        "I cannot finish after Friday.",
        "en", "direct_boundary_timing_changed",
    ),
    (
        "ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "ผมจะยังไม่ส่งเอกสารจนกว่าจะไม่ได้รับหลักฐาน",
        "th", "direct_boundary_condition_changed",
    ),
    (
        "I will not start until you confirm the scope.",
        "I will not start until the scope is clear.",
        "en", "direct_boundary_condition_changed",
    ),
    (
        "ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "ผมจะยังไม่ส่งเอกสารจนกว่าจะได้รับเงินครับ",
        "th", "direct_boundary_condition_changed",
    ),
    (
        "ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ",
        "ผมจะยังไม่แก้ต่อจนกว่าจะได้รับเงิน",
        "th", "direct_boundary_condition_changed",
    ),
    (
        "ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "ผมจะยังไม่สามารถส่งเอกสารได้จนกว่าจะได้รับหลักฐาน",
        "th", "direct_refusal_weakened",
    ),
    (
        "ผมตรวจสอบต่อไม่ได้ ข้อมูลยังไม่ครบ",
        "ผมจะไม่ตรวจสอบต่อ ข้อมูลยังไม่ครบ",
        "th", "direct_inability_missing",
    ),
    (
        "ผมตรวจสอบต่อไม่ได้ ข้อมูลยังไม่ครบ",
        "ผมยังไม่ได้รับเอกสารและข้อมูลยังไม่ครบ",
        "th", "direct_inability_missing",
    ),
    (
        "ข้อมูลยังไม่ครบ ผมไม่สามารถตรวจสอบต่อได้",
        "ข้อมูลยังไม่ครบ ผมไม่สามารถตรวจสอบและแก้ไขปัญหาได้",
        "th", "direct_boundary_action_scope_changed",
    ),
    (
        "คุณยังไม่ได้ส่งหลักฐาน ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "ผมยังไม่ได้รับหลักฐาน ผมจะยังไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "th", "direct_fact_or_actor_missing",
    ),
    (
        "ผมตรวจสอบต่อไม่ได้เพราะข้อมูลยังไม่ครบ",
        "ผมไม่สามารถตรวจสอบต่อได้",
        "th", "direct_fact_or_actor_missing",
    ),
    (
        "อย่ามาโยนภาระให้ผม ผมจะไม่รับเวรแทน",
        "ผมจะไม่รับเวรแทนครับ อย่ามาโยนภาระให้ผม",
        "th", "direct_placeholder_or_hostility",
    ),
    (
        "ผมจะไม่รับเวรแทน กรุณาแจ้งหัวหน้าทีมเอง",
        "ผมจะไม่รับเวรแทนครับ",
        "th", "direct_requested_action_missing",
    ),
    (
        "ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน",
        "ผมจะไม่ส่งเอกสารจนกว่าจะได้รับหลักฐาน กรุณาส่งหลักฐานโดยเร็ว",
        "th", "direct_unsupported_urgency",
    ),
    (
        "Please provide the order number before I investigate.",
        "Please provide the order number. I will investigate when I have it.",
        "en", "direct_unsupported_commitment",
    ),
])
def test_rejects_semantic_regressions(raw, body, language, reason):
    with pytest.raises(InvalidModelResponseError, match=reason):
        validate_draft(request(raw_response=raw, language=language, channel="chat"),
                       StructuredDraft(draft=Draft(body=body)))


def test_full_offline_replay_matches_clear_editorial_labels():
    rows = replay()
    assert len(rows) == 66
    assert sum(before is None for _, _, _, before, _ in rows) == 44
    assert sum(label == "schema_invalid" for _, _, label, _, _ in rows) == 1
    assert all(after == "schema_validation_failed" for _, _, label, _, after in rows if label == "schema_invalid")
    assert all(after is None for _, _, label, _, after in rows if label == "usable")
    assert all(after is not None for _, _, label, _, after in rows if label == "material")

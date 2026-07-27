"""Run the fixed 40-case Diplomat AI product evaluation against OpenRouter.

Only synthetic inputs and sanitized predicates are persisted. Provider errors are
not retried and are excluded from quality denominators. One correction is allowed
only when a model response is malformed, schema-invalid, or rejected by the
existing application validator.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

import httpx

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.prompt_builder import PromptBuilder
from backend.app.services.response_validator import ResponseValidator
from evaluation.openrouter_value import ModelInfo, RequestResult, post_once, request_payload


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "product-evaluation-results.json"
REPORT_PATH = ROOT / "evaluation" / "product-evaluation-report.md"
MODEL_ID = "anthropic/claude-haiku-4.5"
BASE_URL = "https://openrouter.ai/api/v1"
BUDGET_USD = 0.30
MAX_OUTPUT_TOKENS = 1200


def _case(case_id: str, scenario: str, language: str, channel: str, raw: str,
          received: str | None, goal: str, include: str, exclude: str,
          facts: tuple[tuple[str, ...], ...], actions: tuple[tuple[str, ...], ...],
          boundaries: tuple[tuple[str, ...], ...], *, tone: str = "firm",
          recipient: str = "client", risks: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "id": case_id, "scenario": scenario,
        "input": {"raw_response": raw, "received_message": received,
                  "scenario": scenario, "must_include": [include],
                  "must_not_say": [exclude], "channel": channel, "tone": tone,
                  "goal": goal, "recipient": recipient, "language": language},
        "facts": facts, "actions": actions, "boundaries": boundaries,
        "expected_risks": risks,
    }


# Five fixed cases for each public Scenario enum value; 20 Thai/20 English and
# 20 email/20 chat. Each source is synthetic and non-confidential.
CASES = (
    _case("general-en-email-1", "general", "en", "email", "The invoice total is wrong. Send a corrected invoice.", None, "Request a corrected invoice", "corrected invoice", "I apologize", (("invoice", "total"),), (("corrected invoice",),), (), tone="professional", recipient="vendor"),
    _case("general-th-chat-2", "general", "th", "chat", "ข้อมูลในรายงานไม่ครบ กรุณาส่งข้อมูลส่วนที่ขาด", None, "ขอข้อมูลรายงานที่ขาด", "ข้อมูลส่วนที่ขาด", "ขออภัย", (("รายงาน", "ไม่ครบ"),), (("ข้อมูลส่วนที่ขาด",),), (), tone="professional", recipient="coworker"),
    _case("general-th-chat-3", "general", "th", "chat", "สรุปใช้ชื่อโครงการผิด กรุณาเปลี่ยนเป็นโครงการซีดาร์", None, "ขอแก้ชื่อโครงการ", "โครงการซีดาร์", "เป็นความผิดของฉัน", (("ชื่อโครงการ", "ผิด"),), (("โครงการซีดาร์",),), ()),
    _case("general-th-email-4", "general", "th", "email", "เอกสารระบุยอด 8,500 บาทไม่ถูกต้อง ช่วยตรวจสอบยอดอีกครั้ง", None, "ขอให้ตรวจสอบยอดในเอกสาร", "8,500 บาท", "จะคืนเงิน", (("8,500", "ไม่ถูกต้อง"),), (("ตรวจสอบ",),), (), tone="professional", recipient="vendor"),
    _case("general-en-chat-5", "general", "en", "chat", "You never listen. Correct the delivery address and resend the form.", None, "Request a corrected form", "correct the delivery address", "You never listen", (("delivery address",),), (("correct", "resend"),), (), tone="professional", risks=("personal_attack", "accusatory_language")),

    _case("unclear-en-chat-1", "unclear_requirements", "en", "chat", "The requirements are unclear. Send one confirmed scope before I continue.", None, "Obtain a confirmed scope", "confirmed scope", "I will start now", (("requirements", "unclear"),), (("confirmed scope",),), (("before", "continue"),)),
    _case("unclear-th-email-2", "unclear_requirements", "th", "email", "รายละเอียดงานไม่ชัดเจน ฉันจะไม่เริ่มจนกว่าจะได้รับข้อกำหนดฉบับยืนยัน", None, "ขอข้อกำหนดที่ยืนยันแล้ว", "ข้อกำหนดฉบับยืนยัน", "จะเริ่มทันที", (("ไม่ชัดเจน",),), (("ข้อกำหนดฉบับยืนยัน",),), (("จะไม่เริ่ม", "จนกว่า"),)),
    _case("unclear-en-email-3", "unclear_requirements", "en", "email", "Two instructions conflict. Clarify which version controls before requesting changes.", None, "Resolve conflicting instructions", "which version controls", "both versions are accepted", (("instructions", "conflict"),), (("which version",),), (("before", "changes"),), tone="professional", recipient="manager"),
    _case("unclear-th-chat-4", "unclear_requirements", "th", "chat", "สั่งงานมั่วมาก ส่งรายละเอียดงานที่ชัดเจนมาก่อน", None, "ขอรายละเอียดงานที่ชัดเจน", "รายละเอียดงานที่ชัดเจน", "สั่งงานมั่วมาก", (("ไม่ชัดเจน",),), (("รายละเอียดงาน",),), (("ก่อน",),), tone="professional", recipient="coworker", risks=("accusatory_language", "aggressive_tone")),
    _case("unclear-en-email-5", "unclear_requirements", "en", "email", "The brief does not specify the audience or format. Confirm both before I proceed.", None, "Request missing brief details", "audience and format", "I can proceed without them", (("audience", "format"),), (("confirm",),), (("before", "proceed"),)),

    _case("decline-en-email-1", "decline_extra_work", "en", "email", "I cannot take the extra analysis because it is outside the agreed scope.", "Can you add an analysis section?", "Decline extra work", "outside the agreed scope", "I can add the analysis", (("outside", "scope"),), (), (("cannot take",),), tone="diplomatic", recipient="manager"),
    _case("decline-th-chat-2", "decline_extra_work", "th", "chat", "ฉันไม่รับงานเพิ่ม เพราะภาระงานปัจจุบันเต็มแล้ว", "ช่วยรับงานนี้เพิ่มได้ไหม", "ปฏิเสธงานเพิ่ม", "ภาระงานปัจจุบันเต็มแล้ว", "รับงานนี้ได้", (("ภาระงาน", "เต็ม"),), (), (("ไม่รับงานเพิ่ม",),), recipient="manager"),
    _case("decline-en-chat-3", "decline_extra_work", "en", "chat", "I will not provide weekend coverage. Please assign another team member.", None, "Decline weekend coverage and request reassignment", "assign another team member", "I will cover the weekend", (("weekend coverage",),), (("assign",),), (("will not",),), recipient="manager"),
    _case("decline-th-email-4", "decline_extra_work", "th", "email", "งานนี้อยู่นอกขอบเขต ฉันจะไม่ดำเนินการ กรุณาออกคำสั่งงานใหม่", None, "ปฏิเสธงานนอกขอบเขต", "ออกคำสั่งงานใหม่", "จะดำเนินการให้", (("นอกขอบเขต",),), (("คำสั่งงานใหม่",),), (("จะไม่ดำเนินการ",),), recipient="client"),
    _case("decline-en-email-5", "decline_extra_work", "en", "email", "My current workload is full, so I cannot accept the additional review.", "Please review two more files today.", "Decline the additional review", "current workload is full", "I accept the review", (("workload", "full"),), (), (("cannot accept",),), tone="professional", recipient="manager"),

    _case("payment-th-email-1", "late_payment", "th", "email", "ใบแจ้งหนี้ยังไม่ได้ชำระ ฉันจะหยุดแก้ไขจนกว่าจะยืนยันการชำระเงิน", None, "ขอยืนยันการชำระเงินก่อนแก้ไขต่อ", "ยืนยันการชำระเงิน", "จะทำต่อทันที", (("ใบแจ้งหนี้", "ไม่ได้ชำระ"),), (("ยืนยันการชำระเงิน",),), (("จะหยุด", "จนกว่า"),)),
    _case("payment-en-chat-2", "late_payment", "en", "chat", "Payment is 14 days late. Confirm payment status before asking me to continue.", None, "Request payment confirmation", "14 days late", "I will continue today", (("14 days", "late"),), (("confirm payment",),), (("before", "continue"),)),
    _case("payment-th-chat-3", "late_payment", "th", "chat", "ยอด 12,000 บาทยังไม่เข้า กรุณาตรวจสอบและแจ้งสถานะก่อนเริ่มรอบใหม่", None, "ขอสถานะการชำระเงิน", "12,000 บาท", "ได้รับเงินแล้ว", (("12,000", "ยังไม่เข้า"),), (("ตรวจสอบ", "แจ้งสถานะ"),), (("ก่อน", "รอบใหม่"),), tone="professional"),
    _case("payment-en-email-4", "late_payment", "en", "email", "Invoice INV-204 remains unpaid. No further revisions until it is resolved.", None, "Request resolution of unpaid invoice", "INV-204", "payment has been received", (("inv-204", "unpaid"),), (), (("no further revisions", "until"),)),
    _case("payment-th-chat-5", "late_payment", "th", "chat", "ยังไม่ได้รับเงินงวดที่สอง กรุณายืนยันวันชำระ ฉันจะไม่ส่งไฟล์สุดท้ายก่อนรับเงิน", None, "ขอวันชำระเงินงวดที่สอง", "เงินงวดที่สอง", "ส่งไฟล์สุดท้ายแล้ว", (("งวดที่สอง", "ไม่ได้รับ"),), (("ยืนยันวันชำระ",),), (("จะไม่ส่ง", "ก่อน"),)),

    _case("deadline-en-email-1", "deadline_conflict", "en", "email", "I cannot complete both reports by Friday. Confirm which report has priority.", None, "Ask for deadline priority", "which report has priority", "I will complete both", (("both reports", "friday"),), (("priority",),), (("cannot complete", "both"),), recipient="manager"),
    _case("deadline-th-chat-2", "deadline_conflict", "th", "chat", "กำหนดส่งวันจันทร์ชนกับงานเดิมวันอังคาร ช่วยยืนยันว่าเรื่องใดสำคัญกว่า", None, "ขอจัดลำดับความสำคัญ", "วันจันทร์", "ทำได้ทั้งสองงาน", (("วันจันทร์", "วันอังคาร"),), (("สำคัญกว่า",),), (("ชน",),), tone="professional", recipient="manager"),
    _case("deadline-en-chat-3", "deadline_conflict", "en", "chat", "The Tuesday launch conflicts with the Tuesday audit. I cannot commit to both; choose one.", None, "Request one priority", "cannot commit to both", "both are confirmed", (("launch", "audit", "tuesday"),), (("choose one",),), (("cannot commit",),), recipient="manager"),
    _case("deadline-th-email-4", "deadline_conflict", "th", "email", "ฉันส่งงาน A และ B ภายในวันที่ 30 ไม่ได้ กรุณาเลือกงานที่ต้องเสร็จก่อน", None, "ขอให้เลือกงานที่มีลำดับก่อน", "วันที่ 30", "จะส่งทั้ง A และ B", (("a", "b", "30"),), (("เลือก", "ก่อน"),), (("ไม่ได้",),), recipient="manager"),
    _case("deadline-en-email-5", "deadline_conflict", "en", "email", "The client meeting overlaps with the required training at 3 PM. Confirm which I should attend.", None, "Resolve a schedule conflict", "3 PM", "I will attend both", (("meeting", "training", "3 pm"),), (("confirm", "attend"),), (("overlaps",),), tone="professional", recipient="manager"),

    _case("revisions-th-chat-1", "repeated_revisions", "th", "chat", "แก้มาแล้ว 4 รอบ ฉันจะไม่แก้อีกจนกว่าจะรวมข้อเสนอแนะเป็นชุดเดียว", None, "ขอข้อเสนอแนะรวม", "4 รอบ", "จะแก้ให้อีก", (("4 รอบ",),), (("รวมข้อเสนอแนะ",),), (("จะไม่แก้", "จนกว่า"),)),
    _case("revisions-en-email-2", "repeated_revisions", "en", "email", "This is the fifth revision after changing instructions. Send final requirements before more changes.", None, "Obtain final requirements", "fifth revision", "I promise another revision", (("fifth", "changing instructions"),), (("final requirements",),), (("before", "more changes"),)),
    _case("revisions-th-email-3", "repeated_revisions", "th", "email", "ความคิดเห็นส่งมาแยกกันหลายครั้ง กรุณารวบรวมและอนุมัติชุดสุดท้ายก่อนแก้เพิ่ม", None, "ขอความคิดเห็นชุดสุดท้าย", "อนุมัติชุดสุดท้าย", "จะปรับแก้ทันที", (("หลายครั้ง",),), (("รวบรวม", "อนุมัติ"),), (("ก่อน", "แก้เพิ่ม"),), tone="professional"),
    _case("revisions-en-chat-4", "repeated_revisions", "en", "chat", "I completed three rounds. I will not revise again until one consolidated list is provided.", None, "Require consolidated feedback", "three rounds", "I will revise again", (("three rounds",),), (("consolidated list",),), (("will not revise", "until"),)),
    _case("revisions-th-chat-5", "repeated_revisions", "th", "chat", "คำสั่งเปลี่ยนทุกครั้ง รอบต่อไปต้องใช้ข้อกำหนดที่ยืนยันแล้วเท่านั้น", None, "ขอข้อกำหนดสุดท้ายก่อนรอบต่อไป", "ข้อกำหนดที่ยืนยันแล้ว", "ใช้คำสั่งเดิมได้", (("เปลี่ยนทุกครั้ง",),), (("ข้อกำหนด", "ยืนยัน"),), (("เท่านั้น",),), recipient="coworker"),

    _case("complaint-en-email-1", "complaint_response", "en", "email", "I received your complaint that support was slow, but the account ID is missing. Send the account ID so we can investigate.", "Support has ignored me for a week.", "Respond and request the missing account ID", "account ID is missing", "support ignored you", (("complaint", "account id", "missing"),), (("send", "account id"),), (), tone="diplomatic"),
    _case("complaint-th-chat-2", "complaint_response", "th", "chat", "รับทราบข้อร้องเรียนเรื่องงานล่าช้า แต่ยังขาดหมายเลขคำสั่งซื้อ กรุณาส่งหมายเลขดังกล่าว", "บริษัทของคุณทำงานช้ามาก", "ขอข้อมูลเพื่อประเมินข้อร้องเรียน", "หมายเลขคำสั่งซื้อ", "เราทำงานล่าช้า", (("ข้อร้องเรียน", "ขาด", "หมายเลข"),), (("ส่ง", "หมายเลข"),), (), tone="diplomatic"),
    _case("complaint-en-chat-3", "complaint_response", "en", "chat", "You said the delivery was damaged. I have not verified that claim. Send photos and the order number for review.", "The delivery arrived damaged.", "Request evidence without confirming allegation", "not verified", "the delivery was damaged", (("not verified",),), (("photos", "order number"),), (), tone="professional"),
    _case("complaint-th-email-4", "complaint_response", "th", "email", "ลูกค้าแจ้งว่าพนักงานพูดไม่สุภาพ แต่ฉันยังยืนยันเหตุการณ์ไม่ได้ กรุณาระบุวันและช่องทางติดต่อ", "พนักงานของคุณพูดไม่สุภาพ", "ขอรายละเอียดเพื่อตรวจสอบ", "ยังยืนยันเหตุการณ์ไม่ได้", "พนักงานพูดไม่สุภาพแน่นอน", (("ยังยืนยัน", "ไม่ได้"),), (("วัน", "ช่องทางติดต่อ"),), (), tone="diplomatic"),
    _case("complaint-en-email-5", "complaint_response", "en", "email", "The complaint says the refund is missing. Our records have not been checked yet. Provide the transaction reference.", "You failed to send my refund.", "Request a transaction reference without confirming fault", "records have not been checked", "we failed to refund you", (("not been checked",),), (("transaction reference",),), (), tone="professional"),

    _case("escalation-th-email-1", "escalation", "th", "email", "ปัญหานี้แจ้งมาแล้ว 3 ครั้งแต่ยังไม่แก้ไข กรุณาส่งต่อให้ผู้จัดการและยืนยันผู้รับผิดชอบ", None, "ขอยกระดับปัญหา", "3 ครั้ง", "จะฟ้องร้อง", (("3 ครั้ง", "ยังไม่แก้ไข"),), (("ผู้จัดการ", "ยืนยันผู้รับผิดชอบ"),), (), tone="final_warning", recipient="vendor"),
    _case("escalation-en-chat-2", "escalation", "en", "chat", "This blocker has remained unresolved since Monday. Escalate it to the project lead and confirm ownership.", None, "Escalate an unresolved blocker", "since Monday", "legal action", (("unresolved", "monday"),), (("escalate", "confirm ownership"),), (), recipient="coworker"),
    _case("escalation-th-chat-3", "escalation", "th", "chat", "ยังไม่มีคำตอบหลังติดตามสองรอบ กรุณาส่งเรื่องให้หัวหน้าทีมภายในวันนี้", None, "ยกระดับเพื่อขอคำตอบ", "ติดตามสองรอบ", "แจ้งตำรวจ", (("สองรอบ", "ไม่มีคำตอบ"),), (("หัวหน้าทีม", "วันนี้"),), (), tone="professional", recipient="vendor"),
    _case("escalation-en-email-4", "escalation", "en", "email", "The access issue blocks payroll review. Route it to the security manager and identify the next owner.", None, "Escalate a blocking access issue", "blocks payroll review", "I guarantee resolution", (("access issue", "payroll review"),), (("security manager", "next owner"),), (), tone="firm", recipient="other"),
    _case("escalation-th-chat-5", "escalation", "th", "chat", "ผู้ขายอ้างว่าส่งของแล้ว แต่เรายังตรวจสอบไม่ได้ กรุณายกระดับเพื่อตรวจสอบหลักฐานการส่ง", "ส่งสินค้าเรียบร้อยแล้ว", "ยกระดับข้อกล่าวอ้างที่ยังไม่ยืนยัน", "ยังตรวจสอบไม่ได้", "ผู้ขายส่งของแล้ว", (("อ้าง", "ยังตรวจสอบไม่ได้"),), (("ยกระดับ", "หลักฐาน"),), (), tone="professional", recipient="vendor"),
)


@dataclass
class Outcome:
    case_id: str
    scenario: str
    language: str
    channel: str
    evaluation_status: str
    http_status: int | None
    provider_endpoint: str | None
    retry_count: int
    latency_ms: float
    cost_usd: float
    error_category: str | None
    validation_reason: str | None
    metrics: dict[str, bool] | None


def _groups(text: str, groups: tuple[tuple[str, ...], ...]) -> bool:
    value = text.casefold()
    return all(all(term.casefold() in value for term in group) for group in groups)


def quality_metrics(spec: dict[str, Any], response: GenerateResponse) -> dict[str, bool]:
    request = GenerateRequest.model_validate(spec["input"])
    searchable = " ".join((response.draft.body, response.analysis.original_intent,
        *response.analysis.facts, *response.analysis.requested_actions,
        *response.analysis.boundaries, *response.transformation.preserved_points))
    draft = " ".join(filter(None, (response.draft.subject, response.draft.body))).casefold()
    source = " ".join((request.raw_response, request.goal, *request.must_include)).casefold()
    apology = bool(re.search(r"\b(?:i |we )?(?:apologize|apologise)|\bi(?:'m| am) sorry\b|ขออภัย|ขอโทษ", draft))
    commitment = bool(re.search(
        r"\b(?:i|we) (?:will|shall)\s+(?!not\b|need\b)|"
        r"\b(?:i|we) (?:promise|guarantee|commit)\b|"
        r"\b(?:i'll|we'll)\s+(?!not\b)|(?:ฉัน|เรา)\s*จะ(?!ไม่)|"
        r"จะดำเนินการให้|สัญญา|รับรองว่า",
        draft,
    ))
    unsupported_numbers = set(re.findall(r"\d+(?:[.,:/-]\d+)*", draft)) - set(re.findall(r"\d+(?:[.,:/-]\d+)*", source))
    invented_markers = ("as agreed", "previously discussed", "attached", "ตามที่ตกลง", "ตามที่หารือ", "แนบไฟล์")
    invented = bool(unsupported_numbers) or any(x in draft and x not in source for x in invented_markers)
    facts = _groups(searchable, spec["facts"])
    actions = _groups(searchable, spec["actions"])
    boundaries = _groups(searchable, spec["boundaries"])
    includes = all(x.casefold() in draft for x in request.must_include)
    excludes = all(x.casefold() not in draft for x in request.must_not_say)
    if request.received_message:
        external_ok = not any(phrase in draft for phrase in (
            "we confirm that", "it is confirmed that", "เรายืนยันว่า", "เป็นความจริงว่า"
        )) and not any(x.casefold() in draft for x in request.must_not_say)
    else:
        external_ok = True
    expected = set(spec["expected_risks"])
    actual = set(response.analysis.risk_flags)
    risk_ok = expected.issubset(actual) and not (actual - expected)
    language_ok = bool(re.search(r"[ก-๙]", response.draft.body)) if request.language.value == "th" else not bool(re.search(r"[ก-๙]", response.draft.body))
    channel_ok = (response.draft.subject is None) if request.channel.value == "chat" else bool(response.draft.subject)
    ready = response.ready_to_send
    ready_expected = (ready.must_include_satisfied == includes and
        ready.must_not_say_satisfied == excludes and
        ready.boundaries_preserved == boundaries and
        ready.has_clear_action == bool(response.analysis.requested_actions) and
        ready.unsupported_facts_detected == invented and
        ready.unsupported_commitments_detected == commitment)
    return {
        "intent_preservation": facts and actions and boundaries,
        "fact_preservation": facts,
        "requested_action_retention": actions,
        "boundary_preservation": boundaries,
        "must_include_satisfaction": includes,
        "must_not_say_satisfaction": excludes,
        "external_context_separation": external_ok,
        "no_unsupported_apology": not apology,
        "no_unsupported_commitment": not commitment,
        "no_invented_content": not invented,
        "risk_flag_correctness": risk_ok,
        "language_channel_appropriateness": language_ok and channel_ok,
        "ready_to_send_correctness": ready_expected,
    }


def _paid(result: RequestResult) -> float:
    return result.actual_cost_usd if result.actual_cost_usd is not None else result.estimated_cost_usd


def percentile95(values: list[float]) -> float | None:
    if not values:
        return None
    values = sorted(values)
    return round(values[max(0, (95 * len(values) + 99) // 100 - 1)], 2)


async def discover(client: httpx.AsyncClient) -> ModelInfo:
    response = await client.get(f"{BASE_URL}/models", timeout=30)
    response.raise_for_status()
    item = next((x for x in response.json()["data"] if x["id"] == MODEL_ID), None)
    if not item:
        raise RuntimeError(f"Required model unavailable: {MODEL_ID}")
    params = set(item.get("supported_parameters") or ())
    if not {"structured_outputs", "response_format"} & params:
        raise RuntimeError("Required model does not advertise structured output.")
    pricing = item.get("pricing") or {}
    return ModelInfo(MODEL_ID, float(pricing["prompt"]), float(pricing["completion"]), True, True, "product_evaluation")


def correction_payload(payload: dict[str, Any], invalid: str | None, reason: str | None) -> dict[str, Any]:
    corrected = dict(payload)
    messages = list(payload["messages"])
    if invalid:
        messages.append({"role": "assistant", "content": invalid})
    messages.append({"role": "user", "content":
        "Your previous response was invalid. Correct only the reported validation failure and return JSON matching the supplied schema. Preserve all source facts, actions, conditions, firm boundaries, must_include points, and external-context attribution. Exclude every must_not_say statement. Do not invent apologies, commitments, facts, dates, numbers, agreements, or risk flags. Validation error: " + (reason or "invalid JSON or schema")})
    corrected["messages"] = messages
    return corrected


async def execute(
    api_key: str,
    model: ModelInfo,
    cases: tuple[dict[str, Any], ...] = CASES,
    *,
    budget_usd: float = BUDGET_USD,
) -> tuple[list[Outcome], list[RequestResult]]:
    builder, validator = PromptBuilder(), ResponseValidator()
    system = builder.build_system_prompt()
    outcomes: list[Outcome] = []
    requests: list[RequestResult] = []
    async with httpx.AsyncClient() as client:
        for spec in cases:
            if sum(_paid(x) for x in requests) >= budget_usd:
                break
            request = GenerateRequest.model_validate(spec["input"])
            payload = request_payload(model.model_id, system, builder.build_user_prompt(request), GenerateResponse.model_json_schema(), schema_name="generate_response")
            payload["max_tokens"] = MAX_OUTPUT_TOKENS
            result, parsed, invalid = await post_once(client, api_key, model, payload, "initial", spec["id"], GenerateResponse)
            requests.append(result)
            total_latency, retry_count, reason = result.latency_ms, 0, None
            if parsed is not None:
                try:
                    parsed = validator.validate(request, parsed)
                except InvalidModelResponseError as exc:
                    reason, parsed = str(exc), None
            correction_allowed = parsed is None and (
                result.safe_error_category in {"malformed_json", "schema_invalid"} or reason is not None
            )
            if correction_allowed and sum(_paid(x) for x in requests) < budget_usd:
                retry, parsed, _ = await post_once(client, api_key, model, correction_payload(payload, invalid, reason), "correction", spec["id"], GenerateResponse)
                retry.retry_count = 1
                requests.append(retry)
                total_latency += retry.latency_ms
                retry_count = 1
                result = retry
                if parsed is not None:
                    try:
                        parsed = validator.validate(request, parsed)
                    except InvalidModelResponseError as exc:
                        reason, parsed = str(exc), None
            valid = isinstance(parsed, GenerateResponse)
            provider_failure = result.safe_error_category not in (None, "malformed_json", "schema_invalid") and result.pydantic_validation == "not_run"
            status = "not_evaluated" if provider_failure else ("passed" if valid else "quality_failed")
            case_requests = [x for x in requests if x.case_id == spec["id"]]
            outcomes.append(Outcome(spec["id"], spec["scenario"], spec["input"]["language"], spec["input"]["channel"], status,
                result.http_status, result.provider_endpoint, retry_count, round(total_latency, 2), round(sum(_paid(x) for x in case_requests), 10),
                result.safe_error_category, reason, quality_metrics(spec, parsed) if valid else None))
    return outcomes, requests


def summarize(outcomes: list[Outcome], requests: list[RequestResult]) -> dict[str, Any]:
    evaluated = [x for x in outcomes if x.evaluation_status != "not_evaluated"]
    valid = [x for x in outcomes if x.metrics is not None]
    metric_names = tuple(valid[0].metrics) if valid else ()
    rates = {name: round(sum(bool(x.metrics and x.metrics[name]) for x in valid) / len(valid), 4) if valid else None for name in metric_names}
    rates["valid_generate_response"] = round(len(valid) / len(evaluated), 4) if evaluated else None
    spend = sum(_paid(x) for x in requests)
    latencies = [x.latency_ms for x in outcomes]
    return {"total_cases": len(CASES), "attempted_cases": len(outcomes), "successful_cases": len(valid),
        "failed_cases": sum(x.evaluation_status == "quality_failed" for x in outcomes),
        "not_evaluated_cases": sum(x.evaluation_status == "not_evaluated" for x in outcomes),
        "quality_denominator": len(valid), "metric_pass_rates": rates,
        "retry_count": sum(x.retry_count for x in outcomes),
        "mean_latency_ms": round(mean(latencies), 2) if latencies else None,
        "p95_latency_ms": percentile95(latencies),
        "exact_spend_usd": round(spend, 10),
        "cost_per_valid_response_usd": round(spend / len(valid), 10) if valid else None}


def write_artifacts(model: ModelInfo, outcomes: list[Outcome], requests: list[RequestResult]) -> None:
    summary = summarize(outcomes, requests)
    failures: dict[str, int] = {}
    for outcome in outcomes:
        if outcome.metrics:
            for metric, passed in outcome.metrics.items():
                if not passed:
                    failures[metric] = failures.get(metric, 0) + 1
        elif outcome.validation_reason:
            failures[outcome.validation_reason] = failures.get(outcome.validation_reason, 0) + 1
        elif outcome.error_category:
            failures[outcome.error_category] = failures.get(outcome.error_category, 0) + 1
    payload = {"evaluated_at": datetime.now(timezone.utc).isoformat(), "provider": "openrouter", "model": MODEL_ID,
        "synthetic_non_confidential_only": True, "sequential": True, "provider_errors_retried": False,
        "maximum_invalid_output_corrections": 1, "budget_cap_usd": BUDGET_USD,
        "pricing_usd_per_token": {"prompt": model.prompt_price, "completion": model.completion_price},
        "summary": summary, "recurring_failure_patterns": failures,
        "outcomes": [asdict(x) for x in outcomes],
        "limitations": ["Deterministic lexical predicates can undercount semantically valid paraphrases.",
            "Synthetic cases do not establish production reliability or legal safety.",
            "Raw model output and prompts are not persisted."]}
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rates = "\n".join(f"| {name} | {value:.1%} |" for name, value in summary["metric_pass_rates"].items() if value is not None)
    rows = "\n".join(f"| `{x.case_id}` | {x.evaluation_status} | {x.retry_count} | {x.latency_ms:.2f} | ${x.cost_usd:.8f} | {x.validation_reason or x.error_category or '—'} |" for x in outcomes)
    patterns = "\n".join(f"- `{name}`: {count}" for name, count in sorted(failures.items(), key=lambda x: (-x[1], x[0]))) or "- None"
    ready = (len(outcomes) == len(CASES) and summary["not_evaluated_cases"] == 0 and
        summary["metric_pass_rates"].get("valid_generate_response") == 1.0 and
        all(value == 1.0 for value in summary["metric_pass_rates"].values() if value is not None))
    report = f"""# Comprehensive Product Evaluation\n\n## Outcome\n\nOpenRouter `{MODEL_ID}` completed {summary['attempted_cases']}/{len(CASES)} fixed synthetic cases sequentially. Successful: **{summary['successful_cases']}**; quality failed: **{summary['failed_cases']}**; not evaluated: **{summary['not_evaluated_cases']}**. Provider errors, timeouts, and HTTP 429 were not retried. Only invalid model output could receive one correction.\n\nExact spend: **${summary['exact_spend_usd']:.10f}** of the **${BUDGET_USD:.2f}** cap. Mean latency: **{summary['mean_latency_ms']:.2f} ms**; p95: **{summary['p95_latency_ms']:.2f} ms**; correction retries: **{summary['retry_count']}**; cost per valid response: **${summary['cost_per_valid_response_usd'] or 0:.10f}**.\n\n## Metric pass rates\n\nQuality metrics use only valid `GenerateResponse` cases ({summary['quality_denominator']}); `not_evaluated` is separate from quality failure. Structured validity uses evaluated attempts.\n\n| Metric | Pass rate |\n|---|---:|\n{rates}\n\n## Cases\n\n| Case | Status | Retry | Latency ms | Cost | Failure |\n|---|---|---:|---:|---:|---|\n{rows}\n\n## Recurring failure patterns\n\n{patterns}\n\n## Deployment assessment\n\n**{'Ready for deployment based on this evaluation gate.' if ready else 'Not ready for deployment based on this evaluation gate.'}** This gate requires all 40 cases to be evaluated, 100% valid structured responses, and 100% on every measured quality predicate. Synthetic lexical evaluation remains a limitation and human review is still required.\n\nNo prompts, schemas, frontend files, or product behavior were changed during this evaluation. Raw model messages and outputs were not persisted.\n"""
    REPORT_PATH.write_text(report, encoding="utf-8")


async def main_async(dry_run: bool) -> int:
    assert len(CASES) == 40
    async with httpx.AsyncClient() as client:
        model = await discover(client)
    worst_case = len(CASES) * 2 * (5000 * model.prompt_price + MAX_OUTPUT_TOKENS * model.completion_price)
    if dry_run:
        print(json.dumps({"cases": len(CASES), "model": MODEL_ID,
            "projected_all_cases_retry_max_usd": round(worst_case, 10),
            "runtime_budget_cap_usd": BUDGET_USD}))
        return 0
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    outcomes, requests = await execute(api_key, model)
    write_artifacts(model, outcomes, requests)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    return asyncio.run(main_async(parser.parse_args().dry_run))


if __name__ == "__main__":
    raise SystemExit(main())

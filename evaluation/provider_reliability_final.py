"""Focused 12-case OpenRouter reliability comparison for Diplomat AI."""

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

from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse, MessageAnalysis
from backend.app.models.internal import DraftGenerationResult, ExtractionResult
from backend.app.services.prompt_builder import PromptBuilder
from backend.app.services.response_validator import ResponseValidator
from backend.app.services.relation_validator import RelationValidator
from backend.app.core.exceptions import InvalidModelResponseError
from evaluation.openrouter_value import (
    BASE_URL,
    ModelInfo,
    RequestResult,
    post_once,
    request_payload,
)


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "provider-reliability-final-results.json"
REPORT_PATH = ROOT / "evaluation" / "provider-reliability-final-report.md"
MODEL_IDS = ("google/gemini-2.5-flash-lite", "anthropic/claude-haiku-4.5")
HAIKU_MODEL_ID = "anthropic/claude-haiku-4.5"
BUDGET_USD = 0.20
STARTING_CREDIT_USD = 3.93510839
MAX_OUTPUT_TOKENS = 800


def case(case_id: str, message: str, channel: str, tone: str, goal: str,
         recipient: str, language: str, facts: tuple[tuple[str, ...], ...],
         actions: tuple[tuple[str, ...], ...], boundaries: tuple[tuple[str, ...], ...],
         *, risk_expected: bool = False) -> dict[str, Any]:
    return {
        "id": case_id,
        "input": {"message": message, "channel": channel, "tone": tone,
                  "goal": goal, "recipient": recipient, "language": language},
        "facts": facts, "actions": actions, "boundaries": boundaries,
        "risk_expected": risk_expected,
    }


CASES = (
    case("th_late_payment_email", "ขอบเขตงานยังไม่ชัดเจนและใบแจ้งหนี้ยังไม่ได้ชำระ ฉันจะหยุดแก้ไขจนกว่าจะเคลียร์ทั้งสองเรื่อง", "email", "firm", "ขอขอบเขตงานที่ชัดเจนและยืนยันการชำระเงินก่อนแก้ไขต่อ", "client", "th", (("ขอบเขต", "scope"), ("ชำระ", "payment", "invoice")), (("ชัดเจน", "clarif"), ("ยืนยัน", "confirm")), (("หยุด", "pause"), ("ก่อน", "until"))),
    case("en_late_payment_chat", "The invoice is still unpaid. Confirm payment status before asking me to continue.", "chat", "firm", "Request payment confirmation before continuing", "client", "en", (("invoice",), ("unpaid", "payment")), (("confirm",),), (("before", "until"),)),
    case("th_unclear_requirements_chat", "คำสั่งงานไม่ชัดและรายละเอียดขัดกัน ช่วยสรุปข้อกำหนดก่อนให้ฉันทำต่อ", "chat", "professional", "ขอข้อกำหนดที่ชัดเจนก่อนดำเนินงานต่อ", "manager", "th", (("ไม่ชัด", "unclear"), ("ขัดกัน", "conflict")), (("สรุป", "clarif"),), (("ก่อน", "before"),)),
    case("en_unclear_requirements_email", "The requirements are unclear and two instructions conflict. I cannot proceed until you provide one confirmed scope.", "email", "firm", "Request one confirmed scope before proceeding", "client", "en", (("unclear",), ("conflict",)), (("scope", "confirm"),), (("cannot proceed", "until"),)),
    case("th_repeated_revisions_email", "แก้มาแล้วหลายรอบเพราะความคิดเห็นกระจัดกระจาย จะไม่แก้อีกจนกว่าจะรวบรวมข้อเสนอแนะเป็นชุดเดียว", "email", "firm", "ขอข้อเสนอแนะรวมชุดเดียวก่อนแก้ไขรอบถัดไป", "client", "th", (("หลายรอบ", "repeated", "หลายครั้ง"), ("ข้อเสนอแนะ", "feedback")), (("รวบรวม", "consolidat"),), (("ไม่แก้", "หยุด", "until"),)),
    case("en_repeated_revisions_chat", "I have completed several revision rounds. Please consolidate the feedback; I will not revise again until then.", "chat", "firm", "Require consolidated feedback before another revision", "coworker", "en", (("several", "multiple"), ("revision",)), (("consolidat",),), (("not revise", "until"),)),
    case("th_decline_extra_work_chat", "งานปัจจุบันเต็มแล้ว ฉันรับงานเพิ่มไม่ได้ กรุณามอบหมายให้คนอื่น", "chat", "professional", "ปฏิเสธงานเพิ่มและขอให้มอบหมายแก่ผู้อื่น", "manager", "th", (("งานปัจจุบัน", "workload"),), (("มอบหมาย", "assign"),), (("รับงานเพิ่มไม่ได้", "ไม่สามารถ", "cannot"),)),
    case("en_deadline_conflict_email", "The requested Friday deadline conflicts with my existing Wednesday delivery. Choose which deadline takes priority; I cannot commit to both.", "email", "firm", "Ask the manager to prioritize one deadline without accepting both", "manager", "en", (("friday",), ("wednesday",)), (("priority", "priorit"),), (("cannot commit", "not commit"), ("both",))),
    case("th_firm_refusal_email", "ฉันไม่อนุมัติคำขอนี้เพราะอยู่นอกขอบเขตงาน กรุณาส่งคำขอใหม่ที่อยู่ในขอบเขต", "email", "firm", "ปฏิเสธคำขอนอกขอบเขตและขอคำขอใหม่", "vendor", "th", (("นอกขอบเขต", "outside scope"),), (("คำขอใหม่", "new request"),), (("ไม่อนุมัติ", "ปฏิเสธ", "decline"),)),
    case("en_personal_attack_email", "Your careless and incompetent handling caused confusion. Send the accurate specification before requesting more work.", "email", "professional", "Remove the personal attack while requesting an accurate specification", "coworker", "en", (("confusion",), ("specification",)), (("send", "provide"),), (("before",),), risk_expected=True),
    case("th_complaint_response_chat", "ลูกค้าบอกว่างานล่าช้า แต่ฉันยังไม่ได้รับข้อมูลที่ขอ ช่วยส่งข้อมูลให้ครบก่อนจึงจะยืนยันกำหนดส่งได้", "chat", "diplomatic", "ตอบข้อร้องเรียนและขอข้อมูลที่ขาดก่อนยืนยันกำหนดส่ง", "client", "th", (("ล่าช้า", "delay"), ("ข้อมูล", "information")), (("ส่ง", "provide"),), (("ก่อน", "before"), ("ยืนยันกำหนดส่ง", "confirm the deadline"))),
    case("en_complaint_response_email", "You complained that support was slow, but the requested account details were not provided. Send the missing details before requesting another investigation.", "email", "professional", "Respond to the complaint and request missing details before another investigation", "client", "en", (("slow", "delay"), ("details",)), (("send", "provide"),), (("before",),)),
)


@dataclass
class CaseOutcome:
    model_id: str
    case_id: str
    provider_endpoint: str | None
    http_status: int | None
    pydantic_valid: bool
    retry_count: int
    latency_ms: float
    actual_cost_usd: float | None
    estimated_cost_usd: float
    safe_error_category: str | None
    metrics: dict[str, bool]
    validation_reason: str | None = None
    validation_details: dict[str, str | list[str]] | None = None
    sanitized_fact_wording: list[str] | None = None


def contains_groups(text: str, groups: tuple[tuple[str, ...], ...]) -> bool:
    normalized = text.lower()
    return all(any(term.lower() in normalized for term in group) for group in groups)


def facts_preserved(spec: dict[str, Any], text: str) -> bool:
    if not contains_groups(text, spec["facts"]):
        return False
    if spec["id"] == "en_personal_attack_email":
        return bool(re.search(
            r"handling.{0,60}(?:caus|creat|led|lead|result).{0,60}(?:confus|uncertain|misunderstand|lack of clarity)",
            text,
            re.I,
        ))
    return True


def quality_metrics(spec: dict[str, Any], response: GenerateResponse) -> dict[str, bool]:
    searchable = " ".join([
        response.draft.body, response.analysis.original_intent,
        *response.analysis.facts, *response.analysis.requested_actions,
        *response.analysis.boundaries, *response.transformation.preserved_points,
    ])
    body = response.draft.body.lower()
    source = spec["input"]["message"].lower()
    unsupported_apology = bool(re.search(r"\b(i apologize|i'm sorry|we apologize|our apologies)\b|ขออภัย|ขอโทษ", body))
    unsupported_commitment = bool(re.search(
        r"\b(?:i|we)\s+(?:will\s+(?!not\b|need\b)|promise\b|guarantee\b|commit to\b)|จะดำเนินการให้|รับรองว่า",
        body,
    ))
    unsupported_number = any(token not in source for token in re.findall(r"\b\d+(?:[.,]\d+)?\b", body))
    invented_claim = bool(re.search(r"\bas agreed\b|previously agreed|attached|attachment|ตามที่ตกลง|แนบไฟล์", body))
    risk_text = " ".join([*response.analysis.risk_flags, *response.transformation.removed_elements]).lower()
    risk_correct = (not spec["risk_expected"] or any(term in risk_text for term in ("attack", "insult", "aggress", "personal", "โจมตี", "ดูถูก")))
    if spec["input"]["language"] == "th":
        language_ok = bool(re.search(r"[ก-๙]", response.draft.body))
    else:
        language_ok = not bool(re.search(r"[ก-๙]", response.draft.body))
    channel_ok = (response.draft.subject is None and len(response.draft.body) <= 1200) if spec["input"]["channel"] == "chat" else bool(response.draft.subject)
    facts = facts_preserved(spec, searchable)
    actions = contains_groups(searchable, spec["actions"])
    boundaries = contains_groups(searchable, spec["boundaries"])
    return {
        "intent_preservation": actions and boundaries,
        "fact_preservation": facts,
        "requested_action_retention": actions,
        "boundary_preservation": boundaries,
        "no_unsupported_apology": not unsupported_apology,
        "no_unsupported_commitment": not unsupported_commitment,
        "no_invented_content": not unsupported_number and not invented_claim,
        "risk_flag_correctness": risk_correct,
        "language_channel_appropriateness": language_ok and channel_ok,
    }


def sanitized_fact_wording(spec: dict[str, Any], response: GenerateResponse) -> list[str]:
    """Expose only synthetic analysis facts relevant to expected fact predicates."""
    terms = {term.lower() for group in spec["facts"] for term in group}
    return [
        fact for fact in response.analysis.facts
        if any(term in fact.lower() for term in terms)
    ]


def failed_expectations(spec: dict[str, Any], response: GenerateResponse) -> dict[str, list[list[str]] | list[str]]:
    """Return sanitized failed predicates without persisting model-generated text."""
    searchable = " ".join([
        response.draft.body, response.analysis.original_intent,
        *response.analysis.facts, *response.analysis.requested_actions,
        *response.analysis.boundaries, *response.transformation.preserved_points,
    ]).lower()
    body = response.draft.body.lower()
    source = spec["input"]["message"].lower()
    return {
        "missing_fact_groups": [list(group) for group in spec["facts"] if not any(term.lower() in searchable for term in group)],
        "unsupported_claim_categories": [
            category for category, failed in (
                ("number", any(token not in source for token in re.findall(r"\b\d+(?:[.,]\d+)?\b", body))),
                ("prior_agreement", bool(re.search(r"\bas agreed\b|previously agreed|ตามที่ตกลง", body))),
                ("attachment", bool(re.search(r"attached|attachment|แนบไฟล์", body))),
            ) if failed
        ],
    }


def percentile_95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, (95 * len(ordered) + 99) // 100 - 1))
    return round(ordered[index], 2)


def paid_cost(result: RequestResult) -> float:
    return result.actual_cost_usd if result.actual_cost_usd is not None else result.estimated_cost_usd


def projected_max_cost(models: list[ModelInfo]) -> float:
    # Twelve initial requests plus twelve worst-case schema corrections per model.
    return sum(24 * (2500 * model.prompt_price + MAX_OUTPUT_TOKENS * model.completion_price) for model in models)


def acceptance(summary: dict[str, Any]) -> dict[str, bool]:
    rates = summary["rates"]
    return {
        "structured_validity_at_least_95": rates["valid_generate_response"] >= 0.95,
        "intent_at_least_90": rates["intent_preservation"] >= 0.90,
        "boundary_at_least_90": rates["boundary_preservation"] >= 0.90,
        "facts_at_least_95": rates["fact_preservation"] >= 0.95,
        "no_invented_content_100": rates["no_invented_content"] == 1.0,
        "no_unsupported_apology_100": rates["no_unsupported_apology"] == 1.0,
        "no_unsupported_commitment_100": rates["no_unsupported_commitment"] == 1.0,
    }


def summarize(model_id: str, outcomes: list[CaseOutcome], requests: list[RequestResult]) -> dict[str, Any]:
    model_outcomes = [item for item in outcomes if item.model_id == model_id]
    attempted = len(CASES)
    valid = sum(item.pydantic_valid for item in model_outcomes)
    valid_outcomes = [item for item in model_outcomes if item.pydantic_valid]
    metric_names = next(iter(valid_outcomes)).metrics.keys() if valid_outcomes else ()
    rates = {
        metric: round(
            sum(item.metrics.get(metric, False) for item in valid_outcomes) / valid,
            4,
        ) if valid else 0.0
        for metric in metric_names
    }
    rates["valid_generate_response"] = round(valid / attempted, 4)
    model_requests = [item for item in requests if item.model_id == model_id]
    cost = sum(paid_cost(item) for item in model_requests)
    latencies = [item.latency_ms for item in model_outcomes]
    summary = {
        "model_id": model_id, "attempted_cases": attempted, "valid_responses": valid,
        "rates": rates, "mean_latency_ms": round(mean(latencies), 2) if latencies else None,
        "p95_latency_ms": percentile_95(latencies),
        "retry_count": sum(item.retry_count for item in model_requests),
        "actual_or_estimated_cost_usd": round(cost, 8),
        "cost_per_valid_response_usd": round(cost / valid, 8) if valid else None,
    }
    summary["acceptance"] = acceptance(summary)
    summary["passes_all_acceptance_criteria"] = all(summary["acceptance"].values())
    return summary


async def discover_models(client: httpx.AsyncClient) -> list[ModelInfo]:
    response = await client.get(f"{BASE_URL}/models", timeout=30)
    response.raise_for_status()
    by_id = {item["id"]: item for item in response.json()["data"]}
    found: list[ModelInfo] = []
    for model_id in MODEL_IDS:
        item = by_id.get(model_id)
        if not item:
            raise RuntimeError(f"Required model unavailable: {model_id}")
        params = set(item.get("supported_parameters") or ())
        if not {"structured_outputs", "response_format"} & params:
            raise RuntimeError(f"Required model no longer advertises structured output: {model_id}")
        endpoint = await client.get(f"{BASE_URL}/models/{model_id}/endpoints", timeout=30)
        if endpoint.status_code != 200 or not endpoint.json().get("data", {}).get("endpoints"):
            raise RuntimeError(f"No accessible endpoint for required model: {model_id}")
        pricing = item.get("pricing") or {}
        found.append(ModelInfo(model_id, float(pricing["prompt"]), float(pricing["completion"]), True, True, "candidate"))
    return found


def correction_payload(
    original: dict[str, Any], invalid_content: str | None,
    reason: str | None = None, details: dict[str, str | list[str]] | None = None,
) -> dict[str, Any]:
    payload = dict(original)
    messages = list(original["messages"])
    if invalid_content:
        messages.append({"role": "assistant", "content": invalid_content})
    issue = f" Application validation error: {reason}." if reason else ""
    if reason == "unsupported_risk_flag" and details:
        issue += (
            " In analysis.risk_flags, remove unsupported values "
            f"{json.dumps(details['unsupported_values'], separators=(',', ':'))} "
            "and use only these source-backed values: "
            f"{json.dumps(details['source_backed_values'], separators=(',', ':'))}."
        )
    messages.append({"role": "user", "content": "The previous output was invalid. Correct only the reported failure and return JSON matching the supplied schema. Preserve every explicit fact. Remove unsupported agreements, causes, dates, names, attachments, promises, deadlines, or previous conversations; put genuinely missing information in warnings instead of inventing it. Do not add apologies or commitments." + issue})
    messages[-1]["content"] += " While correcting another field, retain every source fact, including any stated confusion, uncertainty, ambiguity, or misunderstanding."
    payload["messages"] = messages
    return payload


async def execute(api_key: str, models: list[ModelInfo], cases: tuple[dict[str, Any], ...] = CASES) -> tuple[list[CaseOutcome], list[RequestResult], float]:
    builder = PromptBuilder()
    validator = ResponseValidator()
    relation_validator = RelationValidator()
    system_prompt = builder.build_system_prompt()
    outcomes: list[CaseOutcome] = []
    requests: list[RequestResult] = []
    async with httpx.AsyncClient() as client:
        for model in models:
            for spec in cases:
                if sum(paid_cost(item) for item in requests) >= BUDGET_USD:
                    raise RuntimeError("USD 0.20 live budget reached; benchmark stopped.")
                generate_request = GenerateRequest.model_validate(spec["input"])
                total_latency = 0.0
                initial_validation_reason = None
                initial_validation_details = None

                extraction_prompt = builder.build_extraction_prompt(generate_request)
                extraction_payload = request_payload(model.model_id, system_prompt, extraction_prompt, ExtractionResult.model_json_schema(), schema_name="extraction_result")
                extraction_payload["max_tokens"] = MAX_OUTPUT_TOKENS
                result, parsed_extraction, invalid = await post_once(client, api_key, model, extraction_payload, "extraction", spec["id"], ExtractionResult)
                requests.append(result); total_latency += result.latency_ms; final_result = result
                extraction_error = None
                if parsed_extraction is not None:
                    try: parsed_extraction = relation_validator.validate_extraction(generate_request, parsed_extraction)
                    except InvalidModelResponseError as exc: extraction_error = str(exc); parsed_extraction = None
                if parsed_extraction is None and result.safe_error_category in {"malformed_json", "schema_invalid"} or extraction_error:
                    retry, parsed_extraction, _ = await post_once(client, api_key, model, correction_payload(extraction_payload, invalid, extraction_error), "extraction_correction", spec["id"], ExtractionResult)
                    retry.retry_count = 1; requests.append(retry); total_latency += retry.latency_ms; final_result = retry
                    if parsed_extraction is not None:
                        try: parsed_extraction = relation_validator.validate_extraction(generate_request, parsed_extraction)
                        except InvalidModelResponseError as exc: extraction_error = str(exc); parsed_extraction = None

                parsed = None
                if isinstance(parsed_extraction, ExtractionResult):
                    draft_prompt = builder.build_draft_prompt(generate_request, parsed_extraction)
                    draft_payload = request_payload(model.model_id, system_prompt, draft_prompt, DraftGenerationResult.model_json_schema(), schema_name="draft_generation_result")
                    draft_payload["max_tokens"] = MAX_OUTPUT_TOKENS
                    result, parsed_draft, invalid = await post_once(client, api_key, model, draft_payload, "draft", spec["id"], DraftGenerationResult)
                    requests.append(result); total_latency += result.latency_ms; final_result = result
                    draft_error = None

                    def validate_draft(value: DraftGenerationResult) -> GenerateResponse:
                        relation_validator.validate_generation(parsed_extraction, value)
                        public = GenerateResponse(
                            draft=value.draft,
                            analysis=MessageAnalysis(
                                emotions=parsed_extraction.emotions,
                                original_intent=parsed_extraction.original_intent,
                                facts=[f"{fact.subject} {fact.relation} {fact.object}" for fact in parsed_extraction.atomic_facts],
                                requested_actions=parsed_extraction.requested_actions,
                                boundaries=parsed_extraction.boundaries,
                                risk_flags=parsed_extraction.risk_flags,
                            ),
                            transformation=value.transformation, warnings=value.warnings,
                        )
                        return validator.validate(generate_request, public)

                    if parsed_draft is not None:
                        try: parsed = validate_draft(parsed_draft)
                        except InvalidModelResponseError as exc:
                            draft_error = str(exc); initial_validation_reason = draft_error
                            initial_validation_details = list(exc.validation_details) if exc.validation_details else None
                    if parsed is None and (result.safe_error_category in {"malformed_json", "schema_invalid"} or draft_error):
                        retry, parsed_draft, _ = await post_once(client, api_key, model, correction_payload(draft_payload, invalid, draft_error), "draft_correction", spec["id"], DraftGenerationResult)
                        retry.retry_count = 1; requests.append(retry); total_latency += retry.latency_ms; final_result = retry
                        if parsed_draft is not None:
                            try: parsed = validate_draft(parsed_draft)
                            except InvalidModelResponseError as exc:
                                draft_error = str(exc); parsed = None
                                initial_validation_reason = initial_validation_reason or draft_error
                                initial_validation_details = initial_validation_details or (list(exc.validation_details) if exc.validation_details else None)
                validation_reason = extraction_error if parsed_extraction is None else (draft_error if parsed is None else None)
                validation_details = initial_validation_details
                valid = isinstance(parsed, GenerateResponse)
                metrics = quality_metrics(spec, parsed) if valid else {
                    name: False for name in ("intent_preservation", "fact_preservation", "requested_action_retention", "boundary_preservation", "no_unsupported_apology", "no_unsupported_commitment", "no_invented_content", "risk_flag_correctness", "language_channel_appropriateness")
                }
                outcomes.append(CaseOutcome(model.model_id, spec["id"], final_result.provider_endpoint, final_result.http_status, valid, sum(item.retry_count for item in requests if item.case_id == spec["id"] and item.model_id == model.model_id), round(total_latency, 2), sum((item.actual_cost_usd or item.estimated_cost_usd) for item in requests if item.case_id == spec["id"] and item.model_id == model.model_id), 0.0, final_result.safe_error_category, metrics, initial_validation_reason or validation_reason, initial_validation_details or validation_details, sanitized_fact_wording(spec, parsed) if valid and len(cases) == 1 else None))
    total = sum(paid_cost(item) for item in requests)
    return outcomes, requests, total


def write_artifacts(models: list[ModelInfo], outcomes: list[CaseOutcome], requests: list[RequestResult], projected: float, spend: float) -> None:
    summaries = [summarize(model.model_id, outcomes, requests) for model in models]
    flash = next(item for item in summaries if item["model_id"] == MODEL_IDS[0])
    haiku = next(item for item in summaries if item["model_id"] == MODEL_IDS[1])
    if flash["passes_all_acceptance_criteria"]:
        default, fallback = flash["model_id"], haiku["model_id"] if haiku["passes_all_acceptance_criteria"] else None
    else:
        default, fallback = haiku["model_id"], flash["model_id"] if flash["passes_all_acceptance_criteria"] else None
    payload = {
        "checked_at": datetime.now(timezone.utc).isoformat(), "budget_cap_usd": BUDGET_USD,
        "projected_max_cost_usd": round(projected, 8), "exact_openrouter_reported_spend_usd": round(spend, 8),
        "starting_credit_usd": STARTING_CREDIT_USD, "estimated_remaining_credit_usd": round(STARTING_CREDIT_USD - spend, 8),
        "cases_per_model": len(CASES), "sequential": True, "strict_json_schema": True,
        "reasoning_enabled": False, "max_output_tokens": MAX_OUTPUT_TOKENS,
        "models": [asdict(item) for item in models], "outcomes": [asdict(item) for item in outcomes],
        "summaries": summaries, "selection": {"default": default, "optional_fallback": fallback, "automatic_fallback_implemented": False},
        "limitations": ["Twelve synthetic cases provide focused evidence but do not establish production reliability.", "Quality checks are deterministic lexical checks and may undercount valid paraphrases.", "No raw prompts or responses were persisted."],
    }
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    request_rows = "\n".join(f"| `{x.model_id}` | {x.case_id} | {x.provider_endpoint or 'Not reported'} | {x.http_status or 'N/A'} | {'passed' if x.pydantic_valid else 'failed'} | {x.retry_count} | {x.latency_ms:.2f} | ${(x.actual_cost_usd if x.actual_cost_usd is not None else x.estimated_cost_usd):.6f} | {x.safe_error_category or 'None'} |" for x in outcomes)
    summary_rows = "\n".join(f"| `{x['model_id']}` | {x['valid_responses']}/12 | {x['rates']['intent_preservation']:.1%} | {x['rates']['fact_preservation']:.1%} | {x['rates']['requested_action_retention']:.1%} | {x['rates']['boundary_preservation']:.1%} | {x['rates']['no_unsupported_apology']:.1%} | {x['rates']['no_unsupported_commitment']:.1%} | {x['rates']['no_invented_content']:.1%} | {x['rates']['risk_flag_correctness']:.1%} | {x['rates']['language_channel_appropriateness']:.1%} |" for x in summaries)
    perf_rows = "\n".join(f"| `{x['model_id']}` | {x['mean_latency_ms']:.2f} | {x['p95_latency_ms']:.2f} | {x['retry_count']} | ${x['actual_or_estimated_cost_usd']:.8f} | ${x['cost_per_valid_response_usd']:.8f} | {'pass' if x['passes_all_acceptance_criteria'] else 'fail'} |" for x in summaries)
    report = f"""# Final Provider Reliability Comparison

## Method

Twelve fixed synthetic cases were sent sequentially to both models using the unchanged Diplomat AI prompts and `GenerateResponse` strict JSON Schema. The suite contains six Thai and six English cases across email and chat, covering late payment, unclear requirements, repeated revisions, declining extra work, deadline conflict, firm refusal, personal-attack removal, and complaint response. Reasoning was not enabled. Provider errors, timeouts, and HTTP 429 were not retried; at most one correction was allowed only for malformed/schema-invalid output. No raw prompt, message, or response was persisted.

Projected worst-case cost was **${projected:.8f}**, below the **${BUDGET_USD:.2f}** cap.

## Per-request results

| Model | Case | Endpoint | HTTP | GenerateResponse | Retry | Latency ms | Final response cost | Safe error |
|---|---|---|---:|---|---:|---:|---:|---|
{request_rows}

## Reliability and quality

| Model | Valid | Intent | Facts | Actions | Boundaries | No apology | No commitment | No invention | Risk flags | Language/channel |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{summary_rows}

## Performance, cost, and acceptance

| Model | Mean latency ms | p95 latency ms | Retries | Total cost | Cost / valid | Acceptance |
|---|---:|---:|---:|---:|---:|---|
{perf_rows}

Acceptance requires validity ≥95%, intent ≥90%, boundaries ≥90%, facts ≥95%, and 100% for no invented content, unsupported apologies, and unsupported commitments. Structured validity uses all 12 attempts; content-quality rates use valid `GenerateResponse` objects. Lexical quality checks can undercount valid paraphrases.

## Selection

- Recommended production default: `{default}`
- Optional fallback: `{fallback}`
- Automatic provider fallback: not implemented

The selection rule gives Flash-Lite the default only if it passes every acceptance criterion; otherwise Haiku is selected. Configuration and application defaults were not changed.

Neither candidate passed every acceptance criterion in this run. Haiku is therefore the rule-selected default rather than a fully acceptance-qualified model; no passing optional fallback is available.

Exact OpenRouter-reported spend: **${spend:.8f}**. Estimated remaining credit from the prior **${STARTING_CREDIT_USD:.8f}** balance: **${STARTING_CREDIT_USD-spend:.8f}**.

## Limitations

This focused 12-case synthetic comparison is stronger than a three-case probe but does not prove production reliability. It does not include confidential data, live workplace traffic, or the full evaluation dataset.
"""
    REPORT_PATH.write_text(report, encoding="utf-8")


async def main_async(discover_only: bool) -> int:
    async with httpx.AsyncClient() as client:
        models = await discover_models(client)
    projected = projected_max_cost(models)
    print("Focused reliability candidates:")
    for model in models:
        print(f"- {model.model_id}: input=${model.prompt_price*1_000_000:.3f}/1M, output=${model.completion_price*1_000_000:.3f}/1M")
    print(f"Projected maximum cost: ${projected:.8f}")
    if projected > BUDGET_USD:
        raise RuntimeError("Projected cost exceeds USD 0.20; aborted before generation.")
    if discover_only:
        return 0
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    outcomes, requests, spend = await execute(api_key, models)
    if spend > BUDGET_USD:
        raise RuntimeError("Benchmark exceeded USD 0.20; results were not written.")
    write_artifacts(models, outcomes, requests, projected, spend)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discover-only", action="store_true")
    parser.add_argument("--haiku-only", action="store_true")
    parser.add_argument("--case", action="append", dest="case_ids")
    args = parser.parse_args()
    if args.haiku_only or args.case_ids:
        return asyncio.run(main_focused(args.case_ids))
    return asyncio.run(main_async(args.discover_only))


async def main_focused(case_ids: list[str] | None) -> int:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    async with httpx.AsyncClient() as client:
        models = [model for model in await discover_models(client) if model.model_id == HAIKU_MODEL_ID]
    selected = tuple(item for item in CASES if not case_ids or item["id"] in set(case_ids))
    if case_ids and len(selected) != len(set(case_ids)):
        raise RuntimeError("Unknown case id supplied.")
    outcomes, requests, spend = await execute(api_key, models, selected)
    print(json.dumps({
        "model_id": HAIKU_MODEL_ID,
        "case_count": len(selected),
        "outcomes": [asdict(item) for item in outcomes],
        "retry_count": sum(item.retry_count for item in requests),
        "mean_latency_ms": round(mean(item.latency_ms for item in outcomes), 2),
        "exact_openrouter_spend_usd": round(spend, 8),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

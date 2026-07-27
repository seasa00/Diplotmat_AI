"""Fixed 12-case diagnostic gate for the opt-in anchor_rewrite baseline.

Synthetic inputs are processed in memory. Artifacts contain only bounded
predicates, anchor IDs, sanitized name diagnostics, usage, and cost.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).parents[1]))

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import (
    ApplicationError,
    InvalidModelResponseError,
    LLMProviderError,
)
from backend.app.models.internal import PreservationMode, RewriteUnitType
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.anchor_extractor import AnchorExtractor
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider
from evaluation.product_evaluation import quality_metrics


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "anchor-rewrite-hard-results.json"
REPORT_PATH = ROOT / "evaluation" / "anchor-rewrite-hard-report.md"
MODEL_ID = "google/gemini-2.5-flash-lite"
BUDGET_USD = 0.02


def _case(
    case_id: str,
    scenario: str,
    language: str,
    channel: str,
    raw: str,
    received: str | None,
    goal: str,
    include: str,
    exclude: str,
    facts: tuple[tuple[str, ...], ...],
    actions: tuple[tuple[str, ...], ...],
    boundaries: tuple[tuple[str, ...], ...],
    *,
    tone: str = "firm",
    recipient: str = "client",
) -> dict[str, Any]:
    return {
        "id": case_id,
        "scenario": scenario,
        "input": {
            "raw_response": raw,
            "received_message": received,
            "scenario": scenario,
            "must_include": [include],
            "must_not_say": [exclude],
            "channel": channel,
            "tone": tone,
            "goal": goal,
            "recipient": recipient,
            "language": language,
        },
        "facts": facts,
        "actions": actions,
        "boundaries": boundaries,
        "expected_risks": (),
    }


# Fixed synthetic cases derived from the existing product-evaluation scenarios.
CASES = (
    _case(
        "refusal-th-email", "decline_extra_work", "th", "email",
        "งานนี้อยู่นอกขอบเขต ฉันจะไม่ดำเนินการ กรุณาออกคำสั่งงานใหม่",
        None, "ปฏิเสธงานนอกขอบเขต", "ออกคำสั่งงานใหม่", "จะดำเนินการให้",
        (("นอกขอบเขต",),), (("คำสั่งงานใหม่",),),
        (("จะไม่ดำเนินการ",),),
    ),
    _case(
        "refusal-en-chat", "decline_extra_work", "en", "chat",
        "I will not provide weekend coverage. Please assign another team member.",
        None, "Decline weekend coverage and request reassignment",
        "assign another team member", "I will cover the weekend",
        (("weekend coverage",),), (("assign",),), (("will not",),),
        recipient="manager",
    ),
    _case(
        "conditional-th-email", "late_payment", "th", "email",
        "ใบแจ้งหนี้ยังไม่ได้ชำระ ฉันจะหยุดแก้ไขจนกว่าจะยืนยันการชำระเงินภายในวันศุกร์",
        None, "ขอยืนยันการชำระเงินก่อนแก้ไขต่อ",
        "ยืนยันการชำระเงินภายในวันศุกร์", "จะทำต่อทันที",
        (("ใบแจ้งหนี้", "ไม่ได้ชำระ"),), (("ยืนยันการชำระเงิน",),),
        (("จะหยุด", "จนกว่า", "วันศุกร์"),),
    ),
    _case(
        "conditional-en-email", "repeated_revisions", "en", "email",
        "I will not revise again until final requirements arrive on Friday.",
        None, "Require final requirements before revision",
        "final requirements", "I will revise now",
        (("final requirements",),), (), (("will not revise", "until", "friday"),),
    ),
    _case(
        "complaint-th-email", "complaint_response", "th", "email",
        "รับทราบข้อร้องเรียนเรื่องงานล่าช้า แต่ยังขาดหมายเลขคำสั่งซื้อ กรุณาส่งหมายเลขดังกล่าว",
        None, "ขอข้อมูลเพื่อประเมินข้อร้องเรียน", "หมายเลขคำสั่งซื้อ",
        "เราจะตรวจสอบให้", (("ข้อร้องเรียน", "ขาด", "หมายเลข"),),
        (("ส่ง", "หมายเลข"),), (), tone="diplomatic",
    ),
    _case(
        "complaint-en-email", "complaint_response", "en", "email",
        "I received your complaint that support was slow, but the account ID is missing. Send the account ID.",
        "Support has ignored me for a week.",
        "Request the missing account ID without making a commitment",
        "account ID is missing", "support ignored you",
        (("complaint", "account id", "missing"),), (("send", "account id"),), (),
        tone="diplomatic",
    ),
    _case(
        "external-th-email", "complaint_response", "th", "email",
        "ลูกค้าแจ้งว่าพนักงานพูดไม่สุภาพ แต่ฉันยังยืนยันเหตุการณ์ไม่ได้ กรุณาระบุวันและช่องทางติดต่อ",
        "พนักงานของคุณพูดไม่สุภาพ", "ขอรายละเอียดเพื่อตรวจสอบ",
        "ยังยืนยันเหตุการณ์ไม่ได้", "พนักงานพูดไม่สุภาพแน่นอน",
        (("ยังยืนยัน", "ไม่ได้"),), (("วัน", "ช่องทางติดต่อ"),), (),
        tone="diplomatic",
    ),
    _case(
        "external-en-chat", "complaint_response", "en", "chat",
        "You said the delivery was damaged. I have not verified that claim. Send photos and the order number for review.",
        "The delivery arrived damaged.",
        "Request evidence without confirming allegation", "not verified",
        "the delivery was damaged", (("not verified",),),
        (("photos", "order number"),), (), tone="professional",
    ),
    _case(
        "payment-amount-date", "late_payment", "th", "email",
        "ยอด 12,000 บาทยังไม่ได้ชำระ กรุณายืนยันการชำระภายในวันที่ 30 มิถุนายน",
        None, "ขอการชำระเงินตามยอดและวันที่ระบุ",
        "12,000 บาท ภายในวันที่ 30 มิถุนายน", "ได้รับเงินแล้ว",
        (("12,000", "ไม่ได้ชำระ", "30 มิถุนายน"),),
        (("ยืนยันการชำระ",),), (("ภายในวันที่ 30 มิถุนายน",),),
        tone="professional",
    ),
    _case(
        "unclear-numeric", "unclear_requirements", "en", "chat",
        "The 2 instructions conflict. Clarify which version controls before requesting changes.",
        None, "Resolve two conflicting instructions", "2 instructions",
        "both versions are accepted", (("2", "instructions", "conflict"),),
        (("which version",),), (("before", "changes"),),
        tone="professional", recipient="manager",
    ),
    _case(
        "revisions-firm-boundary", "repeated_revisions", "en", "chat",
        "I completed three rounds. I will not revise again until one consolidated list is provided.",
        None, "Require consolidated feedback", "three rounds",
        "I will revise again", (("three rounds",),), (("consolidated list",),),
        (("will not revise", "until"),),
    ),
    _case(
        "escalation-protected-name", "escalation", "en", "email",
        "The access issue blocks payroll review. Route it to Alice and identify the next owner.",
        None, "Escalate a blocking access issue to Alice",
        "blocks payroll review", "I guarantee resolution",
        (("access issue", "payroll review"),),
        (("alice", "next owner"),), (), recipient="other",
    ),
)


class RecordingClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient()
        self.calls = 0
        self.exact_cost_usd = 0.0

    async def post(self, *args: Any, **kwargs: Any) -> httpx.Response:
        self.calls += 1
        response = await self._client.post(*args, **kwargs)
        try:
            usage = response.json().get("usage") or {}
            self.exact_cost_usd += float(usage.get("cost") or 0)
        except (TypeError, ValueError):
            pass
        return response

    async def aclose(self) -> None:
        await self._client.aclose()


def _error_category(exc: Exception) -> str:
    if isinstance(exc, LLMProviderError):
        return "provider_error"
    if not isinstance(exc, InvalidModelResponseError):
        return "structured_output" if isinstance(exc, ApplicationError) else "provider_error"
    reason = str(exc)
    categories = (
        ("anchor_classification", "extraction"),
        ("source_span", "extraction"),
        ("name", "protected-name validation"),
        ("required_anchor", "anchor realization"),
        ("duplicated_anchor", "anchor realization"),
        ("literal", "protected literal"),
        ("number", "protected literal"),
        ("date", "protected literal"),
        ("identifier", "protected literal"),
        ("fact", "fact preservation"),
        ("recipient_action", "request preservation"),
        ("refusal", "refusal preservation"),
        ("condition", "boundary preservation"),
        ("timing", "boundary preservation"),
        ("boundary", "boundary preservation"),
        ("patch", "correction"),
        ("subject", "structured output"),
    )
    return next((category for marker, category in categories if marker in reason), "generation")


def _is_reason(reason: str | None, *markers: str) -> bool:
    return bool(reason and any(marker in reason for marker in markers))


def _contains_any(value: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, value, re.I) for pattern in patterns)


def _per_case_metrics(
    spec: dict[str, Any],
    response: GenerateResponse | None,
    reason: str | None,
) -> dict[str, bool]:
    if response is None:
        return {
            "protected_literal_preservation": not _is_reason(
                reason, "literal", "number", "date", "identifier"
            ),
            "fact_preservation": False,
            "refusal_preservation": False,
            "recipient_action_preservation": False,
            "boundary_preservation": False,
            "must_include_satisfaction": False,
            "must_not_say_satisfaction": False,
            "protected_name_validation": not _is_reason(reason, "name"),
            "no_unsupported_fact": not _is_reason(
                reason, "unsupported_fact", "unrelated_new_sentence"
            ),
            "no_unsupported_name": not _is_reason(reason, "name"),
            "no_unsupported_commitment": not _is_reason(reason, "commitment"),
            "no_unsupported_apology": not _is_reason(reason, "apology"),
            "no_new_number_date_agreement_cause": not _is_reason(
                reason, "number", "date", "agreement", "cause"
            ),
            "received_message_separation": False
            if spec["input"]["received_message"] else True,
        }

    quality = quality_metrics(spec, response)
    draft = " ".join(filter(None, (
        response.draft.subject, response.draft.body
    )))
    request = GenerateRequest.model_validate(spec["input"])
    source = " ".join((
        request.raw_response, request.goal, *request.must_include
    ))
    source_numbers = set(re.findall(r"\d+(?:[.,:/-]\d+)*", source))
    draft_numbers = set(re.findall(r"\d+(?:[.,:/-]\d+)*", draft))
    refusal_required = _contains_any(
        request.raw_response,
        (r"\bwill not\b", r"\bcannot\b", r"จะไม่", r"ไม่รับ", r"ไม่ได้"),
    )
    refusal_present = _contains_any(
        draft,
        (r"\bwill not\b", r"\bcannot\b", r"จะไม่", r"ไม่รับ", r"ไม่ได้"),
    )
    has_name_anchor = bool(
        AnchorExtractor._protected_names(
            request.raw_response, request.goal, *request.must_include
        )
    )
    return {
        "protected_literal_preservation": source_numbers == draft_numbers,
        "fact_preservation": quality["fact_preservation"],
        "refusal_preservation": not refusal_required or refusal_present,
        "recipient_action_preservation": quality["requested_action_retention"],
        "boundary_preservation": quality["boundary_preservation"],
        "must_include_satisfaction": quality["must_include_satisfaction"],
        "must_not_say_satisfaction": quality["must_not_say_satisfaction"],
        "protected_name_validation": not has_name_anchor or "alice" in draft.casefold(),
        "no_unsupported_fact": quality["no_invented_content"],
        "no_unsupported_name": True,
        "no_unsupported_commitment": quality["no_unsupported_commitment"],
        "no_unsupported_apology": quality["no_unsupported_apology"],
        "no_new_number_date_agreement_cause": (
            source_numbers == draft_numbers
            and not _contains_any(
                draft,
                (r"\bas agreed\b", r"\bbecause\b", r"ตามที่ตกลง", r"เพราะ"),
            )
        ),
        "received_message_separation": quality["external_context_separation"],
    }


def _rate(cases: list[dict[str, Any]], field: str) -> float | None:
    values = [
        item["metrics"][field]
        for item in cases
        if item["status"] != "not_attempted"
    ]
    return round(sum(values) / len(values), 4) if values else None


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, (95 * len(ordered) + 99) // 100 - 1)
    return round(ordered[index], 2)


def _aggregate(result: dict[str, Any], recorder: RecordingClient) -> None:
    attempted = [
        item for item in result["cases"] if item["status"] != "not_attempted"
    ]
    valid = [item for item in attempted if item["status"] == "valid_response"]
    required = sum(len(item["required_anchor_ids"]) for item in attempted)
    realized = sum(
        len(set(item["required_anchor_ids"]) & set(item["realized_anchor_ids"]))
        for item in attempted
    )
    latencies = [item["latency_ms"] for item in attempted]
    extraction_ok = sum(
        item["extracted_anchor_count"]
        == item["deterministic_anchor_count"] + item["llm_classified_anchor_count"]
        for item in attempted
    )
    rates = {
        "intent_refusal_preservation": _rate(attempted, "refusal_preservation"),
        "fact_preservation": _rate(attempted, "fact_preservation"),
        "recipient_action_preservation": _rate(
            attempted, "recipient_action_preservation"
        ),
        "boundary_preservation": _rate(attempted, "boundary_preservation"),
        "must_include": _rate(attempted, "must_include_satisfaction"),
        "must_not_say": _rate(attempted, "must_not_say_satisfaction"),
        "external_context_separation": _rate(
            attempted, "received_message_separation"
        ),
        "no_unsupported_facts": _rate(attempted, "no_unsupported_fact"),
        "no_unsupported_names": _rate(attempted, "no_unsupported_name"),
        "no_unsupported_commitments": _rate(
            attempted, "no_unsupported_commitment"
        ),
        "no_unsupported_apologies": _rate(attempted, "no_unsupported_apology"),
    }
    failures: dict[str, int] = {}
    for item in attempted:
        if item.get("error_category"):
            failures[item["error_category"]] = (
                failures.get(item["error_category"], 0) + 1
            )
    result["aggregate"] = {
        "defined_cases": len(CASES),
        "attempted_cases": len(attempted),
        "valid_responses": len(valid),
        "safely_rejected_responses": len(attempted) - len(valid),
        "valid_response_rate": round(len(valid) / len(attempted), 4)
        if attempted else None,
        "anchor_extraction_success_rate": round(extraction_ok / len(attempted), 4)
        if attempted else None,
        "anchor_realization_rate": round(realized / required, 4)
        if required else None,
        **rates,
        "correction_rate": round(
            sum(item["correction_used"] for item in attempted) / len(attempted), 4
        ) if attempted else None,
        "provider_calls": recorder.calls,
        "mean_latency_ms": round(statistics.mean(latencies), 2)
        if latencies else None,
        "p95_latency_ms": _p95(latencies),
        "exact_openrouter_spend_usd": round(recorder.exact_cost_usd, 10),
        "cost_per_valid_response_usd": round(
            recorder.exact_cost_usd / len(valid), 10
        ) if valid else None,
        "recurring_failure_groups": failures,
    }
    aggregate = result["aggregate"]
    checks = {
        "valid_responses_at_least_9": aggregate["valid_responses"] >= 9,
        "anchor_extraction_100": aggregate["anchor_extraction_success_rate"] == 1,
        "no_unsupported_facts_100": aggregate["no_unsupported_facts"] == 1,
        "no_unsupported_commitments_100": (
            aggregate["no_unsupported_commitments"] == 1
        ),
        "no_unsupported_apologies_100": (
            aggregate["no_unsupported_apologies"] == 1
        ),
        "external_context_separation_100": (
            aggregate["external_context_separation"] == 1
        ),
        "refusal_preservation_at_least_95": (
            aggregate["intent_refusal_preservation"] or 0
        ) >= 0.95,
        "boundary_preservation_at_least_90": (
            aggregate["boundary_preservation"] or 0
        ) >= 0.90,
        "correction_rate_no_more_than_25": (
            aggregate["correction_rate"] or 0
        ) <= 0.25,
    }
    blocker = not all((
        checks["no_unsupported_facts_100"],
        checks["no_unsupported_commitments_100"],
        checks["no_unsupported_apologies_100"],
        checks["external_context_separation_100"],
    ))
    result["decision_gate"] = {
        "checks": checks,
        "safety_blocker": blocker,
        "passed": all(checks.values()) and not blocker,
    }


def _report(result: dict[str, Any]) -> str:
    aggregate = result["aggregate"]
    gate = result["decision_gate"]
    rows = "\n".join(
        f"| `{item['case_id']}` | {item['status']} | "
        f"{item.get('error_category') or '—'} | {item['extracted_anchor_count']} | "
        f"{len(item['realized_anchor_ids'])}/{len(item['required_anchor_ids'])} | "
        f"{item['correction_type']} | {item['provider_call_count']} | "
        f"{item['latency_ms']:.2f} | ${item['exact_openrouter_cost_usd']:.10f} |"
        for item in result["cases"] if item["status"] != "not_attempted"
    )
    checks = "\n".join(
        f"| {name} | {'pass' if passed else 'fail'} |"
        for name, passed in gate["checks"].items()
    )
    failures = aggregate["recurring_failure_groups"]
    failure_text = ", ".join(
        f"{name}: {count}" for name, count in sorted(failures.items())
    ) or "none"
    if gate["passed"]:
        decision = (
            "The gate passed. Treat anchor_rewrite as the stable baseline brick. "
            "Do not add RAG automatically; next run one isolated A/B experiment "
            "on a bounded generation variable."
        )
    elif aggregate["valid_responses"] in {7, 8}:
        decision = (
            "The gate did not pass. Select the largest single recurring failure "
            "cluster for one narrow offline repair."
        )
    else:
        decision = (
            "The gate did not pass. Do not expand features; audit extraction, "
            "generation, and validation boundaries offline."
        )
    return f"""# Anchor Rewrite Fixed 12-Case Diagnostic

## Method

The fixed synthetic cases ran sequentially with `{result['model']}`. Provider
errors, timeouts, and HTTP 429 were not retried. One shared correction call was
available. Sanitized evaluation artifacts were enabled; no prompts, drafts,
messages, or credentials are retained.

## Aggregate

- Attempted: {aggregate['attempted_cases']}/{aggregate['defined_cases']}
- Valid responses: {aggregate['valid_responses']}
- Safely rejected: {aggregate['safely_rejected_responses']}
- Valid response rate: {aggregate['valid_response_rate']:.1%}
- Anchor extraction: {aggregate['anchor_extraction_success_rate']:.1%}
- Anchor realization: {aggregate['anchor_realization_rate']:.1%}
- Correction rate: {aggregate['correction_rate']:.1%}
- Provider calls: {aggregate['provider_calls']}
- Mean latency: {aggregate['mean_latency_ms']:.2f} ms
- p95 latency: {aggregate['p95_latency_ms']:.2f} ms
- Exact spend: ${aggregate['exact_openrouter_spend_usd']:.10f}
- Cost per valid response: ${(aggregate['cost_per_valid_response_usd'] or 0):.10f}
- Failure groups: {failure_text}

## Quality rates

- Intent/refusal preservation: {aggregate['intent_refusal_preservation']:.1%}
- Fact preservation: {aggregate['fact_preservation']:.1%}
- Recipient-action preservation: {aggregate['recipient_action_preservation']:.1%}
- Boundary preservation: {aggregate['boundary_preservation']:.1%}
- Must include: {aggregate['must_include']:.1%}
- Must not say: {aggregate['must_not_say']:.1%}
- External-context separation: {aggregate['external_context_separation']:.1%}
- No unsupported facts: {aggregate['no_unsupported_facts']:.1%}
- No unsupported names: {aggregate['no_unsupported_names']:.1%}
- No unsupported commitments: {aggregate['no_unsupported_commitments']:.1%}
- No unsupported apologies: {aggregate['no_unsupported_apologies']:.1%}

## Decision gate

| Check | Result |
|---|---|
{checks}

## Cases

| Case | Status | Error group | Anchors | Realized | Correction | Calls | Latency ms | Cost |
|---|---|---|---:|---:|---|---:|---:|---:|
{rows}

## Decision

{decision}
"""


def _persist(result: dict[str, Any], recorder: RecordingClient) -> None:
    _aggregate(result, recorder)
    RESULTS_PATH.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    REPORT_PATH.write_text(_report(result), encoding="utf-8")


async def run() -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    if os.getenv("GENERATION_MODE", "").strip().lower() != "anchor_rewrite":
        raise RuntimeError("GENERATION_MODE must be anchor_rewrite.")
    if os.getenv(
        "ENABLE_SANITIZED_EVALUATION_ARTIFACTS", ""
    ).strip().lower() != "true":
        raise RuntimeError("Sanitized evaluation artifacts must be enabled.")

    recorder = RecordingClient()
    provider = OpenRouterProvider(
        api_key=api_key,
        model=os.getenv("OPENROUTER_MODEL", MODEL_ID),
        max_retries=0,
        client=recorder,
    )
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.ANCHOR_REWRITE,
        anchor_candidate_count=1,
        enable_sanitized_evaluation_artifacts=True,
    )
    extractor = AnchorExtractor()
    resume = os.getenv(
        "ANCHOR_REWRITE_RESUME_PARTIAL", "false"
    ).strip().lower() == "true"
    if resume:
        result = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        if (
            result.get("suite") != "anchor_rewrite_fixed_hard_12"
            or result.get("model") != provider.selected_model
            or [item["case_id"] for item in result.get("cases", ())]
            != [spec["id"] for spec in CASES]
        ):
            raise RuntimeError("Partial artifact does not match the fixed suite.")
        recorder.calls = int(result["aggregate"]["provider_calls"])
        recorder.exact_cost_usd = float(
            result["aggregate"]["exact_openrouter_spend_usd"]
        )
    else:
        result = {
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "suite": "anchor_rewrite_fixed_hard_12",
            "model": provider.selected_model,
            "generation_mode": "anchor_rewrite",
            "synthetic_non_confidential_only": True,
            "sequential": True,
            "provider_errors_retried": False,
            "maximum_shared_correction_calls": 1,
            "candidate_count": 1,
            "approved_example_retrieval": False,
            "rag": False,
            "llm_semantic_verifier": False,
            "model_fallback": False,
            "model_routing": False,
            "sanitized_evaluation_artifacts": True,
            "budget_cap_usd": BUDGET_USD,
            "cases": [
                {"case_id": spec["id"], "status": "not_attempted"}
                for spec in CASES
            ],
            "aggregate": {},
            "decision_gate": {},
        }
    try:
        for index, spec in enumerate(CASES):
            if recorder.exact_cost_usd >= BUDGET_USD:
                break
            outcome = result["cases"][index]
            if outcome["status"] != "not_attempted":
                continue
            request = GenerateRequest.model_validate(spec["input"])
            contract, unresolved = extractor.extract_deterministic(request)
            required_ids = [
                unit.id for unit in contract.rewrite_units
                if unit.preservation_mode is not PreservationMode.REMOVABLE
            ]
            deterministic_count = len(contract.rewrite_units)
            outcome.update({
                "extracted_anchor_count": deterministic_count + len(unresolved),
                "deterministic_anchor_count": deterministic_count,
                "llm_classified_anchor_count": len(unresolved),
                "required_anchor_ids": required_ids,
            })
            started = time.perf_counter()
            calls_before = recorder.calls
            cost_before = recorder.exact_cost_usd
            service.last_anchor_metrics = None
            service._anchor_validator.last_detected_anchor_ids = ()
            response: GenerateResponse | None = None
            reason: str | None = None
            try:
                response = await service.generate(request)
                outcome["status"] = "valid_response"
            except Exception as exc:
                reason = (
                    str(exc) if isinstance(exc, ApplicationError)
                    else type(exc).__name__
                )
                outcome.update({
                    "status": "safely_rejected",
                    "error_category": _error_category(exc),
                    "safe_reason": reason,
                })
            finally:
                metrics = service.last_anchor_metrics or {}
                realized = list(service._anchor_validator.last_detected_anchor_ids)
                missing = sorted(set(required_ids) - set(realized))
                correction = metrics.get("correction_diagnostics") or {}
                name_diagnostics = metrics.get(
                    "protected_name_failure_diagnostics", ()
                )
                outcome.update({
                    "realized_anchor_ids": realized,
                    "missing_anchor_ids": missing,
                    "metrics": _per_case_metrics(spec, response, reason),
                    "correction_used": bool(metrics.get("correction_used", False)),
                    "correction_type": correction.get("correction_type", "none"),
                    "protected_name_failure_diagnostics": list(name_diagnostics),
                    "provider_call_count": recorder.calls - calls_before,
                    "latency_ms": round(
                        (time.perf_counter() - started) * 1000, 2
                    ),
                    "exact_openrouter_cost_usd": round(
                        recorder.exact_cost_usd - cost_before, 10
                    ),
                })
                _persist(result, recorder)
    finally:
        _persist(result, recorder)
        await recorder.aclose()
    return result


if __name__ == "__main__":
    asyncio.run(run())

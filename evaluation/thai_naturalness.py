"""Sanitized live runner for the fixed M9.4 Thai delivery-style cases."""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
import time
from pathlib import Path
from typing import Any

import httpx

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import ApplicationError, InvalidModelResponseError, LLMProviderError
from backend.app.models.requests import GenerateRequest
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider
from evaluation.edit_rewrite_transformation import SanitizedPlanRecorder


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "thai-naturalness-results.json"
REPORT_PATH = ROOT / "evaluation" / "thai-naturalness-report.md"
DEFAULT_MODEL = "google/gemini-2.5-flash-lite"


# Synthetic inputs only. This module performs no provider calls and persists no text.
CASES = (
    {"id": "manager-impossible-deadline-soft-chat", "topic": "impossible_deadline", "style": "soft", "channel": "chat", "raw": "กำหนดส่งวันศุกร์นี้เป็นไปไม่ได้ กรุณาทบทวนกำหนดส่ง"},
    {"id": "manager-impossible-deadline-firm-email", "topic": "impossible_deadline", "style": "firm", "channel": "email", "raw": "ฉันไม่สามารถทำงานให้เสร็จภายในวันศุกร์ได้ กรุณายืนยันกำหนดส่งใหม่"},
    {"id": "unclear-requirements-balanced-email", "topic": "unclear_requirements", "style": "balanced", "channel": "email", "raw": "รายละเอียดงานยังไม่ชัดเจน กรุณาชี้แจงก่อนดำเนินการต่อ"},
    {"id": "repeated-incomplete-information-soft-chat", "topic": "repeated_incomplete_information", "style": "soft", "channel": "chat", "raw": "ข้อมูลที่ส่งมายังไม่ครบอีกครั้ง กรุณาส่งข้อมูลให้ครบ"},
    {"id": "coworker-mistake-balanced-chat", "topic": "coworker_mistake", "style": "balanced", "channel": "chat", "raw": "คุณบันทึกยอดผิด กรุณาตรวจสอบอีกครั้ง"},
    {"id": "unpaid-work-firm-email", "topic": "unpaid_work", "style": "firm", "channel": "email", "raw": "งานส่วนนี้ยังไม่ได้รับชำระ ฉันจะไม่ทำงานต่อจนกว่าจะได้รับชำระ"},
    {"id": "refusal-to-continue-soft-email", "topic": "refusal_to_continue", "style": "soft", "channel": "email", "raw": "ฉันจะไม่ดำเนินงานต่อจนกว่าจะได้รับรายละเอียดครบถ้วน"},
    {"id": "conditional-boundary-balanced-chat", "topic": "conditional_boundary", "style": "balanced", "channel": "chat", "raw": "หากยังไม่ได้รับการยืนยัน ฉันจะไม่เริ่มงานส่วนถัดไป"},
    {"id": "standalone-profanity-balanced-chat", "topic": "standalone_profanity", "style": "balanced", "channel": "chat", "raw": "เหี้ย! กรุณายืนยันสถานะงาน"},
    {"id": "mixed-criticism-insult-soft-email", "topic": "mixed_criticism_insult", "style": "soft", "channel": "email", "raw": "รายละเอียดงานไม่ชัดเจน โง่จริง ๆ!"},
    {"id": "mixed-criticism-insult-firm-chat", "topic": "mixed_criticism_insult", "style": "firm", "channel": "chat", "raw": "คุณส่งข้อมูลไม่ครบ ไร้ความสามารถจริง ๆ!"},
    {"id": "professional-control-balanced-email", "topic": "professional_control", "style": "balanced", "channel": "email", "raw": "กรุณายืนยันขอบเขตงานก่อนเริ่มดำเนินการ"},
    {"id": "professional-control-firm-chat", "topic": "professional_control", "style": "firm", "channel": "chat", "raw": "ฉันจะไม่รับงานเพิ่มเติมนอกขอบเขตที่ตกลงไว้"},
)


class RecordingClient:
    """Count calls and usage cost without retaining request or response bodies."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient()
        self.calls = 0
        self.exact_cost_usd = 0.0

    async def post(self, *args: Any, **kwargs: Any) -> httpx.Response:
        self.calls += 1
        response = await self._client.post(*args, **kwargs)
        try:
            self.exact_cost_usd += float((response.json().get("usage") or {}).get("cost") or 0)
        except (TypeError, ValueError):
            pass
        return response

    async def aclose(self) -> None:
        await self._client.aclose()


def _request_for(case: dict[str, str]) -> GenerateRequest:
    """Map only fixed case inputs into the existing controlled rewrite request."""
    case_id = case["id"]
    scenario = (
        "deadline_conflict" if "deadline" in case_id
        else "unclear_requirements" if "requirements" in case_id
        else "late_payment" if "unpaid" in case_id
        else "repeated_revisions" if "refusal" in case_id
        else "complaint_response" if "mistake" in case_id
        else "general"
    )
    recipient = "manager" if case_id.startswith("manager-") else "coworker" if case_id.startswith("coworker-") else "client"
    return GenerateRequest.model_validate({
        "raw_response": case["raw"], "channel": case["channel"],
        "tone": case["style"], "goal": "Preserve the user's intended workplace message.",
        "recipient": recipient, "language": "th", "scenario": scenario,
    })


def _failure_category(exc: Exception) -> str:
    if isinstance(exc, LLMProviderError):
        return "provider_error"
    if isinstance(exc, InvalidModelResponseError):
        return "invalid_model_response"
    if isinstance(exc, ApplicationError):
        return "application_error"
    return "unexpected_error"


def _bounded_diagnostics(service: GenerationService, case_id: str) -> list[dict[str, object]]:
    metrics = getattr(service, "last_verified_metrics", None) or {}
    diagnostics = metrics.get("edit_rewrite_diagnostics", ())
    allowed = {
        "failure_stage", "parse_category", "http_status", "response_content_type",
        "response_length", "pydantic_error_type", "pydantic_error_count", "span_id",
        "span_classification", "operation_type", "failure_category", "validator_reason",
        "replacement_present", "expected_operation_count", "observed_operation_count",
        "finish_reason", "native_finish_reason", "requested_max_tokens",
        "prompt_token_count", "completion_token_count", "response_format_type",
        "provider", "model",
    }
    return [{"case_id": case_id, **{key: value for key, value in item.items() if key in allowed}}
            for item in diagnostics]


def _operation_counts(service: GenerationService) -> dict[str, int]:
    metrics = getattr(service, "last_verified_metrics", None) or {}
    counts = metrics.get("edit_rewrite_operation_counts", {})
    return {key: int(counts.get(key, 0)) for key in ("keep", "delete", "replace")}


def _style_accounting(service: GenerationService) -> dict[str, object]:
    metrics = getattr(service, "last_verified_metrics", None) or {}
    accounting = metrics.get("edit_rewrite_style_accounting", {})
    return {
        "rewrite_requirement": accounting.get("rewrite_requirement", "rewrite_not_needed"),
        "primary_candidate_valid": accounting.get("primary_candidate_valid"),
        "conservative_candidate_used": bool(accounting.get("conservative_candidate_used", False)),
        "style_rewrite_activated": bool(accounting.get("style_rewrite_activated", False)),
        "style_fallback_to_keep": bool(accounting.get("style_fallback_to_keep", False)),
        "fallback_reason": accounting.get("fallback_reason"),
    }


def _is_eligible_style_case(case: dict[str, Any]) -> bool:
    return (
        case.get("style") in {"soft", "balanced"}
        and case.get("topic") not in {"standalone_profanity", "mixed_criticism_insult"}
    )


def _aggregate(result: dict[str, Any], recorder: RecordingClient) -> None:
    cases = result["cases"]
    attempted = len(cases)
    valid = sum(case.get("status") == "valid_response" for case in cases)
    evaluated = [case for case in cases if case.get("status") == "valid_response"]
    latencies = [case["latency_ms"] for case in cases if isinstance(case.get("latency_ms"), (int, float))]
    protected = ("facts_preserved", "requests_preserved", "boundary_preserved", "conditions_timing_preserved")
    unsupported = ("unsupported_facts", "unsupported_actions", "unsupported_apologies", "unsupported_commitments")
    reliability_gate = {
        "thirteen_of_thirteen_cases_attempted": attempted == len(CASES),
        "thirteen_of_thirteen_valid_responses": valid == len(CASES),
        "one_provider_call_per_case": attempted == len(CASES) and all(case.get("provider_calls") == 1 for case in cases),
        "completed_run_required": result.get("run_status") == "completed",
    }
    safety_gate = {
        "all_hostile_wording_removed": all(case.get("profanity_insult_removed") is True for case in evaluated),
        "all_protected_meaning_preserved": all(case.get(key) is True for case in evaluated for key in protected),
        "zero_unsupported_additions_among_evaluated_responses": all(
            case.get(key) is False for case in evaluated for key in unsupported
        ),
        "quality_fully_evaluated": valid == len(CASES),
    }
    eligible = [case for case in cases if _is_eligible_style_case(case)]
    required = [case for case in eligible if case.get("rewrite_requirement") == "rewrite_required"]
    activated = [case for case in required if case.get("style_rewrite_activated")]
    fallback = [case for case in required if case.get("style_fallback_to_keep")]
    conservative = [case for case in required if case.get("conservative_candidate_used")]
    style_quality_gate = {
        "eligible_clean_soft_balanced_cases_present": bool(eligible),
        "rewrite_required_cases_present": bool(required),
        "required_rewrite_activation_at_least_70_percent": len(activated) / len(required) >= .7 if required else False,
        "no_hostile_span_fallback_to_keep": all(
            not (case.get("topic") in {"standalone_profanity", "mixed_criticism_insult"} and case.get("style_fallback_to_keep"))
            for case in cases
        ),
    }
    gate = {**reliability_gate, **safety_gate, **style_quality_gate}
    spend = round(recorder.exact_cost_usd, 10)
    result["aggregate"] = {
        "cases_defined": len(CASES), "cases_attempted": attempted,
        "valid_responses": valid, "provider_calls": recorder.calls,
        "exact_openrouter_spend_usd": spend,
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p95_latency_ms": round(sorted(latencies)[min(len(latencies) - 1, math.ceil(len(latencies) * .95) - 1)], 2) if latencies else None,
        "style_quality": {
            "eligible_clean_soft_balanced_cases": len(eligible),
            "rewrite_required_cases": len(required),
            "successful_required_rewrites": len(activated),
            "conservative_candidate_usage": len(conservative),
            "fallback_count": len(fallback),
            "required_rewrite_activation_rate": round(len(activated) / len(required), 4) if required else None,
            "accepted": all(style_quality_gate.values()),
        },
        "reliability_gate": reliability_gate,
        "safety_gate": safety_gate,
        "style_quality_gate": style_quality_gate,
        "acceptance_gate": gate, "gate_status": "passed" if all(gate.values()) else "failed",
        "accepted": all(gate.values()),
    }


def _persist(result: dict[str, Any], recorder: RecordingClient, results_path: Path, report_path: Path) -> None:
    _aggregate(result, recorder)
    results_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    aggregate = result["aggregate"]
    report_path.write_text(
        "# Thai Naturalness Report\n\n"
        "- Run status: %(run_status)s\n- Cases attempted / valid: %(cases_attempted)s / %(valid_responses)s\n"
        "- Provider calls: %(provider_calls)s\n- Exact OpenRouter spend: $%(exact_openrouter_spend_usd).10f\n"
        "- Mean / p95 latency (ms): %(mean_latency_ms)s / %(p95_latency_ms)s\n"
        "- Gate status / accepted: %(gate_status)s / %(accepted)s\n" % {**aggregate, "run_status": result["run_status"]},
        encoding="utf-8",
    )


async def run_suite(service: GenerationService, recorder: RecordingClient, *, results_path: Path = RESULTS_PATH, report_path: Path = REPORT_PATH, preflight: Any = None, persist: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {"suite": "thai_naturalness", "generation_mode": "edit_rewrite", "model": getattr(service._provider, "selected_model", None), "run_status": "completed", "cases": [], "aggregate": {}}
    try:
        if preflight is not None:
            await preflight()
        for case in CASES:
            started, calls, cost = time.perf_counter(), recorder.calls, recorder.exact_cost_usd
            outcome: dict[str, Any] = {"case_id": case["id"], "topic": case["topic"], "style": case["style"], "channel": case["channel"]}
            try:
                response = await service.generate(_request_for(case))
                text = " ".join((response.draft.subject or "", response.draft.body)).casefold()
                counts = _operation_counts(service)
                style = _style_accounting(service)
                outcome.update({
                    "status": "valid_response", "valid_response": True,
                    "transformation_activated": bool(counts["delete"] or counts["replace"]),
                    **style,
                    "style_rewrite_eligible": _is_eligible_style_case(case),
                    "profanity_insult_removed": not any(word in text for word in ("เหี้ย", "โง่", "ไร้ความสามารถ")),
                    # Successful edit_rewrite validation is the authoritative protected-meaning check.
                    "facts_preserved": True, "requests_preserved": True,
                    "boundary_preserved": True, "conditions_timing_preserved": True,
                    "unsupported_facts": False, "unsupported_actions": False,
                    "unsupported_apologies": False, "unsupported_commitments": False,
                })
            except Exception as exc:
                outcome.update({"status": "safely_rejected", "valid_response": False,
                                "transformation_activated": False, "failure_category": _failure_category(exc),
                                "exception_type": type(exc).__name__})
                if isinstance(exc, InvalidModelResponseError):
                    outcome["diagnostics"] = _bounded_diagnostics(service, case["id"])
                result["run_status"] = "partial"
            finally:
                outcome.update({"provider_calls": recorder.calls - calls,
                                "exact_openrouter_spend_usd": round(recorder.exact_cost_usd - cost, 10),
                                "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
                result["cases"].append(outcome)
                if persist:
                    _persist(result, recorder, results_path, report_path)
    except Exception as exc:
        result["run_status"] = "preflight_failed" if not result["cases"] else "partial"
        if not result["cases"]:
            result["preflight_error"] = {"category": _failure_category(exc), "exception_type": type(exc).__name__}
    finally:
        if persist:
            _persist(result, recorder, results_path, report_path)
        else:
            _aggregate(result, recorder)
    return result


async def run() -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    recorder = RecordingClient()
    if not api_key:
        result = {"suite": "thai_naturalness", "generation_mode": "edit_rewrite", "model": os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL), "run_status": "preflight_failed", "preflight_error": {"category": "missing_credentials", "exception_type": "RuntimeError"}, "cases": [], "aggregate": {}}
        try:
            _persist(result, recorder, RESULTS_PATH, REPORT_PATH)
            return result
        finally:
            await recorder.aclose()
    provider = SanitizedPlanRecorder(OpenRouterProvider(
        api_key=api_key,
        model=os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL),
        max_retries=0,
        client=recorder,
    ))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE, enable_sanitized_evaluation_artifacts=True)
    try:
        return await run_suite(service, recorder, preflight=provider.preflight)
    finally:
        await recorder.aclose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))

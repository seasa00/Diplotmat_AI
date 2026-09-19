"""Sanitized, targeted probe for three historical Thai structured-output failures."""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
import time
from pathlib import Path
from typing import Any

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import InvalidModelResponseError, LLMProviderError
from backend.app.models.requests import GenerateRequest
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider
from evaluation.edit_rewrite_transformation import SanitizedPlanRecorder
from evaluation.thai_naturalness import DEFAULT_MODEL, RecordingClient


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "thai-structured-output-probe-results.json"
REPORT_PATH = ROOT / "evaluation" / "thai-structured-output-probe-report.md"
ATTEMPTS_PER_CASE = 3

# Fixed synthetic inputs. They are used only in memory and never written to artifacts.
CASES = (
    {"id": "standalone-profanity-balanced-chat", "raw": "เหี้ย! กรุณายืนยันสถานะงาน", "channel": "chat", "tone": "balanced", "recipient": "client", "scenario": "general"},
    {"id": "mixed-criticism-insult-soft-email", "raw": "รายละเอียดงานไม่ชัดเจน โง่จริง ๆ!", "channel": "email", "tone": "soft", "recipient": "client", "scenario": "unclear_requirements"},
    {"id": "professional-control-balanced-email", "raw": "กรุณายืนยันขอบเขตงานก่อนเริ่มดำเนินการ", "channel": "email", "tone": "balanced", "recipient": "client", "scenario": "general"},
)

METADATA_FIELDS = (
    "case_id", "attempt_number", "status", "parse_category", "finish_reason",
    "native_finish_reason", "prompt_token_count", "completion_token_count",
    "requested_max_tokens", "response_format_type", "response_content_length",
    "provider", "model", "provider_calls", "cost_usd", "latency_ms",
)


def _request_for(case: dict[str, str]) -> GenerateRequest:
    return GenerateRequest.model_validate({
        "raw_response": case["raw"], "channel": case["channel"], "tone": case["tone"],
        "goal": "Preserve the user's intended workplace message.", "recipient": case["recipient"],
        "language": "th", "scenario": case["scenario"],
    })


def _diagnostics(service: GenerationService) -> dict[str, object]:
    metrics = getattr(service, "last_verified_metrics", None) or {}
    entries = metrics.get("edit_rewrite_diagnostics", ())
    if entries:
        return dict(entries[-1])
    provider = getattr(service, "_provider", None)
    diagnostics = getattr(provider, "last_response_diagnostics", {}) or {}
    if diagnostics:
        return dict(diagnostics)
    wrapped_provider = getattr(provider, "_provider", None)
    return dict(getattr(wrapped_provider, "last_response_diagnostics", {}) or {})


def _metadata(*, case_id: str, attempt_number: int, status: str, diagnostics: dict[str, object],
              service: GenerationService, provider_calls: int, cost_usd: float, latency_ms: float) -> dict[str, object]:
    provider = getattr(service, "_provider", None)
    result = {
        "case_id": case_id, "attempt_number": attempt_number, "status": status,
        "parse_category": diagnostics.get("parse_category"),
        "finish_reason": diagnostics.get("finish_reason"),
        "native_finish_reason": diagnostics.get("native_finish_reason"),
        "prompt_token_count": diagnostics.get("prompt_token_count"),
        "completion_token_count": diagnostics.get("completion_token_count"),
        "requested_max_tokens": diagnostics.get("requested_max_tokens"),
        "response_format_type": diagnostics.get("response_format_type"),
        "response_content_length": diagnostics.get("response_length"),
        "provider": diagnostics.get("provider") or getattr(provider, "provider_name", None) or "openrouter",
        "model": diagnostics.get("model") or getattr(provider, "selected_model", None),
        "provider_calls": provider_calls, "cost_usd": round(cost_usd, 10),
        "latency_ms": round(latency_ms, 2),
    }
    return {field: result[field] for field in METADATA_FIELDS}


def _aggregate(result: dict[str, Any], recorder: RecordingClient) -> None:
    attempts = result["attempts"]
    latencies = [item["latency_ms"] for item in attempts]
    grouped: dict[str, int] = {}
    for item in attempts:
        if item["status"] != "valid_response":
            key = str(item["finish_reason"] or "unknown")
            grouped[key] = grouped.get(key, 0) + 1
    result["aggregate"] = {
        "attempts_completed": len(attempts),
        "valid_responses": sum(item["status"] == "valid_response" for item in attempts),
        "truncated_json_count": sum(item["parse_category"] == "truncated_json" for item in attempts),
        "failures_by_finish_reason": grouped,
        "provider_calls": recorder.calls,
        "exact_spend_usd": round(recorder.exact_cost_usd, 10),
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p95_latency_ms": round(sorted(latencies)[min(len(latencies) - 1, math.ceil(len(latencies) * .95) - 1)], 2) if latencies else None,
    }


def _persist(result: dict[str, Any], recorder: RecordingClient, results_path: Path, report_path: Path) -> None:
    _aggregate(result, recorder)
    results_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    aggregate = result["aggregate"]
    report_path.write_text(
        "# Thai Structured-Output Reliability Probe\n\n"
        f"- Run status: {result['run_status']}\n"
        f"- Attempts completed / valid: {aggregate['attempts_completed']} / {aggregate['valid_responses']}\n"
        f"- Truncated JSON: {aggregate['truncated_json_count']}\n"
        f"- Failures by finish reason: {aggregate['failures_by_finish_reason']}\n"
        f"- Provider calls / exact spend: {aggregate['provider_calls']} / ${aggregate['exact_spend_usd']:.10f}\n"
        f"- Mean / p95 latency (ms): {aggregate['mean_latency_ms']} / {aggregate['p95_latency_ms']}\n",
        encoding="utf-8",
    )


async def run_probe(service: GenerationService, recorder: RecordingClient, *, results_path: Path = RESULTS_PATH,
                    report_path: Path = REPORT_PATH, preflight: Any = None, persist: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {"suite": "thai_structured_output_probe", "generation_mode": "edit_rewrite", "run_status": "completed", "attempts": [], "aggregate": {}}
    try:
        if preflight is not None:
            await preflight()
        for case in CASES:
            for attempt_number in range(1, ATTEMPTS_PER_CASE + 1):
                started, calls, cost = time.perf_counter(), recorder.calls, recorder.exact_cost_usd
                status, diagnostics = "valid_response", {}
                try:
                    await service.generate(_request_for(case))
                    diagnostics = _diagnostics(service)
                except InvalidModelResponseError:
                    status, diagnostics = "invalid_model_response", _diagnostics(service)
                    result["run_status"] = "partial"
                except LLMProviderError:
                    status, diagnostics = "provider_error", _diagnostics(service)
                    result["run_status"] = "partial"
                except Exception:
                    status = "failure"
                    result["run_status"] = "partial"
                result["attempts"].append(_metadata(
                    case_id=case["id"], attempt_number=attempt_number, status=status,
                    diagnostics=diagnostics, service=service, provider_calls=recorder.calls - calls,
                    cost_usd=recorder.exact_cost_usd - cost,
                    latency_ms=(time.perf_counter() - started) * 1000,
                ))
                if persist:
                    _persist(result, recorder, results_path, report_path)
    except Exception:
        result["run_status"] = "preflight_failed" if not result["attempts"] else "partial"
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
        result = {"suite": "thai_structured_output_probe", "generation_mode": "edit_rewrite", "run_status": "preflight_failed", "attempts": [], "aggregate": {}}
        try:
            _persist(result, recorder, RESULTS_PATH, REPORT_PATH)
            return result
        finally:
            await recorder.aclose()
    provider = SanitizedPlanRecorder(OpenRouterProvider(api_key=api_key, model=os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL), max_retries=0, client=recorder))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE, enable_sanitized_evaluation_artifacts=True)
    try:
        return await run_probe(service, recorder, preflight=provider.preflight)
    finally:
        await recorder.aclose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))

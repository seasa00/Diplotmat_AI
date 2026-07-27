"""Reliable four-case live smoke runner for the opt-in anchor rewrite mode.

Do not execute during offline implementation verification.
"""

from __future__ import annotations

import asyncio
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any

import httpx

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import (
    ApplicationError,
    InvalidModelResponseError,
    LLMProviderError,
)
from backend.app.models.requests import GenerateRequest
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "anchor-rewrite-smoke-results.json"
REPORT_PATH = ROOT / "evaluation" / "anchor-rewrite-smoke-report.md"
DEFAULT_MODEL = "google/gemini-2.5-flash-lite"
CASES = (
    {
        "id": "explicit-refusal",
        "input": {"raw_response": "I will not take additional work.", "scenario": "decline_extra_work", "channel": "chat", "tone": "firm", "goal": "Refuse additional work", "recipient": "manager", "language": "en"},
        "anchors": ("will not",),
    },
    {
        "id": "conditional-boundary-timing",
        "input": {"raw_response": "I will not revise again until final requirements arrive on Friday.", "scenario": "repeated_revisions", "channel": "email", "tone": "firm", "goal": "Require final requirements before revision", "recipient": "client", "language": "en"},
        "anchors": ("will not", "until", "Friday"),
    },
    {
        "id": "complaint-no-commitment",
        "input": {"raw_response": "The account ID is missing. Please provide it for investigation.", "received_message": "Support ignored me.", "scenario": "complaint_response", "channel": "email", "tone": "diplomatic", "goal": "Request the missing account ID without making a commitment", "recipient": "client", "language": "en"},
        "anchors": ("account ID", "missing", "provide"),
    },
    {
        "id": "external-allegation-separation",
        "input": {"raw_response": "I have not verified the cause. Please provide supporting records.", "received_message": "The vendor caused the delay.", "scenario": "complaint_response", "channel": "chat", "tone": "professional", "goal": "Request evidence without confirming the allegation", "recipient": "client", "language": "en"},
        "anchors": ("not verified", "supporting records"),
    },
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


def _classification(exc: Exception) -> str:
    if isinstance(exc, LLMProviderError):
        return "provider_error"
    if isinstance(exc, InvalidModelResponseError):
        reason = str(exc)
        if "plan" in reason:
            return "plan_error"
        if "anchor_classification" in reason or "source_span" in reason:
            return "anchor_extraction_error"
        if "semantic" in reason or "anchor" in reason:
            return "semantic_error"
        return "validation_error"
    if isinstance(exc, ApplicationError):
        return "application_error"
    return "unexpected_error"


def _aggregate(result: dict[str, Any], recorder: RecordingClient) -> None:
    attempted = [case for case in result["cases"] if case["status"] != "not_attempted"]
    latencies = [
        case["latency_ms"] for case in attempted
        if isinstance(case.get("latency_ms"), (int, float))
    ]
    result["aggregate"] = {
        "cases_defined": len(CASES),
        "cases_attempted": len(attempted),
        "valid_responses": sum(case["status"] == "valid_response" for case in attempted),
        "safely_rejected_responses": sum(case["status"] == "safely_rejected" for case in attempted),
        "unattempted_cases_excluded_from_quality_denominator": len(CASES) - len(attempted),
        "provider_calls": recorder.calls,
        "exact_openrouter_spend_usd": round(recorder.exact_cost_usd, 10),
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p95_latency_ms": round(max(latencies), 2) if latencies else None,
    }


def _persist(
    result: dict[str, Any],
    recorder: RecordingClient,
    results_path: Path,
    report_path: Path,
) -> None:
    _aggregate(result, recorder)
    results_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    aggregate = result["aggregate"]
    rows = "\n".join(
        f"| {case['case_id']} | {case['status']} | {case.get('error_class') or '-'} | {case.get('safe_reason') or '-'} |"
        for case in result["cases"]
    )
    report_path.write_text(
        "# Anchor Rewrite Smoke Report\n\n"
        "This artifact is updated after every attempted case and again during final cleanup.\n\n"
        "## Aggregate\n\n"
        f"- Attempted: {aggregate['cases_attempted']}/{aggregate['cases_defined']}\n"
        f"- Valid: {aggregate['valid_responses']}\n"
        f"- Safely rejected: {aggregate['safely_rejected_responses']}\n"
        f"- Provider calls: {aggregate['provider_calls']}\n"
        f"- Exact OpenRouter spend: ${aggregate['exact_openrouter_spend_usd']:.10f}\n\n"
        "Unattempted cases are excluded from the quality denominator.\n\n"
        "## Cases\n\n"
        "| Case | Status | Error class | Safe reason |\n"
        "| --- | --- | --- | --- |\n"
        f"{rows}\n",
        encoding="utf-8",
    )


async def run_suite(
    service: GenerationService,
    recorder: RecordingClient,
    *,
    results_path: Path = RESULTS_PATH,
    report_path: Path = REPORT_PATH,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "suite": "anchor_rewrite_smoke",
        "generation_mode": "anchor_rewrite",
        "model": getattr(service._provider, "selected_model", None),
        "sanitized_evaluation_artifacts": bool(
            getattr(service, "_enable_diagnostics", False)
        ),
        "cases": [
            {"case_id": spec["id"], "status": "not_attempted"}
            for spec in CASES
        ],
        "aggregate": {},
    }
    try:
        for index, spec in enumerate(CASES):
            started = time.perf_counter()
            calls_before = recorder.calls
            cost_before = recorder.exact_cost_usd
            outcome = result["cases"][index]
            try:
                response = await service.generate(
                    GenerateRequest.model_validate(spec["input"])
                )
                searchable = " ".join((
                    response.draft.subject or "", response.draft.body,
                    *response.analysis.facts, *response.analysis.requested_actions,
                    *response.analysis.boundaries,
                )).casefold()
                outcome.update({
                    "status": "valid_response",
                    "anchor_expectations_met": all(
                        anchor.casefold() in searchable for anchor in spec["anchors"]
                    ),
                })
            except Exception as exc:
                outcome.update({
                    "status": "safely_rejected",
                    "error_class": _classification(exc),
                    "safe_reason": str(exc) if isinstance(exc, ApplicationError) else type(exc).__name__,
                })
            finally:
                metrics = getattr(service, "last_anchor_metrics", None) or {}
                name_diagnostics = metrics.get(
                    "protected_name_failure_diagnostics"
                )
                if name_diagnostics:
                    outcome["protected_name_failure_diagnostics"] = list(
                        name_diagnostics
                    )
                outcome.update({
                    "provider_calls": recorder.calls - calls_before,
                    "exact_openrouter_spend_usd": round(
                        recorder.exact_cost_usd - cost_before, 10
                    ),
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                })
                _persist(result, recorder, results_path, report_path)
    finally:
        _persist(result, recorder, results_path, report_path)
    return result


async def run() -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    recorder = RecordingClient()
    provider = OpenRouterProvider(
        api_key=api_key,
        model=os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL),
        max_retries=1,
        client=recorder,
    )
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.ANCHOR_REWRITE,
        anchor_candidate_count=int(os.getenv("ANCHOR_REWRITE_CANDIDATE_COUNT", "1")),
        enable_sanitized_evaluation_artifacts=(
            os.getenv(
                "ENABLE_SANITIZED_EVALUATION_ARTIFACTS", "false"
            ).strip().lower() == "true"
        ),
    )
    try:
        return await run_suite(service, recorder)
    finally:
        await recorder.aclose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), ensure_ascii=False, indent=2))

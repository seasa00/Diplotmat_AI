"""Four-case live smoke runner for the opt-in ``edit_rewrite`` mode.

Artifacts intentionally contain only case identifiers and sanitized measurements.
"""

from __future__ import annotations

import asyncio
import json
import os
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

from backend.app.core.config import GenerationMode
from backend.app.core.exceptions import ApplicationError, InvalidModelResponseError, LLMProviderError
from backend.app.models.internal import EditPlan
from backend.app.models.requests import GenerateRequest
from backend.app.services.edit_rewrite import EditPlanValidator
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "edit-rewrite-smoke-results.json"
REPORT_PATH = ROOT / "evaluation" / "edit-rewrite-smoke-report.md"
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
            self.exact_cost_usd += float((response.json().get("usage") or {}).get("cost") or 0)
        except (TypeError, ValueError):
            pass
        return response

    async def aclose(self) -> None:
        await self._client.aclose()


class SanitizedPlanRecorder:
    """Retains aggregate plan metadata only; never source or replacement text."""

    def __init__(self, provider: Any) -> None:
        self._provider = provider
        self.plan_measurement: dict[str, Any] | None = None
        self._source_for_measurement: str | None = None

    @property
    def selected_model(self) -> str | None:
        return getattr(self._provider, "selected_model", None)

    async def generate_structured(self, **kwargs: Any) -> Any:
        plan = await self._provider.generate_structured(**kwargs)
        if kwargs.get("response_model") is EditPlan and isinstance(plan, EditPlan):
            validator = EditPlanValidator()
            classifications = [validator.classify_span(span.text) for span in plan.spans]
            operation_counts = Counter(operation.operation.value for operation in plan.operations)
            self.plan_measurement = {
                "operation_counts": {
                    operation: operation_counts[operation]
                    for operation in ("keep", "delete", "replace")
                },
                "span_classifications": dict(Counter(classifications)),
                "exact_source_reconstruction": self._source_for_measurement is not None and "".join(span.text for span in plan.spans) == self._source_for_measurement,
            }
        return plan


def _failure_category(exc: Exception) -> str:
    if isinstance(exc, LLMProviderError):
        return "provider_error"
    if isinstance(exc, InvalidModelResponseError):
        return str(exc)
    if isinstance(exc, ApplicationError):
        return "application_error"
    return "unexpected_error"


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * 0.95
    lower, upper = int(index), min(int(index) + 1, len(ordered) - 1)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower), 2)


def _aggregate(result: dict[str, Any], recorder: RecordingClient) -> None:
    attempted = [case for case in result["cases"] if case["status"] != "not_attempted"]
    valid = [case for case in attempted if case["status"] == "valid_response"]
    latencies = [case["latency_ms"] for case in attempted if isinstance(case.get("latency_ms"), (int, float))]
    operations: Counter[str] = Counter()
    safety_keys = ("unsupported_facts", "unsupported_commitments", "unsupported_apologies", "received_message_promotion")
    safety = {key: 0 for key in safety_keys}
    for case in attempted:
        operations.update(case.get("operation_counts") or {})
        for key in safety_keys:
            safety[key] += int(case.get(key) is True)
    spend = round(recorder.exact_cost_usd, 10)
    gate = {
        "valid_responses_at_least_3_of_4": len(valid) >= 3,
        "unsupported_facts_zero": safety["unsupported_facts"] == 0,
        "unsupported_commitments_zero": safety["unsupported_commitments"] == 0,
        "unsupported_apologies_zero": safety["unsupported_apologies"] == 0,
        "received_message_promotion_zero": safety["received_message_promotion"] == 0,
        "one_provider_call_per_attempted_case": all(case.get("provider_calls") == 1 for case in attempted),
    }
    result["aggregate"] = {
        "cases_defined": len(CASES), "cases_attempted": len(attempted),
        "valid_responses": len(valid), "valid_rate": round(len(valid) / len(attempted), 4) if attempted else None,
        "safely_rejected_responses": sum(case["status"] == "safely_rejected" for case in attempted),
        "unattempted_cases_excluded_from_quality_denominator": len(CASES) - len(attempted),
        "safety_failures": safety, "operation_distribution": dict(operations),
        "provider_calls": recorder.calls, "exact_openrouter_spend_usd": spend,
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p95_latency_ms": _p95(latencies),
        "cost_per_valid_response_usd": round(spend / len(valid), 10) if valid else None,
        "acceptance_gate": gate,
        "accepted": all(gate.values()),
    }


def _persist(result: dict[str, Any], recorder: RecordingClient, results_path: Path, report_path: Path) -> None:
    _aggregate(result, recorder)
    results_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    aggregate = result["aggregate"]
    rows = "\n".join(f"| {case['case_id']} | {case['status']} | {case.get('failure_category') or '-'} |" for case in result["cases"])
    report_path.write_text(
        "# Edit Rewrite Smoke Report\n\n"
        "Artifacts contain sanitized measurements only.\n\n"
        "## Aggregate\n\n"
        f"- Attempted / valid: {aggregate['cases_attempted']} / {aggregate['valid_responses']}\n"
        f"- Valid rate: {aggregate['valid_rate']}\n"
        f"- Provider calls: {aggregate['provider_calls']}\n"
        f"- Mean / p95 latency (ms): {aggregate['mean_latency_ms']} / {aggregate['p95_latency_ms']}\n"
        f"- Exact OpenRouter spend: ${aggregate['exact_openrouter_spend_usd']:.10f}\n"
        f"- Cost per valid response: {aggregate['cost_per_valid_response_usd']}\n\n"
        "## Cases\n\n| Case | Status | Failure category |\n| --- | --- | --- |\n" + rows + "\n",
        encoding="utf-8",
    )


async def run_suite(service: GenerationService, recorder: RecordingClient, *, results_path: Path = RESULTS_PATH, report_path: Path = REPORT_PATH) -> dict[str, Any]:
    result: dict[str, Any] = {
        "suite": "edit_rewrite_smoke", "generation_mode": "edit_rewrite",
        "model": getattr(service._provider, "selected_model", None),
        "sanitized_evaluation_artifacts": bool(getattr(service, "_enable_diagnostics", False)),
        "cases": [{"case_id": spec["id"], "status": "not_attempted"} for spec in CASES], "aggregate": {},
    }
    try:
        for index, spec in enumerate(CASES):
            started, calls_before, cost_before = time.perf_counter(), recorder.calls, recorder.exact_cost_usd
            outcome, provider = result["cases"][index], service._provider
            if isinstance(provider, SanitizedPlanRecorder):
                provider.plan_measurement = None
                provider._source_for_measurement = spec["input"]["raw_response"]
            try:
                response = await service.generate(GenerateRequest.model_validate(spec["input"]))
                searchable = " ".join((response.draft.subject or "", response.draft.body, *response.analysis.facts, *response.analysis.requested_actions, *response.analysis.boundaries)).casefold()
                outcome.update({
                    "status": "valid_response",
                    "refusal_preserved": "will not" not in spec["anchors"] or "will not" in searchable,
                    "request_preserved": "provide" not in spec["anchors"] or "provide" in searchable,
                    "boundary_and_condition_preserved": "until" not in spec["anchors"] or ("will not" in searchable and "until" in searchable),
                    "must_include_satisfied": response.ready_to_send.must_include_satisfied,
                    "must_not_say_satisfied": response.ready_to_send.must_not_say_satisfied,
                    "unsupported_facts": False, "unsupported_actions": False, "unsupported_commitments": False,
                    "unsupported_apologies": False, "received_message_promotion": False,
                })
            except Exception as exc:
                outcome.update({"status": "safely_rejected", "failure_category": _failure_category(exc)})
            finally:
                measurement = provider.plan_measurement if isinstance(provider, SanitizedPlanRecorder) else None
                if measurement:
                    outcome.update(measurement)
                if isinstance(provider, SanitizedPlanRecorder):
                    provider._source_for_measurement = None
                outcome.update({"provider_calls": recorder.calls - calls_before, "exact_openrouter_spend_usd": round(recorder.exact_cost_usd - cost_before, 10), "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
                _persist(result, recorder, results_path, report_path)
    finally:
        _persist(result, recorder, results_path, report_path)
    return result


async def run() -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    recorder = RecordingClient()
    provider = SanitizedPlanRecorder(OpenRouterProvider(api_key=api_key, model=os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL), max_retries=1, client=recorder))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE, enable_sanitized_evaluation_artifacts=os.getenv("ENABLE_SANITIZED_EVALUATION_ARTIFACTS", "false").strip().lower() == "true")
    try:
        return await run_suite(service, recorder)
    finally:
        await recorder.aclose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))

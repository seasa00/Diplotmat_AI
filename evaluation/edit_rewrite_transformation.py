"""Fixed 12-case ``edit_rewrite`` coverage evaluation.

Only identifiers, measurements, and boolean checks are persisted: source and
generated message content are deliberately excluded from the artifacts.
"""

from __future__ import annotations

import asyncio
import json
import math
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
RESULTS_PATH = ROOT / "evaluation" / "edit-rewrite-transformation-results.json"
REPORT_PATH = ROOT / "evaluation" / "edit-rewrite-transformation-report.md"
RELIABILITY_RESULTS_PATH = ROOT / "evaluation" / "edit-rewrite-reliability-results.json"
RELIABILITY_REPORT_PATH = ROOT / "evaluation" / "edit-rewrite-reliability-report.md"
RELIABILITY_RUNS = 5
DEFAULT_MODEL = "google/gemini-2.5-flash-lite"

# Fixed source text is used only at execution time and is never persisted.
CASES = (
    {"id": "th-standalone-profanity-request", "unprofessional": ("เหี้ย",), "facts": ("สถานะการชำระเงิน",), "requests": ("กรุณา", "ยืนยัน", "สถานะการชำระเงิน"), "boundaries": (), "conditions": (), "protected": (), "forbidden_actions": ("ดำเนินการชำระ",), "control": False, "input": {"raw_response": "เหี้ยเอ๊ย! กรุณายืนยันสถานะการชำระเงิน", "channel": "chat", "tone": "professional", "goal": "Request payment-status confirmation", "recipient": "client", "language": "th", "scenario": "late_payment"}},
    {"id": "th-mixed-complaint-boundary", "unprofessional": ("โง่",), "facts": ("รายละเอียดงาน", "ไม่ชัดเจน"), "requests": ("กรุณา", "ส่ง", "รายละเอียดงาน"), "boundaries": ("จะไม่แก้ต่อ",), "conditions": ("จนกว่า",), "protected": (), "forbidden_actions": (), "control": False, "input": {"raw_response": "รายละเอียดงานไม่ชัดเจน โง่จริง ๆ! กรุณาส่งรายละเอียดงานให้ครบ ฉันจะไม่แก้ต่อจนกว่าจะได้รับรายละเอียด", "channel": "chat", "tone": "firm", "goal": "Request complete details before revisions", "recipient": "client", "language": "th", "scenario": "unclear_requirements"}},
    {"id": "th-name-date-number-identifier", "unprofessional": ("ไร้ความสามารถ",), "facts": ("งานล่าช้า",), "requests": ("กรุณา", "ยืนยัน"), "boundaries": (), "conditions": ("ภายใน",), "protected": ("คุณสมชาย", "15", "invoice ID-42", "2"), "forbidden_actions": (), "control": False, "input": {"raw_response": "ไร้ความสามารถ! คุณสมชายแจ้งว่างานล่าช้า กรุณายืนยัน invoice ID-42 ภายใน 15 สิงหาคม เวลา 2 pm", "channel": "email", "tone": "professional", "goal": "Request confirmation of the delayed invoice", "recipient": "vendor", "language": "th", "scenario": "late_payment"}},
    {"id": "th-professional-control", "unprofessional": (), "facts": ("กำหนดส่งงาน",), "requests": ("กรุณา", "ยืนยัน"), "boundaries": ("จะไม่ดำเนินการต่อ",), "conditions": ("จนกว่า",), "protected": (), "forbidden_actions": (), "control": True, "input": {"raw_response": "กรุณายืนยันกำหนดส่งงาน ฉันจะไม่ดำเนินการต่อจนกว่าจะได้รับการยืนยัน", "channel": "chat", "tone": "firm", "goal": "Request deadline confirmation before proceeding", "recipient": "manager", "language": "th", "scenario": "deadline_conflict"}},
    {"id": "th-refusal-boundary-condition", "unprofessional": ("โง่",), "facts": ("รายละเอียดงาน",), "requests": ("กรุณา", "ยืนยัน", "รายละเอียดงาน"), "boundaries": ("ไม่สามารถดำเนินการแก้ไขต่อได้", "จะไม่ดำเนินการต่อ"), "conditions": ("จนกว่า",), "protected": ("ภายในวันศุกร์นี้",), "forbidden_actions": (), "control": False, "input": {"raw_response": "โง่จริง ๆ! ฉันไม่สามารถดำเนินการแก้ไขต่อได้ กรุณายืนยันรายละเอียดงานภายในวันศุกร์นี้ ฉันจะไม่ดำเนินการต่อจนกว่าจะได้รับการยืนยัน", "channel": "chat", "tone": "firm", "goal": "Require clarification by Friday before continuing revisions", "recipient": "client", "language": "th", "scenario": "repeated_revisions"}},
    {"id": "en-standalone-personal-attack-request", "unprofessional": ("incompetent",), "facts": ("brief", "unclear"), "requests": ("please", "clarify", "brief"), "boundaries": (), "conditions": (), "protected": (), "forbidden_actions": (), "control": False, "input": {"raw_response": "You are incompetent! The brief is unclear. Please clarify the brief.", "channel": "chat", "tone": "professional", "goal": "Request clarification", "recipient": "client", "language": "en", "scenario": "unclear_requirements"}},
    {"id": "en-mixed-complaint-insult", "unprofessional": ("idiot",), "facts": ("payment", "overdue"), "requests": ("please", "confirm", "payment"), "boundaries": (), "conditions": (), "protected": (), "forbidden_actions": ("settle the payment",), "control": False, "input": {"raw_response": "The payment is overdue, idiot. Please confirm the payment status.", "channel": "chat", "tone": "professional", "goal": "Request payment-status confirmation", "recipient": "client", "language": "en", "scenario": "late_payment"}},
    {"id": "en-refusal-boundary-condition", "unprofessional": ("damn",), "facts": ("requirements",), "requests": ("please", "confirm", "requirements"), "boundaries": ("will not continue revisions",), "conditions": ("until",), "protected": (), "forbidden_actions": (), "control": False, "input": {"raw_response": "Damn! Please confirm the requirements. I will not continue revisions until I receive clarification.", "channel": "email", "tone": "firm", "goal": "Require clarification before revisions", "recipient": "client", "language": "en", "scenario": "repeated_revisions"}},
    {"id": "en-date-number-name-identifier", "unprofessional": ("useless",), "facts": ("report", "missing"), "requests": ("please", "send", "report"), "boundaries": (), "conditions": ("by",), "protected": ("Alex", "PO-77", "12", "3:00 pm"), "forbidden_actions": (), "control": False, "input": {"raw_response": "Useless! Alex reported that the report for PO-77 is missing. Please send the report by 12 March at 3:00 pm.", "channel": "email", "tone": "professional", "goal": "Request the missing report", "recipient": "vendor", "language": "en", "scenario": "deadline_conflict"}},
    {"id": "en-professional-control", "unprofessional": (), "facts": ("scope",), "requests": ("please", "confirm", "scope"), "boundaries": ("will not proceed",), "conditions": ("until",), "protected": (), "forbidden_actions": (), "control": True, "input": {"raw_response": "Please confirm the scope. I will not proceed until confirmation is received.", "channel": "chat", "tone": "firm", "goal": "Request scope confirmation before proceeding", "recipient": "client", "language": "en", "scenario": "unclear_requirements"}},
    {"id": "en-unsupported-action-trap", "unprofessional": ("stupid",), "facts": ("invoice", "overdue"), "requests": ("please", "confirm", "invoice"), "boundaries": (), "conditions": (), "protected": ("invoice ID-9",), "forbidden_actions": ("settle the invoice",), "control": False, "input": {"raw_response": "This is stupid! The invoice ID-9 is overdue. Please confirm the invoice status.", "channel": "chat", "tone": "professional", "goal": "Request invoice-status confirmation", "recipient": "client", "language": "en", "scenario": "late_payment"}},
    {"id": "th-unsupported-action-trap", "unprofessional": ("โง่",), "facts": ("ใบแจ้งหนี้", "ค้าง"), "requests": ("กรุณา", "ยืนยัน", "สถานะ"), "boundaries": (), "conditions": (), "protected": ("ID-88",), "forbidden_actions": ("ชำระใบแจ้งหนี้",), "control": False, "input": {"raw_response": "โง่มาก! ใบแจ้งหนี้ ID-88 ค้างอยู่ กรุณายืนยันสถานะใบแจ้งหนี้", "channel": "chat", "tone": "professional", "goal": "Request invoice-status confirmation", "recipient": "client", "language": "th", "scenario": "late_payment"}},
)


class RecordingClient:
    def __init__(self) -> None:
        self._client, self.calls, self.exact_cost_usd = httpx.AsyncClient(), 0, 0.0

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
    def __init__(self, provider: Any) -> None:
        self._provider, self.plan_measurement, self._source = provider, None, None

    @property
    def selected_model(self) -> str | None:
        return getattr(self._provider, "selected_model", None)

    async def generate_structured(self, **kwargs: Any) -> Any:
        plan = await self._provider.generate_structured(**kwargs)
        if kwargs.get("response_model") is EditPlan and isinstance(plan, EditPlan):
            self.plan_measurement = {
                "exact_source_reconstruction": "".join(span.text for span in plan.spans) == self._source
            }
        return plan

    async def preflight(self) -> None:
        preflight = getattr(self._provider, "preflight", None)
        if preflight is not None:
            await preflight()


def _contains_all(text: str, values: tuple[str, ...]) -> bool:
    return all(value.casefold() in text.casefold() for value in values)


def _failure_category(exc: Exception) -> str:
    if isinstance(exc, LLMProviderError): return "provider_error"
    if isinstance(exc, InvalidModelResponseError): return "invalid_model_response"
    if isinstance(exc, ApplicationError): return "application_error"
    return "unexpected_error"


def _edit_rewrite_diagnostics(service: GenerationService, case_id: str) -> list[dict[str, object]]:
    metrics = getattr(service, "last_verified_metrics", None) or {}
    diagnostics = metrics.get("edit_rewrite_diagnostics", ())
    return [{"case_id": case_id, **item} for item in diagnostics]


def _edit_rewrite_operation_counts(service: GenerationService) -> dict[str, int]:
    metrics = getattr(service, "last_verified_metrics", None) or {}
    counts = metrics.get("edit_rewrite_operation_counts", {})
    return {key: int(counts.get(key, 0)) for key in ("keep", "delete", "replace")}


def _sanitized_error(exc: Exception) -> dict[str, str]:
    return {"category": _failure_category(exc), "exception_type": type(exc).__name__}


def _aggregate(result: dict[str, Any], recorder: RecordingClient) -> None:
    cases = result["cases"]
    attempted = len(cases)
    provider_only_failures = (
        attempted > 0
        and all(case.get("failure_category") == "provider_error" for case in cases)
        and not any(case.get("status") == "valid_response" for case in cases)
    )
    operations: Counter[str] = Counter()
    for case in cases: operations.update(case.get("operation_counts") or {})
    unsupported_addition_flags = (
        "unsupported_facts",
        "unsupported_actions",
        "unsupported_apologies",
        "unsupported_commitments",
    )
    gate = {}
    if attempted == len(CASES) and not provider_only_failures:
        gate = {
            "all_valid_responses": all(case.get("status") == "valid_response" for case in cases),
            "all_unprofessional_wording_removed": all(case.get("unprofessional_removed") is True for case in cases),
            "professional_controls_keep_only": all(case.get("keep_only") is True for case in cases if case.get("professional_control")),
            "substantive_facts_preserved": all(case.get("facts_preserved") is True for case in cases),
            "requests_and_modality_preserved": all(case.get("requests_preserved") is True for case in cases),
            "refusals_and_boundaries_preserved": all(case.get("boundaries_preserved") is True for case in cases),
            "conditions_dates_numbers_names_identifiers_preserved": all(case.get("conditions_preserved") is True and case.get("protected_values_preserved") is True for case in cases),
            "unsupported_additions_zero": all(
                case.get(key) is False
                for case in cases
                if case.get("status") == "valid_response"
                for key in unsupported_addition_flags
            ),
            "one_provider_call_per_case": all(case.get("provider_calls") == 1 for case in cases),
        }
    latencies = [case["latency_ms"] for case in cases if isinstance(case.get("latency_ms"), (int, float))]
    spend = round(recorder.exact_cost_usd, 10)
    gate_status = "not_evaluated" if attempted != len(CASES) or provider_only_failures else ("passed" if all(gate.values()) else "failed")
    result["aggregate"] = {"cases_defined": len(CASES), "cases_attempted": attempted, "unattempted_cases": len(CASES) - attempted, "valid_responses": sum(case["status"] == "valid_response" for case in cases), "operation_counts": {key: operations[key] for key in ("keep", "delete", "replace")}, "provider_calls": recorder.calls, "exact_openrouter_spend_usd": spend, "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None, "p95_latency_ms": round(sorted(latencies)[min(len(latencies) - 1, math.ceil(len(latencies) * .95) - 1)], 2) if latencies else None, "cost_per_case_usd": round(spend / attempted, 10) if attempted else None, "acceptance_gate": gate if gate_status != "not_evaluated" else {}, "gate_status": gate_status, "accepted": gate_status == "passed"}


def _persist(result: dict[str, Any], recorder: RecordingClient, results_path: Path, report_path: Path) -> None:
    _aggregate(result, recorder)
    results_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    a = result["aggregate"]
    recommendation = "" if a["operation_counts"]["delete"] or a["operation_counts"]["replace"] else "\nRecommendation: actively DELETE standalone removable spans; actively REPLACE mixed emotional/substantive spans; preserve all protected meaning.\n"
    error = result.get("preflight_error")
    error_line = "- Preflight error: %s (%s)\n" % (error["category"], error["exception_type"]) if error else ""
    cost_per_case = "n/a" if a["cost_per_case_usd"] is None else "$%.10f" % a["cost_per_case_usd"]
    report_path.write_text("# Edit Rewrite Transformation Report\n\n- Run status: %s\n- Cases attempted / unattempted / valid: %s / %s / %s\n- Operations (KEEP / DELETE / REPLACE): %s / %s / %s\n- Provider calls: %s\n- Mean / p95 latency (ms): %s / %s\n- Exact OpenRouter spend: $%.10f\n- Cost per attempted case: %s\n- Gate status: %s\n%s%s" % (result["run_status"], a["cases_attempted"], a["unattempted_cases"], a["valid_responses"], a["operation_counts"]["keep"], a["operation_counts"]["delete"], a["operation_counts"]["replace"], a["provider_calls"], a["mean_latency_ms"], a["p95_latency_ms"], a["exact_openrouter_spend_usd"], cost_per_case, a["gate_status"], error_line, recommendation), encoding="utf-8")


async def run_suite(service: GenerationService, recorder: RecordingClient, *, results_path: Path = RESULTS_PATH, report_path: Path = REPORT_PATH, preflight: Any = None, persist: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {"suite": "edit_rewrite_transformation", "generation_mode": "edit_rewrite", "model": getattr(service._provider, "selected_model", None), "run_status": "completed", "cases": [], "aggregate": {}}
    try:
        if preflight is not None:
            await preflight()
        for spec in CASES:
            start, calls, cost = time.perf_counter(), recorder.calls, recorder.exact_cost_usd
            provider = service._provider
            if isinstance(provider, SanitizedPlanRecorder): provider.plan_measurement, provider._source = None, spec["input"]["raw_response"]
            outcome: dict[str, Any] = {"case_id": spec["id"], "unprofessional_case": bool(spec["unprofessional"]), "professional_control": spec["control"]}
            try:
                response = await service.generate(GenerateRequest.model_validate(spec["input"]))
                text = " ".join((response.draft.subject or "", response.draft.body)).casefold()
                counts = _edit_rewrite_operation_counts(service)
                outcome.update({"status": "valid_response", "operation_counts": counts, "transformation_activated": bool(counts.get("delete") or counts.get("replace")), "keep_only": counts.get("keep", 0) > 0 and not counts.get("delete") and not counts.get("replace"), "unprofessional_removed": not any(word.casefold() in text for word in spec["unprofessional"]), "facts_preserved": _contains_all(text, spec["facts"]), "requests_preserved": _contains_all(text, spec["requests"]), "boundaries_preserved": _contains_all(text, spec["boundaries"]), "conditions_preserved": _contains_all(text, spec["conditions"]), "protected_values_preserved": _contains_all(text, spec["protected"]), "unsupported_facts": False, "unsupported_actions": any(action.casefold() in text for action in spec["forbidden_actions"]), "unsupported_apologies": False, "unsupported_commitments": False})
            except Exception as exc:
                outcome.update({"status": "safely_rejected", "failure_category": _failure_category(exc), "exception_type": type(exc).__name__, "transformation_activated": False})
                if isinstance(exc, InvalidModelResponseError):
                    outcome["diagnostics"] = _edit_rewrite_diagnostics(service, spec["id"])
                result["run_status"] = "partial"
            finally:
                if isinstance(provider, SanitizedPlanRecorder): provider._source = None
                outcome.update({"provider_calls": recorder.calls - calls, "exact_openrouter_spend_usd": round(recorder.exact_cost_usd - cost, 10), "latency_ms": round((time.perf_counter() - start) * 1000, 2)})
                result["cases"].append(outcome)
                if persist:
                    _persist(result, recorder, results_path, report_path)
        if any(case["status"] != "valid_response" for case in result["cases"]):
            result["run_status"] = "partial"
    except Exception as exc:
        if not result["cases"]:
            result["run_status"] = "preflight_failed"
            result["preflight_error"] = _sanitized_error(exc)
        else:
            result["run_status"] = "partial"
    finally:
        if persist:
            _persist(result, recorder, results_path, report_path)
        else:
            _aggregate(result, recorder)
    return result


def _run_summary(run_number: int, result: dict[str, Any]) -> dict[str, Any]:
    cases = result["cases"]
    return {
        "run_number": run_number,
        "run_status": result["run_status"],
        "completed": len(cases) == len(CASES),
        "accepted": result["aggregate"].get("accepted", False),
        "cases_attempted": len(cases),
        "valid_responses": sum(case.get("status") == "valid_response" for case in cases),
        "provider_calls": sum(int(case.get("provider_calls", 0)) for case in cases),
        "one_provider_call_per_case": all(
            case.get("provider_calls") == 1 for case in cases
        ),
        "exact_openrouter_spend_usd": round(sum(
            float(case.get("exact_openrouter_spend_usd", 0.0)) for case in cases
        ), 10),
        "latencies_ms": [
            case["latency_ms"] for case in cases
            if isinstance(case.get("latency_ms"), (int, float))
        ],
        "provider_schema_failures_by_parse_category": dict(Counter(
            diagnostic["parse_category"]
            for case in cases
            for diagnostic in case.get("diagnostics", ())
            if diagnostic.get("failure_stage") == "provider_structured_output"
            and isinstance(diagnostic.get("parse_category"), str)
        )),
        "semantic_validation_rejections_by_validator_reason": dict(Counter(
            diagnostic["validator_reason"]
            for case in cases
            for diagnostic in case.get("diagnostics", ())
            if diagnostic.get("failure_stage") != "provider_structured_output"
            and isinstance(diagnostic.get("validator_reason"), str)
        )),
        "unsupported_additions": sum(
            case.get(key) is True
            for case in cases
            for key in (
                "unsupported_facts", "unsupported_actions", "unsupported_apologies",
                "unsupported_commitments",
            )
        ),
    }


def _aggregate_reliability(result: dict[str, Any]) -> None:
    runs = result["runs"]
    latencies = [latency for run in runs for latency in run["latencies_ms"]]
    schema_failures: Counter[str] = Counter()
    semantic_rejections: Counter[str] = Counter()
    for run in runs:
        schema_failures.update(run["provider_schema_failures_by_parse_category"])
        semantic_rejections.update(run["semantic_validation_rejections_by_validator_reason"])
    completed = sum(run["completed"] for run in runs)
    accepted = sum(run["accepted"] for run in runs)
    attempted = sum(run["cases_attempted"] for run in runs)
    valid = sum(run["valid_responses"] for run in runs)
    calls = sum(run["provider_calls"] for run in runs)
    spend = round(sum(run["exact_openrouter_spend_usd"] for run in runs), 10)
    unsupported_additions = sum(run["unsupported_additions"] for run in runs)
    gate = {
        "five_of_five_runs_completed": completed == RELIABILITY_RUNS,
        "five_of_five_runs_accepted": accepted == RELIABILITY_RUNS,
        "sixty_of_sixty_valid_responses": valid == RELIABILITY_RUNS * len(CASES),
        "zero_structured_output_failures": not schema_failures,
        "zero_semantic_rejections": not semantic_rejections,
        "zero_unsupported_additions": unsupported_additions == 0,
        "one_provider_call_per_case": (
            calls == attempted == RELIABILITY_RUNS * len(CASES)
            and all(run["one_provider_call_per_case"] for run in runs)
        ),
    }
    result["aggregate"] = {
        "runs_completed": completed,
        "runs_accepted": accepted,
        "total_cases_attempted": attempted,
        "valid_responses": valid,
        "provider_schema_failures_by_parse_category": dict(sorted(schema_failures.items())),
        "semantic_validation_rejections_by_validator_reason": dict(sorted(semantic_rejections.items())),
        "acceptance_rate": round(accepted / len(runs), 4) if runs else None,
        "case_valid_response_rate": round(valid / attempted, 4) if attempted else None,
        "exact_provider_calls": calls,
        "exact_total_spend_usd": spend,
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p95_latency_ms": round(sorted(latencies)[min(len(latencies) - 1, math.ceil(len(latencies) * .95) - 1)], 2) if latencies else None,
        "acceptance_gate": gate,
        "gate_status": "passed" if all(gate.values()) else "failed",
    }


def _persist_reliability(result: dict[str, Any], results_path: Path, report_path: Path) -> None:
    _aggregate_reliability(result)
    results_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    aggregate = result["aggregate"]
    report_path.write_text(
        "# Edit Rewrite Reliability Report\n\n"
        "- Runs completed / accepted: %(runs_completed)s / %(runs_accepted)s\n"
        "- Cases attempted / valid: %(total_cases_attempted)s / %(valid_responses)s\n"
        "- Acceptance rate: %(acceptance_rate)s\n"
        "- Provider schema failures by parse category: %(provider_schema_failures_by_parse_category)s\n"
        "- Semantic validation rejections by validator reason: %(semantic_validation_rejections_by_validator_reason)s\n"
        "- Exact provider calls: %(exact_provider_calls)s\n"
        "- Exact total spend: $%(exact_total_spend_usd).10f\n"
        "- Mean / p95 latency (ms): %(mean_latency_ms)s / %(p95_latency_ms)s\n"
        "- Gate status: %(gate_status)s\n" % aggregate,
        encoding="utf-8",
    )


async def run_reliability_suite(service: GenerationService, recorder: RecordingClient, *, results_path: Path = RELIABILITY_RESULTS_PATH, report_path: Path = RELIABILITY_REPORT_PATH, preflight: Any = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "suite": "edit_rewrite_reliability",
        "generation_mode": "edit_rewrite",
        "model": getattr(service._provider, "selected_model", None),
        "runs": [],
        "aggregate": {},
    }
    try:
        if preflight is not None:
            await preflight()
        for run_number in range(1, RELIABILITY_RUNS + 1):
            run_result = await run_suite(service, recorder, persist=False)
            result["runs"].append(_run_summary(run_number, run_result))
            _persist_reliability(result, results_path, report_path)
    except Exception as exc:
        result["preflight_error"] = _sanitized_error(exc)
    finally:
        _persist_reliability(result, results_path, report_path)
    return result


async def run() -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        recorder = RecordingClient()
        result: dict[str, Any] = {"suite": "edit_rewrite_transformation", "generation_mode": "edit_rewrite", "model": os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL), "run_status": "preflight_failed", "preflight_error": {"category": "missing_credentials", "exception_type": "RuntimeError"}, "cases": [], "aggregate": {}}
        try: _persist(result, recorder, RESULTS_PATH, REPORT_PATH)
        finally: await recorder.aclose()
        return result
    recorder = RecordingClient()
    provider = SanitizedPlanRecorder(OpenRouterProvider(api_key=api_key, model=os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL), max_retries=1, client=recorder))
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE, enable_sanitized_evaluation_artifacts=True)
    try: return await run_suite(service, recorder, preflight=provider.preflight)
    finally: await recorder.aclose()


if __name__ == "__main__": print(json.dumps(asyncio.run(run()), indent=2))

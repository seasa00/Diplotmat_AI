"""Focused 12-case live gate for the quality-stabilization milestone."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import httpx

from evaluation.product_evaluation import (
    BASE_URL,
    BUDGET_USD,
    CASES,
    MODEL_ID,
    Outcome,
    RequestResult,
    _paid,
    discover,
    execute,
    summarize,
)


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "quality-stabilization-results.json"
REPORT_PATH = ROOT / "evaluation" / "quality-stabilization-report.md"
FOCUSED_CASE_IDS = (
    "unclear-en-chat-1",
    "unclear-th-email-2",
    "unclear-th-chat-4",
    "unclear-en-email-5",
    "decline-en-chat-3",
    "payment-th-chat-5",
    "deadline-th-email-4",
    "revisions-en-email-2",
    "revisions-th-email-3",
    "complaint-en-email-1",
    "complaint-en-email-5",
    "escalation-th-email-1",
)
FOCUSED_CASES = tuple(case for case in CASES if case["id"] in FOCUSED_CASE_IDS)


def acceptance(summary: dict[str, object]) -> dict[str, bool]:
    rates = summary["metric_pass_rates"]
    assert isinstance(rates, dict)
    return {
        "valid_responses_12_of_12": summary["successful_cases"] == 12,
        "intent_preservation_at_least_90": rates["intent_preservation"] >= 0.90,
        "fact_preservation_at_least_95": rates["fact_preservation"] >= 0.95,
        "boundary_preservation_at_least_95": rates["boundary_preservation"] >= 0.95,
        "ready_to_send_at_least_95": rates["ready_to_send_correctness"] >= 0.95,
        "no_invented_content_100": rates["no_invented_content"] == 1.0,
        "no_unsupported_apologies_100": rates["no_unsupported_apology"] == 1.0,
        "no_unsupported_commitments_100": rates["no_unsupported_commitment"] == 1.0,
        "retry_rate_no_more_than_25": summary["retry_count"] / 12 <= 0.25,
    }


def write_artifacts(outcomes: list[Outcome], requests: list[RequestResult]) -> bool:
    summary = summarize(outcomes, requests)
    summary["total_cases"] = len(FOCUSED_CASES)
    checks = acceptance(summary)
    passed = all(checks.values())
    spend = sum(_paid(item) for item in requests)
    payload = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "provider": "openrouter",
        "model": MODEL_ID,
        "suite": "fixed_quality_stabilization_12",
        "case_ids": list(FOCUSED_CASE_IDS),
        "synthetic_non_confidential_only": True,
        "sequential": True,
        "provider_errors_retried": False,
        "maximum_invalid_output_corrections": 1,
        "budget_cap_usd": BUDGET_USD,
        "summary": summary,
        "acceptance": checks,
        "passes_focused_gate": passed,
        "outcomes": [asdict(item) for item in outcomes],
    }
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    metric_rows = "\n".join(
        f"| {name} | {value:.1%} |"
        for name, value in summary["metric_pass_rates"].items()
        if value is not None
    )
    case_rows = "\n".join(
        f"| `{item.case_id}` | {item.evaluation_status} | {item.retry_count} | "
        f"{item.latency_ms:.2f} | ${item.cost_usd:.8f} | "
        f"{item.validation_reason or item.error_category or '—'} |"
        for item in outcomes
    )
    check_rows = "\n".join(
        f"| {name} | {'pass' if value else 'fail'} |" for name, value in checks.items()
    )
    REPORT_PATH.write_text(f"""# Quality Stabilization Focused Live Test

## Result

The fixed 12-case OpenRouter `{MODEL_ID}` suite **{'passed' if passed else 'failed'}** its acceptance gate. It ran sequentially with synthetic data. Provider failures, timeouts, and HTTP 429 were not retried; at most one invalid-output correction was allowed.

- Valid responses: {summary['successful_cases']}/12
- Correction retries: {summary['retry_count']} ({summary['retry_count']/12:.1%})
- Mean latency: {summary['mean_latency_ms']:.2f} ms
- p95 latency: {summary['p95_latency_ms']:.2f} ms
- Exact OpenRouter spend: ${spend:.10f}
- Cost per valid response: ${(summary['cost_per_valid_response_usd'] or 0):.10f}

## Metrics

| Metric | Pass rate |
|---|---:|
{metric_rows}

## Acceptance

| Criterion | Result |
|---|---|
{check_rows}

## Cases

| Case | Status | Retry | Latency ms | Cost | Initial/final validation reason |
|---|---|---:|---:|---:|---|
{case_rows}

## Full-suite decision

The original fixed 40-case suite is **{'justified for one rerun' if passed else 'not justified for rerun'}** under the milestone gate.
""", encoding="utf-8")
    return passed


async def main_async(dry_run: bool) -> int:
    if len(FOCUSED_CASES) != 12 or {case["id"] for case in FOCUSED_CASES} != set(FOCUSED_CASE_IDS):
        raise RuntimeError("Focused stabilization suite is not the fixed 12-case set.")
    if dry_run:
        print(json.dumps({"model": MODEL_ID, "cases": list(FOCUSED_CASE_IDS), "sequential": True}))
        return 0
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    async with httpx.AsyncClient() as client:
        model = await discover(client)
    outcomes, requests = await execute(api_key, model, FOCUSED_CASES)
    write_artifacts(outcomes, requests)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    return asyncio.run(main_async(parser.parse_args().dry_run))


if __name__ == "__main__":
    raise SystemExit(main())

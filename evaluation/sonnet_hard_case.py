"""Controlled Sonnet model-isolation run over the fixed stabilization suite."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import httpx

from evaluation.openrouter_value import ModelInfo
from evaluation.product_evaluation import BASE_URL, Outcome, RequestResult, _paid, execute, summarize
from evaluation.quality_stabilization import FOCUSED_CASES, FOCUSED_CASE_IDS


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "sonnet-hard-case-results.json"
REPORT_PATH = ROOT / "evaluation" / "sonnet-hard-case-report.md"
MODEL_ID = "anthropic/claude-sonnet-4.5"
BUDGET_USD = 0.25


async def discover_sonnet(client: httpx.AsyncClient) -> ModelInfo:
    response = await client.get(f"{BASE_URL}/models", timeout=30)
    response.raise_for_status()
    item = next((entry for entry in response.json()["data"] if entry["id"] == MODEL_ID), None)
    if item is None:
        raise RuntimeError(f"Required model unavailable: {MODEL_ID}")
    parameters = set(item.get("supported_parameters") or ())
    if not {"structured_outputs", "response_format"} & parameters:
        raise RuntimeError("Sonnet 4.5 does not advertise structured output.")
    pricing = item.get("pricing") or {}
    return ModelInfo(
        model_id=MODEL_ID,
        prompt_price=float(pricing["prompt"]),
        completion_price=float(pricing["completion"]),
        endpoint_available=True,
        structured_advertised=True,
        category="model_isolation",
    )


def decision(summary: dict[str, object]) -> tuple[dict[str, bool], str]:
    rates = summary["metric_pass_rates"]
    assert isinstance(rates, dict)
    checks = {
        "valid_responses_at_least_95": summary["successful_cases"] / 12 >= 0.95,
        "intent_at_least_90": rates["intent_preservation"] >= 0.90,
        "facts_at_least_95": rates["fact_preservation"] >= 0.95,
        "boundaries_at_least_95": rates["boundary_preservation"] >= 0.95,
        "no_invented_content_100": rates["no_invented_content"] == 1.0,
        "no_unsupported_apologies_100": rates["no_unsupported_apology"] == 1.0,
        "no_unsupported_commitments_100": rates["no_unsupported_commitment"] == 1.0,
    }
    if all(checks.values()):
        recommendation = (
            "Recommend model routing: Haiku for normal cases and Sonnet for high-risk "
            "scenarios or failed Haiku validation. Do not implement routing automatically."
        )
    else:
        recommendation = (
            "Recommend an architecture change instead of further prompt tuning because "
            "Sonnet did not clear the same semantic reliability thresholds."
        )
    return checks, recommendation


def write_artifacts(outcomes: list[Outcome], requests: list[RequestResult]) -> None:
    summary = summarize(outcomes, requests)
    summary["total_cases"] = len(FOCUSED_CASES)
    checks, recommendation = decision(summary)
    spend = sum(_paid(item) for item in requests)
    payload = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "experiment": "controlled_model_isolation",
        "provider": "openrouter",
        "model": MODEL_ID,
        "comparison_model": "anthropic/claude-haiku-4.5",
        "suite": "exact_fixed_quality_stabilization_12",
        "case_ids": list(FOCUSED_CASE_IDS),
        "synthetic_non_confidential_only": True,
        "sequential": True,
        "strict_structured_output": True,
        "provider_errors_retried": False,
        "maximum_invalid_output_corrections": 1,
        "budget_cap_usd": BUDGET_USD,
        "budget_stop": {
            "threshold_reached": spend >= BUDGET_USD,
            "final_in_flight_request_overshoot_usd": round(max(0.0, spend - BUDGET_USD), 10),
            "remaining_cases_not_started": len(FOCUSED_CASES) - len(outcomes),
        },
        "summary": summary,
        "decision_checks": checks,
        "recommendation": recommendation,
        "outcomes": [asdict(item) for item in outcomes],
    }
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metric_rows = "\n".join(
        f"| {name} | {value:.1%} |"
        for name, value in summary["metric_pass_rates"].items()
        if value is not None
    )
    check_rows = "\n".join(
        f"| {name} | {'pass' if passed else 'fail'} |" for name, passed in checks.items()
    )
    case_rows = "\n".join(
        f"| `{item.case_id}` | {item.evaluation_status} | {item.retry_count} | "
        f"{item.latency_ms:.2f} | ${item.cost_usd:.8f} | "
        f"{item.validation_reason or item.error_category or '—'} |"
        for item in outcomes
    )
    REPORT_PATH.write_text(f"""# Sonnet Hard-Case Model-Isolation Experiment

## Method

OpenRouter `{MODEL_ID}` ran the exact existing 12-case quality-stabilization suite sequentially with unchanged cases, expectations, prompts, validators, schema, and evaluator metrics. Strict structured output was required. Invalid model output could receive one correction; HTTP 429, timeouts, and provider errors were not retried. All inputs were synthetic.

## Results

- Attempted cases: {summary['attempted_cases']}/12
- Valid responses among attempted cases: {summary['successful_cases']}/{summary['attempted_cases']} ({summary['metric_pass_rates']['valid_generate_response']:.1%})
- Full-suite valid response rate: {summary['successful_cases']}/12 ({summary['successful_cases']/12:.1%})
- Correction retries: {summary['retry_count']} ({summary['retry_count']/12:.1%})
- Mean latency: {summary['mean_latency_ms']:.2f} ms
- p95 latency: {summary['p95_latency_ms']:.2f} ms
- Exact OpenRouter spend: ${spend:.10f}
- Cost per valid response: ${(summary['cost_per_valid_response_usd'] or 0):.10f}
- Budget cap: ${BUDGET_USD:.2f}
- Final in-flight request overshoot: ${max(0.0, spend-BUDGET_USD):.10f}; {len(FOCUSED_CASES)-len(outcomes)} remaining case was not started

| Metric | Pass rate |
|---|---:|
{metric_rows}

## Decision thresholds

| Criterion | Result |
|---|---|
{check_rows}

## Per-case outcomes

| Case | Status | Retry | Latency ms | Cost | Initial/final validation reason |
|---|---|---:|---:|---:|---|
{case_rows}

## Conclusion

{recommendation}

This experiment isolates the model but remains a small synthetic lexical evaluation; it does not establish production reliability by itself.
""", encoding="utf-8")


async def main_async(dry_run: bool) -> int:
    if len(FOCUSED_CASES) != 12 or {case["id"] for case in FOCUSED_CASES} != set(FOCUSED_CASE_IDS):
        raise RuntimeError("The inherited fixed stabilization suite changed.")
    if dry_run:
        print(json.dumps({
            "model": MODEL_ID,
            "case_ids": list(FOCUSED_CASE_IDS),
            "budget_cap_usd": BUDGET_USD,
            "sequential": True,
        }))
        return 0
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    async with httpx.AsyncClient() as client:
        model = await discover_sonnet(client)
    outcomes, requests = await execute(
        api_key,
        model,
        FOCUSED_CASES,
        budget_usd=BUDGET_USD,
    )
    write_artifacts(outcomes, requests)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    return asyncio.run(main_async(parser.parse_args().dry_run))


if __name__ == "__main__":
    raise SystemExit(main())

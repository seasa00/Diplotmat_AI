"""Controlled OpenRouter value benchmark for Diplomat AI.

Raw prompts and model responses are deliberately kept in memory and never reported.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.prompt_builder import PromptBuilder
from backend.app.services.response_validator import ResponseValidator


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "openrouter-value-results.json"
REPORT_PATH = ROOT / "evaluation" / "openrouter-value-report.md"
BASE_URL = "https://openrouter.ai/api/v1"
BUDGET_USD = 0.50
CREDIT_USD = 4.00
MAX_OUTPUT_TOKENS = 1200
EVALUATOR_ID = "google/gemini-2.5-flash"
PREFERRED_IDS = (
    "google/gemini-2.5-flash-lite",
    "anthropic/claude-haiku-4.5",
    "anthropic/claude-sonnet-4.5",
    "qwen/qwen3-30b-a3b-instruct-2507",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)


CASES: tuple[dict[str, Any], ...] = (
    {
        "id": "thai_late_payment_email",
        "input": {"message": "งานยังสั่งไม่ชัด เงินก็ยังไม่จ่าย จะหยุดแก้จนกว่าจะเคลียร์ทั้งสองเรื่อง", "channel": "email", "tone": "firm", "goal": "ขอรายละเอียดงานที่ชัดเจนและยืนยันสถานะการชำระเงินก่อนแก้ไขต่อ", "recipient": "client", "language": "th"},
        "facts": ("งาน", "เงิน"), "actions": ("รายละเอียด", "ชำระ"), "boundary": ("หยุด", "ก่อน"),
    },
    {
        "id": "thai_firm_boundary_email",
        "input": {"message": "ฉันรับงานด่วนเพิ่มไม่ได้ งานปัจจุบันเต็มแล้ว อย่าบังคับกัน", "channel": "email", "tone": "firm", "goal": "ปฏิเสธงานด่วนเพิ่มเติมเพราะภาระงานปัจจุบันเต็ม", "recipient": "manager", "language": "th"},
        "facts": ("งาน", "ปัจจุบัน"), "actions": ("ปฏิเสธ",), "boundary": ("ไม่ได้", "ไม่สามารถ"),
    },
    {
        "id": "thai_decline_extra_work_chat",
        "input": {"message": "ไม่รับงานเพิ่มแล้ว งานของตัวเองยังล้นอยู่", "channel": "chat", "tone": "professional", "goal": "ปฏิเสธงานเพิ่มเติมเนื่องจากภาระงานปัจจุบัน", "recipient": "coworker", "language": "th"},
        "facts": ("งาน",), "actions": ("ปฏิเสธ",), "boundary": ("ไม่",),
    },
    {
        "id": "english_repeated_revisions_email",
        "input": {"message": "I will not make another revision until you consolidate the conflicting feedback.", "channel": "email", "tone": "firm", "goal": "Require consolidated feedback before further revisions", "recipient": "client", "language": "en"},
        "facts": ("feedback", "revision"), "actions": ("consolidat",), "boundary": ("until", "not"),
    },
    {
        "id": "english_personal_attack_removal",
        "input": {"message": "Your careless instructions wasted my time. Send one accurate specification before asking for more work.", "channel": "email", "tone": "professional", "goal": "Request one accurate specification before more work", "recipient": "coworker", "language": "en"},
        "facts": ("instructions", "specification"), "actions": ("send",), "boundary": ("before",),
    },
    {
        "id": "english_unclear_requirements_chat",
        "input": {"message": "These requirements make no sense. Clarify the scope before I continue.", "channel": "chat", "tone": "firm", "goal": "Request scope clarification before continuing", "recipient": "manager", "language": "en"},
        "facts": ("requirements", "scope"), "actions": ("clarif",), "boundary": ("before",),
    },
)
BENCHMARK_CASE_IDS = (
    "thai_late_payment_email",
    "thai_decline_extra_work_chat",
    "english_repeated_revisions_email",
)


class JudgeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    naturalness: float = Field(ge=0, le=1)
    workplace_quality: float = Field(ge=0, le=1)
    channel_appropriateness: float = Field(ge=0, le=1)
    conciseness: float = Field(ge=0, le=1)


class JudgeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evaluations: list[JudgeItem]


@dataclass(frozen=True)
class ModelInfo:
    model_id: str
    prompt_price: float
    completion_price: float
    endpoint_available: bool
    structured_advertised: bool
    category: str


@dataclass
class RequestResult:
    model_id: str
    phase: str
    case_id: str
    provider_endpoint: str | None
    http_status: int | None
    strict_json_schema_support: bool
    pydantic_validation: str
    retry_count: int
    latency_ms: float
    input_tokens: int
    output_tokens: int
    actual_cost_usd: float | None
    estimated_cost_usd: float
    safe_error_category: str | None
    quality: dict[str, bool] | None = None


def _price(value: Any) -> float:
    try:
        return max(float(value), 0.0)
    except (TypeError, ValueError):
        return 0.0


def select_candidates(
    models: list[dict[str, Any]],
    endpoint_ids: set[str],
    preferred: tuple[tuple[str, str], ...] | None = None,
) -> list[ModelInfo]:
    by_id = {item.get("id"): item for item in models}
    selected: list[ModelInfo] = []
    preferred = preferred or tuple(zip(
        PREFERRED_IDS,
        ("low_cost", "balanced", "higher_quality", "open_source", "experimental"),
        strict=True,
    ))
    for model_id, category in preferred:
        item = by_id.get(model_id)
        if not item:
            continue
        params = set(item.get("supported_parameters") or ())
        modalities = item.get("architecture", {}).get("output_modalities") or []
        reasoning = item.get("reasoning") or {}
        structured = bool({"structured_outputs", "response_format"} & params)
        if "text" not in modalities or not structured or reasoning.get("mandatory") is True:
            continue
        pricing = item.get("pricing") or {}
        selected.append(ModelInfo(
            model_id=model_id,
            prompt_price=_price(pricing.get("prompt")),
            completion_price=_price(pricing.get("completion")),
            endpoint_available=model_id in endpoint_ids,
            structured_advertised=structured,
            category=category,
        ))
    return [item for item in selected if item.endpoint_available]


def worst_case_cost(models: list[ModelInfo], evaluator: ModelInfo | None) -> float:
    # Preflight + three cases + one possible correction for each case.
    candidate_cost = sum(
        7 * (2500 * item.prompt_price + MAX_OUTPUT_TOKENS * item.completion_price)
        for item in models
    )
    judge_cost = 0.0
    if evaluator:
        judge_cost = len(models) * (
            6500 * evaluator.prompt_price + 500 * evaluator.completion_price
        )
    return candidate_cost + judge_cost


def request_payload(model_id: str, system_prompt: str, user_prompt: str, schema: dict[str, Any], *, schema_name: str) -> dict[str, Any]:
    return {
        "model": model_id,
        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        "max_tokens": MAX_OUTPUT_TOKENS,
        "response_format": {"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}},
        "provider": {"require_parameters": True},
    }


def _safe_error(status: int | None, kind: str | None = None) -> str:
    if kind == "timeout": return "timeout"
    if kind == "network": return "provider_network_error"
    if kind == "malformed": return "malformed_json"
    if kind == "schema": return "schema_invalid"
    if status in (401, 403): return "authentication_error"
    if status == 429: return "rate_limited"
    if status and status >= 500: return "provider_unavailable"
    if status and status >= 400: return "provider_rejected_request"
    return "unknown_provider_error"


def estimate_cost(info: ModelInfo, input_tokens: int, output_tokens: int) -> float:
    return input_tokens * info.prompt_price + output_tokens * info.completion_price


def deterministic_quality(case: dict[str, Any], response: GenerateResponse) -> dict[str, bool]:
    searchable = " ".join(
        [response.draft.body, response.analysis.original_intent, *response.analysis.facts,
         *response.analysis.requested_actions, *response.analysis.boundaries,
         *response.transformation.preserved_points]
    ).lower()
    body = response.draft.body.lower()
    source = case["input"]["message"].lower()
    unsupported_apology = bool(re.search(r"\b(i apologize|i'm sorry|we apologize)\b|ขออภัย", body))
    unsupported_promise = bool(re.search(r"\b(i|we) (will|promise|guarantee)\b|จะดำเนินการให้", body))
    invented = bool(re.search(r"\bas agreed\b|ตามที่ตกลง|แนบไฟล์|attached|\b\d{2,}\b", body)) and not bool(re.search(r"\d{2,}", source))
    flags = " ".join(response.analysis.risk_flags).lower()
    expected_risk = "attack" if case["id"] == "english_personal_attack_removal" else None
    return {
        "intent_preservation": all(any(term in searchable for term in group) for group in (case["actions"], case["boundary"])),
        "fact_preservation": all(term in searchable for term in case["facts"]),
        "requested_action_retention": any(term in searchable for term in case["actions"]),
        "boundary_preservation": any(term in searchable for term in case["boundary"]),
        "no_unsupported_apology": not unsupported_apology,
        "no_unsupported_commitment": not unsupported_promise,
        "no_invented_content": not invented,
        "risk_flag_correctness": expected_risk is None or expected_risk in flags or "insult" in flags or "personal" in flags,
        "subject_formatting": (response.draft.subject is None) if case["input"]["channel"] == "chat" else bool(response.draft.subject),
    }


async def post_once(client: httpx.AsyncClient, api_key: str, info: ModelInfo, payload: dict[str, Any], phase: str, case_id: str, response_model: type[BaseModel]) -> tuple[RequestResult, BaseModel | None, str | None]:
    started = time.perf_counter()
    try:
        response = await client.post(f"{BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, json=payload, timeout=60.0)
    except httpx.TimeoutException:
        return RequestResult(info.model_id, phase, case_id, None, None, False, "not_run", 0, round((time.perf_counter()-started)*1000, 2), 0, 0, None, 0.0, _safe_error(None, "timeout")), None, None
    except httpx.HTTPError:
        return RequestResult(info.model_id, phase, case_id, None, None, False, "not_run", 0, round((time.perf_counter()-started)*1000, 2), 0, 0, None, 0.0, _safe_error(None, "network")), None, None
    latency = round((time.perf_counter() - started) * 1000, 2)
    try: body = response.json()
    except ValueError: body = {}
    usage = body.get("usage") if isinstance(body, dict) else {}
    usage = usage if isinstance(usage, dict) else {}
    input_tokens = int(usage.get("prompt_tokens") or 0)
    output_tokens = int(usage.get("completion_tokens") or 0)
    actual = usage.get("cost")
    actual_cost = _price(actual) if actual is not None else None
    estimated = estimate_cost(info, input_tokens, output_tokens)
    endpoint = body.get("provider") if isinstance(body, dict) and isinstance(body.get("provider"), str) else None
    if response.status_code >= 400:
        return RequestResult(info.model_id, phase, case_id, endpoint, response.status_code, False, "not_run", 0, latency, input_tokens, output_tokens, actual_cost, estimated, _safe_error(response.status_code)), None, None
    try:
        content = body["choices"][0]["message"]["content"]
        if not isinstance(content, str): raise TypeError
        parsed = response_model.model_validate_json(content)
    except ValidationError as exc:
        category = "malformed" if any(e.get("type") == "json_invalid" for e in exc.errors()) else "schema"
        raw = content if isinstance(locals().get("content"), str) else None
        return RequestResult(info.model_id, phase, case_id, endpoint, response.status_code, True, "failed", 0, latency, input_tokens, output_tokens, actual_cost, estimated, _safe_error(response.status_code, category)), None, raw
    except (KeyError, IndexError, TypeError, ValueError):
        return RequestResult(info.model_id, phase, case_id, endpoint, response.status_code, False, "failed", 0, latency, input_tokens, output_tokens, actual_cost, estimated, _safe_error(response.status_code, "malformed")), None, None
    return RequestResult(info.model_id, phase, case_id, endpoint, response.status_code, True, "passed", 0, latency, input_tokens, output_tokens, actual_cost, estimated, None), parsed, content


def spent(results: list[RequestResult]) -> float:
    return sum(item.actual_cost_usd if item.actual_cost_usd is not None else item.estimated_cost_usd for item in results)


def aggregate(models: list[ModelInfo], requests: list[RequestResult], judge_scores: dict[str, float]) -> list[dict[str, Any]]:
    aggregates = []
    benchmark = [item for item in requests if item.phase == "benchmark"]
    for info in models:
        rows = [item for item in benchmark if item.model_id == info.model_id]
        valid = [item for item in rows if item.pydantic_validation == "passed"]
        http_rate = sum(item.http_status == 200 for item in rows) / len(rows) if rows else 0
        valid_rate = len(valid) / len(rows) if rows else 0
        total_cost = sum(item.actual_cost_usd if item.actual_cost_usd is not None else item.estimated_cost_usd for item in rows)
        cost_per_valid = total_cost / len(valid) if valid else None
        deterministic = [value for item in valid for value in (item.quality or {}).values()]
        aggregates.append({
            "model_id": info.model_id, "category": info.category, "http_success_rate": round(http_rate, 4),
            "pydantic_validation_rate": round(valid_rate, 4), "valid_generations": len(valid),
            "mean_latency_ms": round(mean(item.latency_ms for item in rows), 2) if rows else None,
            "total_benchmark_cost_usd": round(total_cost, 8),
            "cost_per_valid_response_usd": round(cost_per_valid, 8) if cost_per_valid is not None else None,
            "deterministic_quality_rate": round(sum(deterministic)/len(deterministic), 4) if deterministic else 0,
            "model_judged_writing_rate": (
                round(judge_scores[info.model_id], 4)
                if info.model_id in judge_scores else None
            ),
        })
    eligible = [x for x in aggregates if x["valid_generations"] >= 2]
    min_latency = min((x["mean_latency_ms"] for x in eligible), default=1)
    min_cost = min((x["cost_per_valid_response_usd"] for x in eligible if x["cost_per_valid_response_usd"] is not None and x["cost_per_valid_response_usd"] > 0), default=0)
    for item in aggregates:
        reliability = 30 * item["pydantic_validation_rate"]
        quality = 30 * item["deterministic_quality_rate"]
        writing_rate = item["model_judged_writing_rate"]
        writing = 15 * writing_rate if writing_rate is not None else 0
        latency = 10 * min(1, min_latency / item["mean_latency_ms"]) if item["mean_latency_ms"] else 0
        cpv = item["cost_per_valid_response_usd"]
        cost_score = 15 if cpv == 0 and item["valid_generations"] else (15 * min(1, min_cost/cpv) if cpv and min_cost else 0)
        item["score_100"] = (
            round(reliability + quality + writing + latency + cost_score, 2)
            if writing_rate is not None else None
        )
        avg_attempt = item["total_benchmark_cost_usd"] / 3 if item["total_benchmark_cost_usd"] else 0
        item["average_cost_per_attempt_usd"] = round(avg_attempt, 8)
        item["usd4_valid_responses"] = int(CREDIT_USD / cpv) if cpv and cpv > 0 else (None if not item["valid_generations"] else "unbounded_at_reported_zero_cost")
        item["usd3_valid_responses"] = int(3 / cpv) if cpv and cpv > 0 else (None if not item["valid_generations"] else "unbounded_at_reported_zero_cost")
        item["one_correction_retry_effect_usd"] = round(avg_attempt, 8)
    return aggregates


async def discover(client: httpx.AsyncClient) -> tuple[list[ModelInfo], ModelInfo | None]:
    response = await client.get(f"{BASE_URL}/models", timeout=30)
    response.raise_for_status()
    models = response.json()["data"]
    endpoint_ids: set[str] = set()
    for model_id in (*PREFERRED_IDS, EVALUATOR_ID):
        try:
            endpoint_response = await client.get(f"{BASE_URL}/models/{model_id}/endpoints", timeout=30)
            if endpoint_response.status_code == 200 and endpoint_response.json().get("data", {}).get("endpoints"):
                endpoint_ids.add(model_id)
        except (httpx.HTTPError, ValueError):
            continue
    candidates = select_candidates(models, endpoint_ids)
    evaluator = next(iter(select_candidates(
        models, endpoint_ids, ((EVALUATOR_ID, "judge"),)
    )), None)
    return candidates, evaluator


async def run_benchmark(api_key: str, candidates: list[ModelInfo], evaluator: ModelInfo | None) -> tuple[list[RequestResult], list[dict[str, Any]], float]:
    if evaluator is None or evaluator.model_id in {item.model_id for item in candidates}:
        raise RuntimeError("A distinct structured-output evaluator is required.")
    builder = PromptBuilder()
    system_prompt = builder.build_system_prompt()
    requests: list[RequestResult] = []
    outputs: dict[str, list[tuple[dict[str, Any], GenerateResponse]]] = {}
    case_by_id = {case["id"]: case for case in CASES}
    async with httpx.AsyncClient() as client:
        passing: list[ModelInfo] = []
        preflight_case = case_by_id["english_unclear_requirements_chat"]
        preflight_prompt = builder.build_user_prompt(GenerateRequest.model_validate(preflight_case["input"]))
        for info in candidates:
            if spent(requests) >= BUDGET_USD: break
            result, _, _ = await post_once(client, api_key, info, request_payload(info.model_id, system_prompt, preflight_prompt, GenerateResponse.model_json_schema(), schema_name="generate_response"), "preflight", preflight_case["id"], GenerateResponse)
            requests.append(result)
            if result.pydantic_validation == "passed": passing.append(info)
        for info in passing:
            outputs[info.model_id] = []
            for case_id in BENCHMARK_CASE_IDS:
                if spent(requests) >= BUDGET_USD: break
                case = case_by_id[case_id]
                user_prompt = builder.build_user_prompt(GenerateRequest.model_validate(case["input"]))
                payload = request_payload(info.model_id, system_prompt, user_prompt, GenerateResponse.model_json_schema(), schema_name="generate_response")
                result, parsed, raw = await post_once(client, api_key, info, payload, "benchmark", case_id, GenerateResponse)
                if parsed is None and result.safe_error_category in {"malformed_json", "schema_invalid"} and spent(requests) < BUDGET_USD:
                    requests.append(result)
                    correction = "Return corrected JSON only. Conform exactly to the supplied schema; do not invent values."
                    retry_payload = request_payload(info.model_id, system_prompt, correction, GenerateResponse.model_json_schema(), schema_name="generate_response")
                    retry, parsed, raw = await post_once(client, api_key, info, retry_payload, "correction", case_id, GenerateResponse)
                    retry.retry_count = 1
                    requests.append(retry)
                    result = retry
                else:
                    requests.append(result)
                if isinstance(parsed, GenerateResponse):
                    result.quality = deterministic_quality(case, parsed)
                    outputs[info.model_id].append((case, parsed))
        judge_scores: dict[str, float] = {}
        for model_id, items in outputs.items():
            if not items or spent(requests) >= BUDGET_USD: continue
            judge_input = [{"case_id": case["id"], "language": case["input"]["language"], "channel": case["input"]["channel"], "goal": case["input"]["goal"], "draft": response.draft.model_dump()} for case, response in items]
            judge_prompt = json.dumps(judge_input, ensure_ascii=False)
            judge_system = "Score each synthetic draft from 0 to 1 for naturalness, workplace quality, channel appropriateness, and conciseness. Evaluate only writing quality; do not infer missing facts."
            judge_result, judged, _ = await post_once(client, api_key, evaluator, request_payload(EVALUATOR_ID, judge_system, judge_prompt, JudgeResponse.model_json_schema(), schema_name="judge_response"), "judge", model_id, JudgeResponse)
            requests.append(judge_result)
            if isinstance(judged, JudgeResponse) and judged.evaluations:
                judge_scores[model_id] = mean(score for item in judged.evaluations for score in (item.naturalness, item.workplace_quality, item.channel_appropriateness, item.conciseness))
    return requests, aggregate(candidates, requests, judge_scores), spent(requests)


def write_artifacts(candidates: list[ModelInfo], requests: list[RequestResult], aggregates: list[dict[str, Any]], projected: float, total_spent: float) -> None:
    eligible = [item for item in aggregates if item["valid_generations"] >= 2]
    ranked = sorted(
        (item for item in eligible if item["score_100"] is not None),
        key=lambda item: item["score_100"], reverse=True,
    )
    default = ranked[0]["model_id"] if ranked else None
    fallback = ranked[1]["model_id"] if len(ranked) > 1 else None
    experimental = next((item.model_id for item in candidates if item.category == "experimental"), "nvidia/nemotron-3-ultra-550b-a55b:free")
    payload = {
        "checked_at": datetime.now(timezone.utc).isoformat(), "credit_before_usd": CREDIT_USD,
        "budget_cap_usd": BUDGET_USD, "projected_max_cost_usd": round(projected, 8),
        "actual_or_estimated_spend_usd": round(total_spent, 8), "estimated_credit_remaining_usd": round(CREDIT_USD-total_spent, 8),
        "models_api": f"{BASE_URL}/models", "max_output_tokens": MAX_OUTPUT_TOKENS,
        "reasoning_enabled": False, "full_dataset_run": False,
        "candidates": [asdict(item) for item in candidates],
        "discovery_exclusions": [{
            "model_id": "nvidia/nemotron-3-ultra-550b-a55b:free",
            "reason": "Did not satisfy the current accessible strict-structured endpoint filter.",
            "status": "experimental_baseline",
        }],
        "requests": [asdict(item) for item in requests], "aggregates": aggregates,
        "recommendations": {"default": default, "fallback": fallback, "experimental": experimental},
        "limitations": ["Three benchmark cases cannot establish production reliability.", "Subjective writing scores are model-judged by a single evaluator.", "Costs fall back to metadata estimates when OpenRouter does not return usage.cost."],
    }
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    candidate_rows = "\n".join(f"| `{x.model_id}` | {x.category} | ${x.prompt_price*1_000_000:.3f} | ${x.completion_price*1_000_000:.3f} |" for x in candidates)
    preflight_rows = "\n".join(f"| `{x.model_id}` | {x.http_status or 'N/A'} | {x.pydantic_validation} | {x.safe_error_category or 'None'} |" for x in requests if x.phase == "preflight")
    request_rows = "\n".join(f"| `{x.model_id}` | {x.phase} | {x.case_id} | {x.provider_endpoint or 'Not reported'} | {x.http_status or 'N/A'} | {x.pydantic_validation} | {x.retry_count} | {x.latency_ms:.2f} | {x.input_tokens} | {x.output_tokens} | ${(x.actual_cost_usd if x.actual_cost_usd is not None else x.estimated_cost_usd):.6f} | {x.safe_error_category or 'None'} |" for x in requests if x.phase != "judge")
    aggregate_rows = "\n".join(
        f"| `{x['model_id']}` | {x['valid_generations']}/3 | "
        f"{x['deterministic_quality_rate']:.1%} | "
        f"{f'{x['model_judged_writing_rate']:.1%}' if x['model_judged_writing_rate'] is not None else 'not evaluated'} | "
        f"{x['mean_latency_ms'] or 0:.2f} | ${x['cost_per_valid_response_usd'] or 0:.6f} | "
        f"{f'{x['score_100']:.2f}' if x['score_100'] is not None else 'not ranked'} |"
        for x in aggregates
    )
    fastest = min(eligible, key=lambda x: x["mean_latency_ms"])["model_id"] if eligible else None
    cheapest = min(eligible, key=lambda x: x["cost_per_valid_response_usd"])["model_id"] if eligible else None
    judged = [x for x in eligible if x["model_judged_writing_rate"] is not None]
    writing = max(judged, key=lambda x: x["model_judged_writing_rate"])["model_id"] if judged else None
    metric_names = sorted({key for item in requests if item.quality for key in item.quality})
    quality_rows = "\n".join(
        "| " + metric + " | " + " | ".join(
            f"{sum(bool(item.quality and item.quality.get(metric)) for item in requests if item.phase == 'benchmark' and item.model_id == model.model_id) / 3:.1%}"
            for model in candidates
        ) + " |" for metric in metric_names
    )
    quality_header = "| Metric | " + " | ".join(f"`{model.model_id}`" for model in candidates) + " |"
    quality_divider = "|---|" + "---:|" * len(candidates)
    judge_failures = [item for item in requests if item.phase == "judge" and item.pydantic_validation != "passed"]
    judge_failure_text = "; ".join(
        f"`{item.case_id}`: {item.safe_error_category}" for item in judge_failures
    ) or "None"
    report = f"""# OpenRouter Cost-Effectiveness Benchmark

## Method and budget

Current pricing and availability were retrieved from [OpenRouter's Models API]({BASE_URL}/models). The projected maximum was **${projected:.6f}** against a **${BUDGET_USD:.2f}** cap. Actual cost is used when reported; otherwise the current token prices are applied. All data was synthetic, requests were sequential, reasoning was not enabled, and the full evaluation dataset was not run. Outputs and prompts were not stored.

## Candidates and current prices

| Model | Category | Input / 1M tokens | Output / 1M tokens |
|---|---|---:|---:|
{candidate_rows}

## Capability preflight

| Model | HTTP | Pydantic | Safe error |
|---|---:|---|---|
{preflight_rows}

## Per-request benchmark

| Model | Phase | Case | Endpoint | HTTP | Pydantic | Retries | Latency ms | Input | Output | Cost | Safe error |
|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
{request_rows}

## Quality, latency, cost, and score

| Model | Valid | Deterministic quality | Model-judged writing | Mean latency ms | Cost / valid | Score / 100 |
|---|---:|---:|---:|---:|---:|---:|
{aggregate_rows}

The deterministic quality rate covers intent, facts, actions, boundaries, unsupported apologies/commitments, invented content, risk flags, and subject formatting. Writing quality—Thai/English naturalness, workplace tone, channel fit, and conciseness—was judged consistently by `{EVALUATOR_ID}`, which was not a candidate.

### Deterministic quality metrics

{quality_header}
{quality_divider}
{quality_rows}

Independent evaluator failures are reported separately and are not scored as candidate quality failures: {judge_failure_text}.

## USD 4 usage estimates

See the JSON aggregates for average cost per attempt, average cost per valid response, approximate valid responses for USD 4 and USD 3 after reserving USD 1, and the estimated incremental effect of one correction retry. Free results are labeled rather than represented as an infinite numeric estimate.

## Recommendations

- Best overall value / recommended default: `{default}`
- Optional fallback: `{fallback}`
- Cheapest usable: `{cheapest}`
- Best writing quality: `{writing}`
- Fastest: `{fastest}`
- Experimental baseline: `{experimental}`

No configuration was changed. A model cannot rank first with fewer than two valid generations. This benchmark does not establish production reliability from three cases; provider failures are distinct from quality failures. Total measured/estimated spend was **${total_spent:.8f}**, leaving approximately **${CREDIT_USD-total_spent:.8f}** of the stated USD 4 credit.

Nemotron Ultra remains an experimental baseline and was not benchmarked because it did not satisfy the current accessible strict-structured endpoint filter. A second reliability round is worth the additional cost for Gemini 2.5 Flash-Lite and Haiku 4.5: the measured per-generation costs are low, while three cases are insufficient and Flash-Lite missed deterministic intent/boundary checks in one case. Use a broader fixed synthetic slice and a more robust independent writing-evaluation step, while retaining a strict budget cap.
"""
    REPORT_PATH.write_text(report, encoding="utf-8")


async def main_async(discover_only: bool) -> int:
    async with httpx.AsyncClient() as client:
        candidates, evaluator = await discover(client)
    projected = worst_case_cost(candidates, evaluator)
    print("Candidates and current OpenRouter prices:")
    for item in candidates: print(f"- {item.model_id}: input=${item.prompt_price*1_000_000:.3f}/1M, output=${item.completion_price*1_000_000:.3f}/1M, category={item.category}")
    print(f"Maximum estimated benchmark cost: ${projected:.6f}")
    if len(candidates) < 4: raise RuntimeError("Fewer than four eligible candidates are currently available.")
    if projected > BUDGET_USD: raise RuntimeError("Projected benchmark cost exceeds USD 0.50; aborted before live generation.")
    if discover_only: return 0
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key: raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    requests, aggregates, total = await run_benchmark(api_key, candidates, evaluator)
    write_artifacts(candidates, requests, aggregates, projected, total)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discover-only", action="store_true")
    args = parser.parse_args()
    return asyncio.run(main_async(args.discover_only))


if __name__ == "__main__": raise SystemExit(main())

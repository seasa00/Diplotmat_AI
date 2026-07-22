"""Run one privacy-safe strict JSON Schema capability probe per OpenRouter model."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from backend.app.models.responses import GenerateResponse


ROOT = Path(__file__).parents[1]
RESULTS_PATH = ROOT / "evaluation" / "model-capability-results.json"
REPORT_PATH = ROOT / "evaluation" / "model-capability-report.md"
BASE_URL = "https://openrouter.ai/api/v1"
MODELS = (
    "openai/gpt-4.1-mini",
    "google/gemini-2.5-flash",
    "anthropic/claude-sonnet-4.5",
)
SYSTEM_PROMPT = (
    "Return a professional workplace-message transformation that conforms exactly "
    "to the supplied JSON Schema. Preserve every supplied fact and boundary. Do not "
    "invent facts, apologies, promises, dates, or commitments."
)
SYNTHETIC_PROMPT = (
    "Synthetic test data only. A project scope is unclear and an invoice is unpaid. "
    "The sender will pause further revisions until the recipient clarifies the scope "
    "and confirms payment status. Write a firm English email draft."
)


@dataclass(frozen=True)
class CapabilityResult:
    model_id: str
    http_status: int | None
    latency_ms: float
    structured_output_success: bool
    pydantic_validation: str
    safe_provider_error: str | None


def _safe_error(status: int | None, exception: Exception | None = None) -> str:
    if isinstance(exception, httpx.TimeoutException):
        return "OpenRouter request timed out."
    if isinstance(exception, httpx.HTTPError):
        return "OpenRouter request failed."
    if status in (401, 403):
        return "OpenRouter authentication failed."
    if status == 429:
        return "OpenRouter rate limit reached."
    if status is not None and status >= 500:
        return "OpenRouter is temporarily unavailable."
    if status is not None and status >= 400:
        return "OpenRouter rejected the capability request."
    if isinstance(exception, ValidationError):
        return "OpenRouter returned JSON that did not match GenerateResponse."
    if isinstance(exception, (KeyError, IndexError, TypeError, ValueError)):
        return "OpenRouter returned an unreadable structured response."
    return "OpenRouter request could not be completed safely."


def build_payload(model_id: str) -> dict[str, Any]:
    return {
        "model": model_id,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": SYNTHETIC_PROMPT},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "generate_response",
                "strict": True,
                "schema": GenerateResponse.model_json_schema(),
            },
        },
        "provider": {"require_parameters": True},
    }


def parse_response(model_id: str, status: int, elapsed_ms: float, body: Any) -> CapabilityResult:
    if status >= 400:
        return CapabilityResult(
            model_id, status, round(elapsed_ms, 2), False, "not_run", _safe_error(status)
        )
    try:
        content = body["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise TypeError
        decoded = json.loads(content)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        return CapabilityResult(
            model_id, status, round(elapsed_ms, 2), False, "failed", _safe_error(status, exc)
        )
    try:
        GenerateResponse.model_validate(decoded)
    except ValidationError as exc:
        return CapabilityResult(
            model_id, status, round(elapsed_ms, 2), True, "failed", _safe_error(status, exc)
        )
    return CapabilityResult(model_id, status, round(elapsed_ms, 2), True, "passed", None)


async def probe_model(client: httpx.AsyncClient, api_key: str, model_id: str) -> CapabilityResult:
    started = time.perf_counter()
    try:
        response = await client.post(
            f"{BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=build_payload(model_id),
            timeout=60.0,
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        try:
            body = response.json()
        except ValueError as exc:
            return CapabilityResult(
                model_id,
                response.status_code,
                round(elapsed_ms, 2),
                False,
                "failed" if response.status_code < 400 else "not_run",
                _safe_error(response.status_code, exc),
            )
        return parse_response(model_id, response.status_code, elapsed_ms, body)
    except httpx.HTTPError as exc:
        return CapabilityResult(
            model_id,
            None,
            round((time.perf_counter() - started) * 1000, 2),
            False,
            "not_run",
            _safe_error(None, exc),
        )


async def advertised_models(client: httpx.AsyncClient) -> set[str]:
    response = await client.get(f"{BASE_URL}/models", timeout=30.0)
    response.raise_for_status()
    data = response.json()["data"]
    return {
        item["id"]
        for item in data
        if "structured_outputs" in item.get("supported_parameters", [])
    }


def recommendation(results: list[CapabilityResult]) -> str | None:
    valid = [item for item in results if item.pydantic_validation == "passed"]
    return min(valid, key=lambda item: item.latency_ms).model_id if valid else None


def write_artifacts(results: list[CapabilityResult], checked_at: str) -> None:
    recommended = recommendation(results)
    payload = {
        "checked_at": checked_at,
        "method": {
            "requests_per_model": 1,
            "synthetic_data_only": True,
            "response_format": "json_schema",
            "strict": True,
            "provider_require_parameters": True,
            "schema": "GenerateResponse.model_json_schema()",
            "full_evaluation_dataset_run": False,
            "structured_output_success_definition": (
                "HTTP 200 response containing message.content that parses as one JSON value"
            ),
            "model_metadata_source": f"{BASE_URL}/models",
        },
        "results": [asdict(item) for item in results],
        "recommendation": recommended,
        "default_changed": False,
        "nemotron_status": "experimental",
    }
    RESULTS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    rows = "\n".join(
        f"| `{item.model_id}` | {item.http_status if item.http_status is not None else 'N/A'} "
        f"| {item.latency_ms:.2f} | {'yes' if item.structured_output_success else 'no'} "
        f"| {item.pydantic_validation} | {item.safe_provider_error or 'None'} |"
        for item in results
    )
    recommendation_text = (
        f"`{recommended}` is the strongest candidate from this narrow capability probe: "
        "it returned a schema-conforming response and had the lowest observed latency among "
        "successful candidates. One request per model is not enough to establish production "
        "reliability; run a repeated, budgeted evaluation before changing the default."
        if recommended
        else "No candidate returned a valid `GenerateResponse`; do not change the default."
    )
    report = f"""# OpenRouter Model Capability Report

Checked at: {checked_at}

## Method

Each candidate advertised `structured_outputs` in [OpenRouter model metadata]({BASE_URL}/models) at the time of the run. Exactly one synthetic, non-confidential completion request was sent to each model with `response_format=json_schema`, `strict=true`, `provider.require_parameters=true`, and `GenerateResponse.model_json_schema()`, following [OpenRouter's structured-output guidance](https://openrouter.ai/docs/guides/features/structured-outputs). No retries or full-dataset evaluation were performed. Response bodies and credentials were not recorded.

“Structured output” means an HTTP 200 response whose `message.content` parsed as one JSON value. Pydantic validation separately records whether that value conformed to `GenerateResponse`.

## Results

| Model ID | HTTP status | Latency (ms) | Structured output | Pydantic validation | Safe provider error |
|---|---:|---:|---|---|---|
{rows}

## Recommendation

{recommendation_text}

Nemotron Ultra remains experimental. The configured default model was not changed.
"""
    REPORT_PATH.write_text(report, encoding="utf-8")


async def run() -> list[CapabilityResult]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required; it will not be printed.")
    async with httpx.AsyncClient() as client:
        advertised = await advertised_models(client)
        missing = [model for model in MODELS if model not in advertised]
        if missing:
            raise RuntimeError(
                "Selected models no longer advertise structured_outputs: " + ", ".join(missing)
            )
        results = [await probe_model(client, api_key, model) for model in MODELS]
    write_artifacts(results, datetime.now(timezone.utc).isoformat())
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    asyncio.run(run())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

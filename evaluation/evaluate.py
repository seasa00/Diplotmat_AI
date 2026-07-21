"""Run the evaluation dataset through the real FastAPI generation route."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.base import LLMProvider
from backend.app.services.llm.factory import create_llm_provider


LOGGER = logging.getLogger("diplomat_ai.evaluation")
ROOT = Path(__file__).parents[1]
DATASET = ROOT / "evaluation" / "dataset.json"
RESULTS = ROOT / "evaluation" / "baseline-results.json"
REPORT = ROOT / "evaluation" / "baseline-report.md"
PROMPT_SOURCE = ROOT / "backend" / "app" / "prompts" / "diplomat_prompt.py"


@dataclass(frozen=True)
class EvaluationContext:
    settings: Settings
    provider: LLMProvider


def build_evaluation_context(settings: Settings | None = None) -> EvaluationContext:
    """Resolve evaluator configuration exactly as the backend provider does."""
    resolved = settings or Settings.from_env()
    provider = create_llm_provider(resolved)
    if provider.selected_provider != resolved.llm_provider:
        raise RuntimeError(
            "Evaluation aborted: selected provider does not match backend configuration."
        )
    expected_model = None if resolved.llm_provider == "mock" else resolved.llm_model
    if provider.selected_model != expected_model:
        raise RuntimeError(
            "Evaluation aborted: selected model does not match backend configuration."
        )
    return EvaluationContext(settings=resolved, provider=provider)


def run_live_evaluation(
    context: EvaluationContext, *, case_interval_seconds: float = 0
) -> list[dict[str, Any]]:
    """Call POST /generate for every case and retain complete HTTP responses."""
    from backend.app.api.routes.generate import get_generation_service
    from backend.app.main import app

    LOGGER.info(
        "Starting live evaluation: provider=%s model=%s",
        context.provider.selected_provider,
        context.provider.selected_model or "none",
    )
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    app.dependency_overrides[get_generation_service] = lambda: GenerationService(
        context.provider
    )
    results: list[dict[str, Any]] = []
    try:
        with TestClient(app) as client:
            for index, case in enumerate(cases):
                if index and case_interval_seconds:
                    time.sleep(case_interval_seconds)
                response = client.post("/generate", json=case["input"])
                try:
                    body = response.json()
                except ValueError:
                    body = response.text
                result: dict[str, Any] = {
                    "id": case["id"],
                    "http_status": response.status_code,
                    "response": body,
                    "evaluation_status": "not_evaluated",
                }
                if response.status_code == 200:
                    try:
                        result["response"] = GenerateResponse.model_validate(body).model_dump(
                            mode="json"
                        )
                        result["evaluation_status"] = "ready_for_quality_evaluation"
                    except Exception:
                        result["failure_reason"] = "Response did not match GenerateResponse."
                else:
                    result["failure_reason"] = _safe_failure_reason(body)
                results.append(result)
    finally:
        app.dependency_overrides.pop(get_generation_service, None)
    return results


def _safe_failure_reason(body: Any) -> str:
    if isinstance(body, dict):
        detail = body.get("detail")
        if isinstance(detail, dict) and isinstance(detail.get("code"), str):
            return f"Provider or endpoint failure: {detail['code']}."
    return "Provider or endpoint failure; no valid GenerateResponse was returned."


def publish_complete_run(results: list[dict[str, Any]], context: EvaluationContext) -> None:
    """Publish only complete runs; never replace a baseline with partial failures."""
    incomplete = [
        item for item in results if item["evaluation_status"] != "ready_for_quality_evaluation"
    ]
    if incomplete:
        raise RuntimeError(
            f"Evaluation incomplete: {len(incomplete)} case(s) were not evaluated; "
            "baseline artifacts were not changed."
        )

    timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    prompt_hash = hashlib.sha256(PROMPT_SOURCE.read_bytes()).hexdigest()
    payload = {
        "metadata": {
            "evaluation_type": "live_baseline",
            "timestamp": timestamp,
            "provider": context.provider.selected_provider,
            "model_name": context.provider.selected_model,
            "prompt_version": f"sha256:{prompt_hash}",
            "endpoint": "POST /generate",
            "total_cases": len(results),
        },
        "cases": results,
    }
    report = (
        "# Diplomat AI Live Baseline Report\n\n"
        f"- Timestamp: `{timestamp}`\n"
        f"- Provider: `{context.provider.selected_provider}`\n"
        f"- Model: `{context.provider.selected_model}`\n"
        f"- Total cases: {len(results)}\n\n"
        "All cases returned valid `GenerateResponse` objects. Complete structured "
        "responses are stored in `evaluation/baseline-results.json`.\n"
    )
    RESULTS.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT.write_text(report, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Replace baseline artifacts only if every case returns GenerateResponse.",
    )
    parser.add_argument(
        "--case-interval-seconds",
        type=float,
        default=0,
        help="Wait between cases when required by provider quota limits.",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    context = build_evaluation_context()
    if args.case_interval_seconds < 0:
        parser.error("--case-interval-seconds must be non-negative")
    results = run_live_evaluation(
        context, case_interval_seconds=args.case_interval_seconds
    )
    if args.publish:
        publish_complete_run(results, context)
    else:
        LOGGER.info(
            "Evaluation finished: valid=%d not_evaluated=%d (artifacts unchanged)",
            sum(r["evaluation_status"] == "ready_for_quality_evaluation" for r in results),
            sum(r["evaluation_status"] == "not_evaluated" for r in results),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

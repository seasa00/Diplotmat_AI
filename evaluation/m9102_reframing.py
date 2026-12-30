"""Run the fixed synthetic M9.10.2 comparison using the prior configured model."""

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from backend.app.core.config import Settings
from backend.app.core.exceptions import InvalidModelResponseError, LLMProviderError
from backend.app.models.requests import DeliveryStyle, GenerateRequest
from backend.app.services.direct_rewrite_experiment import DirectRewriteExperiment
from backend.app.services.llm.openrouter import OpenRouterProvider

BASELINE = Path(__file__).with_name("m910-natural-results.json")
UNSEEN = {
    "unseen-vendor-proof": {
        "raw_response": (
            "จะให้ขออีกกี่ครั้งวะ คุณยังไม่ได้ส่งหลักฐานการโอน 6,450 บาท "
            "ช่วยส่งหลักฐานด้วย ผมจะไม่ส่งไฟล์ต้นฉบับจนกว่าจะได้รับหลักฐาน"
        ),
        "received_message": "ช่วยส่งไฟล์ต้นฉบับภายในวันพรุ่งนี้ได้ไหม",
        "channel": "email",
        "recipient": "vendor",
        "language": "th",
    },
    "unseen-handoff": {
        "raw_response": (
            "อย่ามาโยนงานให้ผม วันพฤหัสบดีผมต้องส่งรายงานให้ทีม "
            "ผมจะไม่รับเวรแทน กรุณาแจ้งหัวหน้าทีมเอง"
        ),
        "received_message": "ช่วยรับเวรแทนผมหน่อย แล้วช่วยบอกหัวหน้าทีมด้วย",
        "channel": "chat",
        "recipient": "coworker",
        "language": "th",
    },
}


def evaluation_cases():
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    cases = [
        (item["case"], GenerateRequest.model_validate(item["input"]), item["raw_candidate"])
        for item in baseline
    ]
    cases.extend(
        (f"{name}-{style.value}", GenerateRequest(**fields, tone=style.value), None)
        for name, fields in UNSEEN.items()
        for style in DeliveryStyle
    )
    return cases


async def run_evaluation(
    settings: Settings, output: Path, *, transport: httpx.AsyncBaseTransport | None = None
) -> None:
    if (settings.llm_provider, settings.llm_model) != ("openrouter", "google/gemini-2.5-flash-lite"):
        raise ValueError("Use the same configured OpenRouter Flash-Lite model as M9.10.")

    record = {}

    async def count_request(_request: httpx.Request) -> None:
        record["calls"] += 1

    async def capture_response(response: httpx.Response) -> None:
        if response.is_error:
            return
        await response.aread()
        try:
            payload = response.json()
        except ValueError:
            return
        if not isinstance(payload, dict):
            return
        choices = payload.get("choices")
        if not isinstance(choices, list):
            return
        for choice in choices:
            message = choice.get("message") if isinstance(choice, dict) else None
            if isinstance(message, dict) and "content" in message:
                record["raw_candidates"].append(message["content"])
        usage = payload.get("usage")
        if isinstance(usage, dict):
            record["usage"] = {
                key: usage.get(key) for key in ("prompt_tokens", "completion_tokens", "cost")
            }

    hooks = {"request": [count_request], "response": [capture_response]}
    cases = evaluation_cases()
    async with httpx.AsyncClient(transport=transport, event_hooks=hooks) as client:
        service = DirectRewriteExperiment(OpenRouterProvider(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            client=client,
        ))
        with output.open("x", encoding="utf-8") as results:
            for name, request, baseline_candidate in cases:
                record = {
                    "case": name,
                    "model": settings.llm_model,
                    "input": request.model_dump(mode="json"),
                    "baseline_raw_candidate": baseline_candidate,
                    "raw_candidates": [],
                    "calls": 0,
                    "usage": None,
                }
                started = time.monotonic()
                try:
                    result = await service.generate(request)
                    record.update(status="accepted", draft=result.draft.model_dump(mode="json"))
                except InvalidModelResponseError as exc:
                    record.update(status="rejected", reason=str(exc))
                except LLMProviderError as exc:
                    record.update(status="provider_error", reason=exc.code)
                record["seconds"] = round(time.monotonic() - started, 3)
                results.write(json.dumps(record, ensure_ascii=False) + "\n")
                results.flush()
                if record["status"] == "provider_error":
                    raise RuntimeError(f"Evaluation stopped at {name}: {record['reason']}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New JSONL file for synthetic evaluation results")
    args = parser.parse_args()
    load_dotenv()
    asyncio.run(run_evaluation(Settings.from_env(), args.output))

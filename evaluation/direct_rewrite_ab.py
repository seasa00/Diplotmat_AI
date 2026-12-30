"""Explicit live experiment. Stores only the synthetic cases defined below."""
import asyncio
import json
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from backend.app.core.config import GenerationMode, Settings
from backend.app.models.requests import GenerateRequest
from backend.app.services.direct_rewrite_experiment import DirectRewriteExperiment
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.factory import create_llm_provider

REFERENCE = "พี่จะเปลี่ยน Requirement อีกกี่รอบวะ ผมแก้ไป 4 รอบแล้ว ถ้ายังไม่สรุปให้ชัดเจนผมจะไม่แก้ต่อ"
CASES = [
    ("requirements-" + style, REFERENCE, "พี่ขอเปลี่ยน Requirement อีกนิดนึงนะ ช่วยแก้ให้เสร็จภายในพรุ่งนี้ด้วย", "th", style)
    for style in ("soft", "balanced", "firm")
] + [
    ("workload", "จะบ้าเหรอ งานเดิมก็ยังไม่เสร็จ ผมทำเพิ่มไม่ทันพรุ่งนี้และจะไม่รับงานเพิ่ม", "", "th", "balanced"),
    ("coworker", "งานส่วนนี้คุณรับผิดชอบ ผมจะไม่ทำแทนคุณอีก กรุณาจัดการให้เสร็จวันนี้", "", "th", "soft"),
    ("invoice", "งานก็ส่งไปแล้ว เงิน 15000 บาทก็ยังไม่ได้ ผมจะไม่เริ่มงานใหม่จนกว่าจะได้รับเงิน", "", "th", "firm"),
    ("hours", "นี่มันนอกเวลางานแล้ว ผมจะไม่ทำงานจนกว่าจะถึงเวลางาน", "", "th", "balanced"),
    ("customer", "ข้อมูลที่ส่งมายังไม่ครบ ผมตรวจสอบต่อไม่ได้ กรุณาส่งเลขคำสั่งซื้อ", "ทำไมยังไม่แก้ปัญหาให้สักที", "th", "soft"),
    ("english", "Are you kidding me? I cannot finish everything tonight. I will not accept additional tasks.", "", "en", "balanced"),
    ("unseen-th", "ผมส่งไฟล์ไปวันจันทร์แล้ว กรุณาตรวจสอบก่อนขอไฟล์ซ้ำ", "", "th", "balanced"),
    ("unseen-en", "The brief is unclear. I will not start until you confirm the scope.", "", "en", "firm"),
    ("english-customer", "The order number is missing. Please provide it before I investigate.", "Your service is terrible.", "en", "soft"),
]
CASES += [
    ("m910-unseen-payment", "ผมส่งงานไปแล้วแต่ยังไม่ได้เงิน 8200 บาท ผมจะไม่รับงานใหม่จนกว่าจะได้รับเงิน", "ช่วยเริ่มงานชิ้นใหม่วันนี้", "th", "firm"),
    ("m910-unseen-deadline", "ผมทำงานนี้ให้ทันวันศุกร์ไม่ได้ และจะไม่รับงานเพิ่มในสัปดาห์นี้", "", "th", "balanced"),
    ("m910-unseen-context", "ผมตรวจสอบต่อไม่ได้เพราะข้อมูลยังไม่ครบ รบกวนส่งเลขคำสั่งซื้อ", "ช่วยคืนเงินให้ทันพรุ่งนี้", "th", "soft"),
    ("m910-unseen-english", "I cannot finish the report today. I will not take on another task until the scope is clear.", "Can you send it by Friday?", "en", "firm"),
]


async def main() -> None:
    load_dotenv()
    provider = create_llm_provider(Settings.from_env())
    if provider.selected_provider != "openrouter" or provider.selected_model != "google/gemini-2.5-flash-lite":
        raise RuntimeError("Experiment requires the configured OpenRouter Flash-Lite model.")
    original_generate = provider.generate_structured
    candidate = None

    async def recorded_generate(**kwargs):
        nonlocal candidate
        candidate = await original_generate(**kwargs)
        return candidate

    provider.generate_structured = recorded_generate
    original_post = provider._client.post
    calls = 0
    usage = {}

    async def recorded_post(*args, **kwargs):
        nonlocal calls, usage
        calls += 1
        response = await original_post(*args, **kwargs)
        usage = response.json().get("usage", {})
        return response

    provider._client.post = recorded_post
    records = []
    path = Path("evaluation/m910-natural-results.json")
    previous = json.loads(Path("evaluation/direct-rewrite-ab-results.json").read_text())
    baselines = {item["case"]: item.get("output", {}).get("draft") for item in previous
                 if item.get("engine") == "edit"}
    try:
        for index, (name, raw, context, language, tone) in enumerate(CASES):
            request = GenerateRequest(raw_response=raw, received_message=context or None,
                                      language=language, tone=tone, channel="chat" if index % 2 == 0 else "email",
                                      recipient="coworker")
            for engine in ("direct",):
                service = (GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
                           if engine == "edit" else DirectRewriteExperiment(provider))
                candidate = None
                start = time.monotonic()
                before = calls
                record = {"case": name, "engine": engine, "model": provider.selected_model,
                          "input": request.model_dump(mode="json"),
                          "baseline_edit_draft": baselines.get(name)}
                try:
                    result = await service.generate(request)
                    record.update(status="accepted", output=result.model_dump())
                except Exception as exc:
                    record.update(status="rejected", reason=str(exc), error_type=type(exc).__name__)
                if candidate is not None:
                    record["raw_candidate"] = candidate.model_dump(mode="json")
                record.update(seconds=round(time.monotonic() - start, 3), calls=calls-before,
                              usage={key: usage.get(key) for key in ("prompt_tokens", "completion_tokens", "cost")})
                records.append(record)
                path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
                print(name, engine, record["status"], record.get("reason", ""), flush=True)
                if record.get("error_type", "").startswith("LLMProvider"):
                    return
    finally:
        await provider._client.aclose()


if __name__ == "__main__":
    asyncio.run(main())

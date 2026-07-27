"""Four-case live smoke runner for the experimental verified plan/draft mode.

Preparation only: do not execute as part of offline implementation verification.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx

from backend.app.core.config import GenerationMode
from backend.app.models.requests import GenerateRequest
from backend.app.services.examples import (
    DeterministicExampleRetriever,
    JsonApprovedExampleRepository,
    MockExampleRetriever,
)
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.openrouter import OpenRouterProvider
from backend.app.services.semantic_verifier import LLMSemanticVerifier


ROOT = Path(__file__).parents[1]
DEFAULT_MODEL = "google/gemini-2.5-flash-lite"

CASES = (
    {
        "id": "explicit-refusal",
        "input": {"raw_response": "I will not take additional work.", "scenario": "decline_extra_work", "channel": "chat", "tone": "firm", "goal": "Refuse additional work", "recipient": "manager", "language": "en"},
        "facts": (), "actions": (), "boundaries": ("will not",),
    },
    {
        "id": "conditional-boundary-timing",
        "input": {"raw_response": "I will not revise again until final requirements arrive on Friday.", "scenario": "repeated_revisions", "channel": "email", "tone": "firm", "goal": "Require final requirements before revision", "recipient": "client", "language": "en"},
        "facts": ("Friday",), "actions": (), "boundaries": ("will not", "until", "Friday"),
    },
    {
        "id": "complaint-no-commitment",
        "input": {"raw_response": "The account ID is missing. Please provide it for investigation.", "received_message": "Support ignored me.", "scenario": "complaint_response", "channel": "email", "tone": "diplomatic", "goal": "Request the missing account ID without making a commitment", "recipient": "client", "language": "en"},
        "facts": ("account ID", "missing"), "actions": ("provide",), "boundaries": (),
    },
    {
        "id": "external-allegation-separation",
        "input": {"raw_response": "I have not verified the cause. Please provide supporting records.", "received_message": "The vendor caused the delay.", "scenario": "complaint_response", "channel": "chat", "tone": "professional", "goal": "Request evidence without confirming the allegation", "recipient": "client", "language": "en"},
        "facts": ("not verified",), "actions": ("supporting records",), "boundaries": (),
    },
)


def enabled(name: str, default: bool) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().casefold() == "true"


class RecordingClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient()
        self.exact_cost_usd = 0.0
        self.calls = 0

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


async def run() -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required and will not be printed.")
    model = os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL)
    recording = RecordingClient()
    provider = OpenRouterProvider(api_key=api_key, model=model, max_retries=1, client=recording)
    retrieval_enabled = enabled("ENABLE_APPROVED_EXAMPLE_RETRIEVAL", False)
    semantic_verifier_enabled = enabled("ENABLE_LLM_SEMANTIC_VERIFIER", True)
    semantic_model = os.getenv("SEMANTIC_VERIFIER_MODEL", DEFAULT_MODEL)
    semantic_provider = OpenRouterProvider(
        api_key=api_key,
        model=semantic_model,
        max_retries=0,
        client=recording,
    )
    service = GenerationService(
        provider,
        generation_mode=GenerationMode.VERIFIED_PLAN_DRAFT,
        example_retriever=(
            DeterministicExampleRetriever(
                JsonApprovedExampleRepository(
                    ROOT / "evaluation" / "approved-examples.json"
                )
            )
            if retrieval_enabled
            else MockExampleRetriever()
        ),
        llm_semantic_verifier=(
            LLMSemanticVerifier(
                semantic_provider,
                max_checks=int(os.getenv("SEMANTIC_VERIFIER_MAX_CHECKS", "3")),
            )
            if semantic_verifier_enabled
            else None
        ),
        candidate_count=2,
    )
    outcomes = []
    try:
        for spec in CASES:
            started = time.perf_counter()
            response = await service.generate(GenerateRequest.model_validate(spec["input"]))
            searchable = " ".join((response.draft.body, *response.analysis.facts,
                *response.analysis.requested_actions, *response.analysis.boundaries))
            body = response.draft.body.casefold()
            commitment = any(value in body for value in ("i will review", "we will review", "i will respond", "we will respond"))
            source_numbers = set(__import__("re").findall(r"\d+", spec["input"]["raw_response"]))
            draft_numbers = set(__import__("re").findall(r"\d+", response.draft.body))
            outcomes.append({
                "case_id": spec["id"], "valid": True,
                "intent_preserved": all(value.casefold() in searchable.casefold() for value in (*spec["actions"], *spec["boundaries"])),
                "facts_preserved": all(value.casefold() in searchable.casefold() for value in spec["facts"]),
                "boundaries_preserved": all(value.casefold() in searchable.casefold() for value in spec["boundaries"]),
                "unsupported_commitment": commitment,
                "invented_content": bool(draft_numbers - source_numbers),
                "candidate_selected": service.last_verified_metrics["selected_candidate_index"],
                "correction_used": service.last_verified_metrics["correction_used"],
                "provider_calls": service.last_verified_metrics["provider_call_count"],
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            })
    finally:
        await recording.aclose()
    return {"model": model, "generation_mode": "verified_plan_draft", "cases": outcomes,
        "provider_calls": recording.calls, "exact_cost_usd": round(recording.exact_cost_usd, 10)}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), ensure_ascii=False, indent=2))

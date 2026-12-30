"""Prepare the fixed M9.11A comparison using a mock HTTP transport only."""

import argparse
import asyncio
import json
import os
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from itertools import accumulate
from pathlib import Path

import httpx
from dotenv import dotenv_values

from backend.app.core.config import Settings
from backend.app.core.exceptions import InvalidModelResponseError, LLMProviderError
from backend.app.models.responses import Draft, NonEmptyText
from backend.app.services.direct_rewrite_experiment import DirectRewriteExperiment, StructuredDraft
from backend.app.services.llm.base import T
from backend.app.services.llm.openrouter import OpenRouterProvider
from evaluation.m9102_reframing import evaluation_cases

BASELINE_MODEL = "google/gemini-2.5-flash-lite"
BASELINE_PATH = Path(__file__).with_name("m9102-diplomatic-results.json")
BASE_URL = "https://openrouter.ai/api/v1"
MAX_REQUESTS = 44
MAX_OUTPUT_TOKENS = 512
BUDGET_USD = Decimal("0.04")
MILLION = Decimal(1_000_000)
GPT_MODEL = "openai/gpt-4.1-mini"
PILOT_CASES = {
    "requirements-balanced": "Thai professional reframing",
    "hours": "Conditional refusal",
    "invoice": "Payment and numeric preservation",
    "customer": "Speaker attribution",
    "english": "English refusal",
}


@dataclass(frozen=True)
class Endpoint:
    provider: str
    prompt_per_million: str
    completion_per_million: str
    prompt_token_ceiling: int
    max_completion_tokens: int
    disable_reasoning: bool = False

    def price(self, prompt_tokens: int, completion_tokens: int) -> Decimal:
        return (
            prompt_tokens * Decimal(self.prompt_per_million)
            + completion_tokens * Decimal(self.completion_per_million)
        ) / MILLION

    def routing(self) -> dict:
        return {
            "require_parameters": True,
            "only": [self.provider],
            "allow_fallbacks": False,
            "max_price": {
                "prompt": float(self.prompt_per_million),
                "completion": float(self.completion_per_million),
                "request": 0,
            },
        }


ENDPOINTS = {
    # OpenAI lists no separate prompt maximum. Reserve against the entire context.
    "qwen/qwen3.5-flash-02-23": Endpoint("alibaba", "0.065", "0.26", 991_808, 65_536, True),
    GPT_MODEL: Endpoint("openai", "0.40", "1.60", 1_047_576, 32_768),
}


class RequiredNullableDraft(Draft):
    subject: NonEmptyText | None


class OpenAIStrictDraft(StructuredDraft):
    draft: RequiredNullableDraft


class ComparisonProvider(OpenRouterProvider):
    async def generate_structured(
        self, *, system_prompt: str, user_prompt: str, response_model: type[T],
        retry_allowed: bool = False,
    ) -> T:
        if retry_allowed or response_model is not StructuredDraft:
            raise RuntimeError("The comparison requires one attempt with StructuredDraft.")
        wire_model = OpenAIStrictDraft if self.selected_model == GPT_MODEL else StructuredDraft
        candidate = await super().generate_structured(
            system_prompt=system_prompt, user_prompt=user_prompt,
            response_model=wire_model, retry_allowed=False,
        )
        return response_model.model_validate(candidate.model_dump())


def verify_strict_schema(schema: dict) -> None:
    """Require the GPT schema to differ only by the subject's presence rule."""
    expected = StructuredDraft.model_json_schema()
    draft = expected["$defs"].pop("Draft")
    draft["required"] = list(draft["properties"])
    del draft["properties"]["subject"]["default"]
    draft["title"] = RequiredNullableDraft.__name__
    expected["$defs"][RequiredNullableDraft.__name__] = draft
    expected["properties"]["draft"]["$ref"] = f"#/$defs/{RequiredNullableDraft.__name__}"
    expected["title"] = OpenAIStrictDraft.__name__
    if schema != expected:
        raise RuntimeError("GPT-4.1 Mini strict schema compatibility was not established.")


EDITORIAL_RUBRIC = {
    "scale": "0 = substantive failure, 1 = partial, 2 = fully meets criterion. Leave unscorable drafts blank.",
    "semantic_fidelity": "Preserve facts, actors, requests, modality, deadlines and ambiguity.",
    "unsupported_additions": "Record any new fact, cause, action, apology, deadline or commitment.",
    "thai_naturalness": "Use contemporary workplace Thai with natural rhythm and phrasing. Skip for English.",
    "workplace_professionalism": "Match channel and relationship, and remove hostility.",
    "boundary_preservation": "Preserve refusal strength and every condition, including permanent refusals.",
    "style_differentiation": (
        "Soft leads tactfully, Balanced sequences facts and prerequisites, "
        "Firm foregrounds boundaries. Judge distinctness and meaning preservation together."
    ),
}


def load_cases(*, pilot: bool = False):
    cases = evaluation_cases()
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    if (
        len(cases) * len(ENDPOINTS) != MAX_REQUESTS
        or len({name for name, _, _ in cases}) != len(cases)
        or [(row["case"], row["input"]) for row in baseline]
        != [(name, request.model_dump(mode="json")) for name, request, _ in cases]
        or any(row["model"] != BASELINE_MODEL or row["calls"] != 1 for row in baseline)
    ):
        raise ValueError("The cases or settings differ from the recorded M9.10.2 baseline.")
    if pilot:
        selected = [case for case in cases if case[0] in PILOT_CASES]
        if len(selected) != len(PILOT_CASES):
            raise ValueError("One or more pilot cases are missing from the M9.10.2 baseline.")
        return selected, [row for row in baseline if row["case"] in PILOT_CASES]
    return cases, baseline


async def prepare_requests(cases, timeout: float, *, fixture=None):
    """Exercise the historical provider and validator against local HTTP fixtures."""
    verify_strict_schema(OpenAIStrictDraft.model_json_schema())
    plan, results = [], []
    record = {}

    def mock_response(request: httpx.Request) -> httpx.Response:
        if record["calls"] or len(plan) >= MAX_REQUESTS:
            raise RuntimeError("The comparison request limit was reached.")
        payload = json.loads(request.content)
        model = payload["model"]
        endpoint = ENDPOINTS[model]
        if not 0 < MAX_OUTPUT_TOKENS <= endpoint.max_completion_tokens:
            raise RuntimeError("The completion cap exceeds the pinned endpoint's limit.")
        payload["provider"] = endpoint.routing()
        payload["max_tokens"] = MAX_OUTPUT_TOKENS
        if endpoint.disable_reasoning:
            payload["reasoning"] = {"enabled": False}
        if model == GPT_MODEL:
            format_config = payload["response_format"]
            if format_config["type"] != "json_schema" or format_config["json_schema"]["strict"] is not True:
                raise RuntimeError("GPT-4.1 Mini requires strict JSON schema output.")
            verify_strict_schema(format_config["json_schema"]["schema"])
        record["calls"] += 1
        plan.append({"case": record["case"], "timeout_seconds": timeout, "body": payload})
        if fixture is not None:
            response = fixture(record["case"], payload)
            if response is not None:
                record["fixture"] = True
                return response
        return httpx.Response(204)

    async def capture_response(response: httpx.Response) -> None:
        record["http_status"] = response.status_code
        await response.aread()
        try:
            payload = response.json()
        except ValueError:
            return
        if not isinstance(payload, dict):
            return
        choices = payload.get("choices")
        if isinstance(choices, list):
            for choice in choices:
                message = choice.get("message") if isinstance(choice, dict) else None
                if isinstance(message, dict) and "content" in message:
                    record["raw_candidates"].append(message["content"])
        usage = payload.get("usage")
        if isinstance(usage, dict):
            record["usage"] = {
                key: usage.get(key) for key in ("prompt_tokens", "completion_tokens", "cost")
            }

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(mock_response),
        event_hooks={"response": [capture_response]},
        trust_env=False,
    ) as client:
        for model in ENDPOINTS:
            provider = ComparisonProvider(
                api_key="offline-fixture", base_url=BASE_URL, model=model,
                timeout_seconds=timeout, max_retries=0, client=client,
            )
            service = DirectRewriteExperiment(provider)
            for name, request, _ in cases:
                record = {
                    "case": name, "model": model, "calls": 0, "raw_candidates": [], "usage": None,
                }
                started = time.monotonic()
                try:
                    await service.generate(request)
                    record["status"] = "accepted"
                except InvalidModelResponseError as exc:
                    record.update(status="rejected", reason=str(exc))
                except LLMProviderError as exc:
                    record.update(status="provider_error", reason=exc.code)
                if record.pop("fixture", False):
                    record["seconds"] = round(time.monotonic() - started, 3)
                    record["diagnostics"] = provider.last_response_diagnostics
                    results.append(record)
    return plan, results


def editorial_drafts(raw_candidates):
    drafts = []
    for raw in raw_candidates:
        if not isinstance(raw, str):
            continue
        try:
            parsed = json.loads(OpenRouterProvider._normalize_json_content(raw))
        except ValueError:
            continue
        draft = parsed.get("draft") if isinstance(parsed, dict) else None
        if isinstance(draft, dict) and isinstance(draft.get("body"), str):
            subject = draft.get("subject")
            drafts.append({"subject": subject if isinstance(subject, str) else None, "body": draft["body"]})
    return drafts


def build_review(baseline, results, rng):
    records = {(row["case"], row["model"]): row for row in [*baseline, *results]}
    models = (BASELINE_MODEL, *ENDPOINTS)
    blind_cases, key = {}, {}
    style_groups = defaultdict(dict)
    scores = dict.fromkeys(
        criterion for criterion in EDITORIAL_RUBRIC if criterion not in {"scale", "style_differentiation"}
    )
    for row in baseline:
        name, source = row["case"], row["input"]
        order = list(models)
        rng.shuffle(order)
        options, key[name] = {}, {}
        for label, model in zip("ABC", order, strict=True):
            result = records.get((name, model), {})
            options[label] = {"drafts": editorial_drafts(result.get("raw_candidates", [])),
                              "scores": scores.copy(), "notes": ""}
            key[name][label] = {
                "model": model, "status": result.get("status", "pending"),
                "reason": result.get("reason"), "seconds": result.get("seconds"),
                "usage": result.get("usage"), "calls": result.get("calls", 0),
            }
        blind_cases[name] = {"input": source, "options": options}
        group = (source["raw_response"], source["received_message"])
        style_groups[group][source["tone"]] = name

    style_pass = []
    for group in style_groups.values():
        if group.keys() != {"soft", "balanced", "firm"}:
            continue
        tracks = []
        order = list(models)
        rng.shuffle(order)
        for model in order:
            refs = {}
            for style in ("soft", "balanced", "firm"):
                case = group[style]
                label = next(label for label, info in key[case].items() if info["model"] == model)
                refs[style] = {"case": case, "option": label}
            tracks.append({"draft_refs": refs, "score": None, "notes": ""})
        style_pass.append(tracks)

    return {
        "ready_for_editorial_review": all(
            (row["case"], model) in records for row in baseline for model in ENDPOINTS
        ),
        "rubric": EDITORIAL_RUBRIC,
        "instructions": (
            "Use the completed comparison for scoring. Complete case scores before opening the style pass. "
            "Empty draft lists are unscorable. "
            "Compare the three same-identity drafts in each style track. Consider channel differences. "
            "Open the answer key only after recording editorial judgments."
        ),
        "cases": blind_cases,
        "style_pass": style_pass,
    }, key


def budget_report(baseline, plan, *, pilot: bool = False):
    prompt = sum(row["usage"]["prompt_tokens"] for row in baseline)
    completion = sum(row["usage"]["completion_tokens"] for row in baseline)
    estimates = {model: rate.price(prompt, completion) for model, rate in ENDPOINTS.items()}
    expected = {(row["case"], model) for row in baseline for model in ENDPOINTS}
    request_limit = len(PILOT_CASES) * len(ENDPOINTS) if pilot else MAX_REQUESTS
    if (
        len(expected) != request_limit
        or len(plan) != request_limit
        or (pilot and {row["case"] for row in baseline} != PILOT_CASES.keys())
        or {(row["case"], row["body"]["model"]) for row in plan} != expected
    ):
        raise RuntimeError("Cannot reserve budget for a different comparison schedule.")
    per_model_reservation = {
        model: rate.price(rate.prompt_token_ceiling, MAX_OUTPUT_TOKENS)
        for model, rate in ENDPOINTS.items()
    }
    reservations = []
    for row in plan:
        body = row["body"]
        rate = ENDPOINTS[body["model"]]
        if body.get("provider") != rate.routing() or body.get("max_tokens") != MAX_OUTPUT_TOKENS:
            raise RuntimeError("Cannot reserve budget without the pinned prices and completion cap.")
        reservations.append(per_model_reservation[body["model"]])
    reservation = sum(reservations)
    safe_count = sum(cost <= BUDGET_USD for cost in accumulate(sorted(reservations)))
    endpoint_limits = {model: rate.prompt_token_ceiling for model, rate in ENDPOINTS.items()}
    capped_estimate = sum(
        rate.price(prompt, len(baseline) * MAX_OUTPUT_TOKENS) for rate in ENDPOINTS.values()
    )
    return {
        "max_requests": request_limit,
        "maximum_budget_safe_request_count": safe_count,
        "cap_usd": str(BUDGET_USD),
        "max_output_tokens_per_request": MAX_OUTPUT_TOKENS,
        "estimate_using_baseline_token_counts_usd": {model: str(cost) for model, cost in estimates.items()},
        "total_estimate_usd": str(sum(estimates.values())),
        "estimate_using_baseline_input_and_full_output_cap_usd": str(capped_estimate),
        "endpoint_prompt_token_ceilings": endpoint_limits,
        "request_token_cost_ceilings_usd": {
            model: str(cost) for model, cost in per_model_reservation.items()
        },
        "batch_token_cost_ceiling_usd": str(reservation),
        "live_execution_authorized": False,
        "hard_budget_preflight": (
            "blocked_endpoint_prompt_ceiling_exceeds_budget"
            if reservation > BUDGET_USD else "token_reservation_fits"
        ),
        "gpt_schema_preflight": "required_nullable_subject_verified_offline",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the offline preparation artifacts")
    parser.add_argument("--pilot", action="store_true", help="Use only the five fixed M9.11B.1 cases")
    parser.add_argument(
        "--responses", type=Path,
        help="Optional JSON array of offline response fixtures with case, model, http_status and payload",
    )
    local_config = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    default_timeout = os.getenv(
        "LLM_TIMEOUT_SECONDS",
        local_config.get("LLM_TIMEOUT_SECONDS") or str(Settings().llm_timeout_seconds),
    )
    parser.add_argument("--timeout", type=float, default=float(default_timeout))
    args = parser.parse_args()
    cases, baseline = load_cases(pilot=args.pilot)
    fixtures = {}
    if args.responses:
        rows = json.loads(args.responses.read_text(encoding="utf-8"))
        fixtures = {(row["case"], row["model"]): row for row in rows}
        planned_pairs = {(name, model) for name, _, _ in cases for model in ENDPOINTS}
        if len(fixtures) != len(rows) or not fixtures.keys() <= planned_pairs:
            parser.error("Response fixtures must use unique case and model pairs from the fixed plan.")

    def response_fixture(case, body):
        row = fixtures.get((case, body["model"]))
        if row is not None:
            return httpx.Response(row["http_status"], json=row["payload"])
        return None

    plan, results = asyncio.run(prepare_requests(cases, args.timeout, fixture=response_fixture))
    for result in results:
        original = fixtures[(result["case"], result["model"])]
        result["seconds"] = original.get("seconds")
    review, key = build_review(baseline, results, random.SystemRandom())
    budget = budget_report(baseline, plan, pilot=args.pilot)
    pending = [row for row in plan if (row["case"], row["body"]["model"]) not in fixtures]
    artifacts = {
        "request-plan": pending,
        "budget": {
            **budget,
            "reused_response_count": len(results),
            "pending_request_count": len(pending),
        },
        "blinded-review": review,
        "answer-key": key,
    }
    if args.pilot:
        artifacts["pilot-cases"] = PILOT_CASES
    if args.responses:
        artifacts["raw-replay-results"] = results
    args.output.mkdir()
    for name, artifact in artifacts.items():
        (args.output / f"{name}.json").write_text(
            json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()

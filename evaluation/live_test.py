"""Run and safely report one live evaluation case.

The reporting helpers intentionally never include response bodies, request payloads,
or provider credentials in their output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.base import LLMProvider, T
from backend.app.services.llm.factory import create_llm_provider
from backend.app.services.response_validator import ResponseValidator


ROOT = Path(__file__).parents[1]
DATASET = ROOT / "evaluation" / "dataset.json"

SAFE_ERROR_MESSAGES = {
    "RATE_LIMITED": (
        "The message service is temporarily rate limited. Please try again."
    ),
    "LLM_PROVIDER_ERROR": "The message could not be generated. Please try again.",
    "INVALID_MODEL_RESPONSE": "The AI returned an invalid response.",
}
VALIDATION_ERROR_MESSAGE = "The request contains invalid or missing fields."
UNKNOWN_ERROR_MESSAGE = "The request could not be completed safely."
_SAFE_REASON_MAP = {
    "malformed_json": "malformed_json",
    "schema_validation_failed": "schema_validation_failed",
    "unsupported_fact": "unsupported_fact",
    "unsupported_fact_claim": "unsupported_fact",
    "unsupported_attachment_claim": "unsupported_fact",
    "unsupported_blame_acceptance": "unsupported_fact",
    "unsupported_number": "unsupported_fact",
    "unclear_details_fact_missing": "unsupported_fact",
    "firm_boundary_missing": "unsupported_fact",
    "firm_boundary_weakened": "unsupported_fact",
    "unsupported_apology": "unsupported_apology",
    "unsupported_promise": "unsupported_commitment",
    "unsupported_future_commitment": "unsupported_commitment",
    "unsupported_commitment": "unsupported_commitment",
    "unsupported_risk_flag": "unsupported_risk_flag",
    "placeholder_present": "placeholder_detected",
    "placeholder_detected": "placeholder_detected",
    "literal_escaped_newline": "literal_escaped_newline",
}


@dataclass(frozen=True)
class LiveTestReport:
    http_status: int | None
    error_code: str | None
    error_message: str | None
    retry_after: str | None
    latency_ms: float
    validation_result: str
    validation_reason_code: str | None
    validation_details: tuple[dict[str, str], ...]
    retry_count: int


@dataclass
class _ValidationDiagnostics:
    reason_code: str | None = None
    validation_details: tuple[dict[str, str], ...] = ()
    retry_count: int = 0


class _DiagnosticProvider(LLMProvider):
    def __init__(
        self, provider: LLMProvider, diagnostics: _ValidationDiagnostics
    ) -> None:
        self._provider = provider
        self._diagnostics = diagnostics
        self._generation_calls = 0

    @property
    def selected_provider(self) -> str:
        return self._provider.selected_provider

    @property
    def selected_model(self) -> str | None:
        return self._provider.selected_model

    @property
    def last_retry_count(self) -> int:
        return self._diagnostics.retry_count

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        retry_allowed: bool = True,
    ) -> T:
        self._generation_calls += 1
        if self._generation_calls > 1:
            self._diagnostics.retry_count += 1
        try:
            return await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=response_model,
                retry_allowed=retry_allowed,
            )
        except InvalidModelResponseError as exc:
            internal_reason = exc.args[0] if exc.args else None
            self._diagnostics.reason_code = _safe_validation_reason_code(
                internal_reason
            )
            self._diagnostics.validation_details = exc.validation_details
            raise
        finally:
            self._diagnostics.retry_count += self._provider.last_retry_count


class _DiagnosticResponseValidator(ResponseValidator):
    def __init__(self, diagnostics: _ValidationDiagnostics) -> None:
        self._diagnostics = diagnostics

    def validate(self, request: Any, response: GenerateResponse) -> GenerateResponse:
        try:
            return super().validate(request, response)
        except InvalidModelResponseError as exc:
            internal_reason = exc.args[0] if exc.args else None
            self._diagnostics.reason_code = _safe_validation_reason_code(
                internal_reason
            )
            raise


def _safe_validation_reason_code(internal_reason: Any) -> str:
    if isinstance(internal_reason, str):
        return _SAFE_REASON_MAP.get(internal_reason, "schema_validation_failed")
    return "schema_validation_failed"


def build_safe_report(
    *,
    status_code: int,
    body: Any,
    headers: Mapping[str, str],
    latency_ms: float,
    validation_reason_code: str | None = None,
    validation_details: tuple[dict[str, str], ...] = (),
    retry_count: int = 0,
) -> LiveTestReport:
    """Build a report without copying untrusted response content."""
    error_code = _known_error_code(body)
    retry_after = headers.get("retry-after") or headers.get("Retry-After")

    if status_code == 200:
        try:
            GenerateResponse.model_validate(body)
        except Exception:
            return LiveTestReport(
                http_status=status_code,
                error_code=None,
                error_message="Response did not match GenerateResponse.",
                retry_after=retry_after,
                latency_ms=round(latency_ms, 2),
                validation_result="failed",
                validation_reason_code=(
                    validation_reason_code or "schema_validation_failed"
                ),
                validation_details=validation_details,
                retry_count=retry_count,
            )
        return LiveTestReport(
            http_status=status_code,
            error_code=None,
            error_message=None,
            retry_after=retry_after,
            latency_ms=round(latency_ms, 2),
            validation_result="passed",
            validation_reason_code=None,
            validation_details=(),
            retry_count=retry_count,
        )

    if status_code == 422:
        safe_message = VALIDATION_ERROR_MESSAGE
    else:
        safe_message = SAFE_ERROR_MESSAGES.get(error_code, UNKNOWN_ERROR_MESSAGE)

    return LiveTestReport(
        http_status=status_code,
        error_code=error_code,
        error_message=safe_message,
        retry_after=retry_after,
        latency_ms=round(latency_ms, 2),
        validation_result="failed",
        validation_reason_code=validation_reason_code,
        validation_details=validation_details,
        retry_count=retry_count,
    )


def _known_error_code(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    detail = body.get("detail")
    if not isinstance(detail, dict):
        return None
    code = detail.get("code")
    if not isinstance(code, str) or code not in SAFE_ERROR_MESSAGES:
        return None
    return code


def run_one_case(case_id: str) -> dict[str, Any]:
    """Call POST /generate exactly once for a selected dataset case."""
    from backend.app.api.routes.generate import get_generation_service
    from backend.app.main import app

    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    case = next((item for item in cases if item.get("id") == case_id), None)
    if case is None:
        raise ValueError(f"Unknown evaluation case: {case_id}")

    settings = Settings.from_env()
    selected_provider = create_llm_provider(settings)
    if selected_provider.selected_provider != settings.llm_provider:
        raise RuntimeError("Selected provider does not match configuration.")
    if selected_provider.selected_model != settings.llm_model:
        raise RuntimeError("Selected model does not match configuration.")

    diagnostics = _ValidationDiagnostics()
    provider = _DiagnosticProvider(selected_provider, diagnostics)

    app.dependency_overrides[get_generation_service] = lambda: GenerationService(
        provider,
        response_validator=_DiagnosticResponseValidator(diagnostics),
    )
    started = time.perf_counter()
    try:
        with TestClient(app) as client:
            response = client.post("/generate", json=case["input"])
    finally:
        latency_ms = (time.perf_counter() - started) * 1000
        app.dependency_overrides.pop(get_generation_service, None)

    try:
        body = response.json()
    except ValueError:
        body = None
    report = build_safe_report(
        status_code=response.status_code,
        body=body,
        headers=response.headers,
        latency_ms=latency_ms,
        validation_reason_code=diagnostics.reason_code,
        validation_details=diagnostics.validation_details,
        retry_count=diagnostics.retry_count,
    )
    return {
        "provider": provider.selected_provider,
        "model": provider.selected_model,
        **asdict(report),
    }


def _unexpected_failure_report(*, latency_ms: float) -> dict[str, Any]:
    return {
        "provider": os.getenv("LLM_PROVIDER") or None,
        "model": os.getenv("LLM_MODEL") or None,
        "http_status": None,
        "error_code": "LIVE_TEST_ERROR",
        "error_message": UNKNOWN_ERROR_MESSAGE,
        "retry_after": None,
        "latency_ms": round(latency_ms, 2),
        "validation_result": "failed",
        "validation_reason_code": None,
        "validation_details": (),
        "retry_count": 0,
    }


def _print_report(report: Mapping[str, Any]) -> None:
    print(json.dumps(dict(report), ensure_ascii=False), flush=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("case_id", help="Run exactly one case from evaluation/dataset.json")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    try:
        report = run_one_case(args.case_id)
    except Exception as exc:
        print(
            f"live-test diagnostic: {type(exc).__name__}",
            file=sys.stderr,
            flush=True,
        )
        report = _unexpected_failure_report(
            latency_ms=(time.perf_counter() - started) * 1000
        )
    _print_report(report)


if __name__ == "__main__":
    main()

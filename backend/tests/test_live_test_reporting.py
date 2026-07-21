import json
import asyncio

import pytest

from evaluation import live_test
from evaluation.live_test import (
    UNKNOWN_ERROR_MESSAGE,
    VALIDATION_ERROR_MESSAGE,
    _DiagnosticProvider,
    _ValidationDiagnostics,
    _safe_validation_reason_code,
    build_safe_report,
)
from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.services.llm.base import LLMProvider


class _SchemaFailureProvider(LLMProvider):
    @property
    def selected_provider(self) -> str:
        return "test"

    @property
    def selected_model(self) -> str:
        return "test-model"

    @property
    def last_retry_count(self) -> int:
        return 1

    async def generate_structured(self, **kwargs: object) -> object:
        del kwargs
        raise InvalidModelResponseError(
            "schema_validation_failed",
            validation_details=(
                {"field_path": "warnings", "error_type": "list_type", "issue": "invalid"},
            ),
        )


def test_diagnostic_provider_captures_only_sanitized_field_details() -> None:
    diagnostics = _ValidationDiagnostics()
    provider = _DiagnosticProvider(_SchemaFailureProvider(), diagnostics)

    with pytest.raises(InvalidModelResponseError):
        asyncio.run(
            provider.generate_structured(
                system_prompt="private prompt",
                user_prompt="private user message",
                response_model=object,
            )
        )

    assert diagnostics.reason_code == "schema_validation_failed"
    assert diagnostics.validation_details == (
        {"field_path": "warnings", "error_type": "list_type", "issue": "invalid"},
    )
    assert diagnostics.retry_count == 1


def test_reports_rate_limit_without_exposing_response_details() -> None:
    report = build_safe_report(
        status_code=429,
        body={
            "detail": {
                "code": "RATE_LIMITED",
                "message": "unsafe upstream details",
            }
        },
        headers={"retry-after": "120"},
        latency_ms=12.345,
    )

    assert report.http_status == 429
    assert report.error_code == "RATE_LIMITED"
    assert report.error_message == (
        "The message service is temporarily rate limited. Please try again."
    )
    assert report.retry_after == "120"
    assert report.latency_ms == 12.35
    assert report.validation_result == "failed"


def test_reports_known_502_errors_with_fixed_safe_messages() -> None:
    provider_error = build_safe_report(
        status_code=502,
        body={"detail": {"code": "LLM_PROVIDER_ERROR", "message": "secret"}},
        headers={},
        latency_ms=20,
    )
    invalid_model = build_safe_report(
        status_code=502,
        body={"detail": {"code": "INVALID_MODEL_RESPONSE"}},
        headers={},
        latency_ms=21,
    )

    assert provider_error.error_code == "LLM_PROVIDER_ERROR"
    assert provider_error.error_message == (
        "The message could not be generated. Please try again."
    )
    assert invalid_model.error_code == "INVALID_MODEL_RESPONSE"
    assert invalid_model.error_message == "The AI returned an invalid response."


def test_reports_invalid_response_shapes_without_indexing_or_leaking_content() -> None:
    unsafe_values = [
        None,
        "raw provider response",
        {"detail": []},
        {"detail": {"message": "raw provider response"}},
        {"detail": {"code": {"nested": "value"}}},
        {"detail": {"code": "UNKNOWN", "message": "raw provider response"}},
    ]

    for body in unsafe_values:
        report = build_safe_report(
            status_code=502,
            body=body,
            headers={},
            latency_ms=1,
        )
        assert report.error_code is None
        assert report.error_message == UNKNOWN_ERROR_MESSAGE
        assert report.validation_result == "failed"


def test_reports_fastapi_validation_errors_without_exposing_submitted_input() -> None:
    report = build_safe_report(
        status_code=422,
        body={
            "detail": [
                {
                    "type": "string_too_short",
                    "loc": ["body", "message"],
                    "msg": "String should have at least 1 character",
                    "input": "private user message",
                }
            ]
        },
        headers={},
        latency_ms=4,
    )

    assert report.error_code is None
    assert report.error_message == VALIDATION_ERROR_MESSAGE
    assert report.retry_after is None
    assert report.validation_result == "failed"


def _assert_single_json_report(stdout: str) -> dict[str, object]:
    lines = stdout.splitlines()
    assert len(lines) == 1
    report = json.loads(lines[0])
    assert set(report) == {
        "provider",
        "model",
        "http_status",
        "error_code",
        "error_message",
        "retry_after",
        "latency_ms",
        "validation_result",
        "validation_reason_code",
        "validation_details",
        "retry_count",
    }
    return report


@pytest.mark.parametrize(
    ("status", "code", "message"),
    [
        (200, None, None),
        (
            429,
            "RATE_LIMITED",
            "The message service is temporarily rate limited. Please try again.",
        ),
        (
            502,
            "INVALID_MODEL_RESPONSE",
            "The AI returned an invalid response.",
        ),
    ],
)
def test_cli_prints_one_json_object_for_http_result(
    status: int,
    code: str | None,
    message: str | None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        live_test,
        "run_one_case",
        lambda case_id: {
            "provider": "openrouter",
            "model": "test-model",
            "http_status": status,
            "error_code": code,
            "error_message": message,
            "retry_after": "60" if status == 429 else None,
            "latency_ms": 10.5,
            "validation_result": "passed" if status == 200 else "failed",
            "validation_reason_code": (
                "schema_validation_failed" if status == 502 else None
            ),
            "validation_details": (
                ({"field_path": "warnings", "error_type": "list_type", "issue": "invalid"},)
                if status == 502
                else ()
            ),
            "retry_count": 1 if status == 502 else 0,
        },
    )

    live_test.main(["late-payment-th"])

    captured = capsys.readouterr()
    report = _assert_single_json_report(captured.out)
    assert captured.err == ""
    assert report["http_status"] == status
    assert report["error_code"] == code
    assert report["error_message"] == message


@pytest.mark.parametrize(
    ("internal_reason", "safe_reason"),
    [
        ("unsupported_fact_claim", "unsupported_fact"),
        ("unsupported_number", "unsupported_fact"),
        ("unsupported_apology", "unsupported_apology"),
        ("unsupported_future_commitment", "unsupported_commitment"),
        ("unsupported_risk_flag", "unsupported_risk_flag"),
        ("placeholder_present", "placeholder_detected"),
        ("malformed_json", "malformed_json"),
        ("unknown internal detail", "schema_validation_failed"),
    ],
)
def test_maps_internal_validation_reasons_to_safe_codes(
    internal_reason: str, safe_reason: str
) -> None:
    assert _safe_validation_reason_code(internal_reason) == safe_reason


def test_cli_prints_one_json_object_after_unexpected_exception(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(case_id: str) -> dict[str, object]:
        del case_id
        raise RuntimeError("raw provider response must not be printed")

    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setattr(live_test, "run_one_case", fail)

    live_test.main(["late-payment-th"])

    captured = capsys.readouterr()
    report = _assert_single_json_report(captured.out)
    assert "raw provider response" not in captured.out
    assert "raw provider response" not in captured.err
    assert captured.err == "live-test diagnostic: RuntimeError\n"
    assert report["http_status"] is None
    assert report["error_code"] == "LIVE_TEST_ERROR"
    assert report["error_message"] == UNKNOWN_ERROR_MESSAGE
    assert report["validation_result"] == "failed"
    assert report["validation_reason_code"] is None
    assert report["validation_details"] == []
    assert report["retry_count"] == 0

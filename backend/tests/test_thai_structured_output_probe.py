import asyncio
import json
from pathlib import Path

from backend.app.core.exceptions import InvalidModelResponseError
from evaluation.thai_structured_output_probe import CASES, METADATA_FIELDS, run_probe


class Recorder:
    def __init__(self) -> None:
        self.calls = 0
        self.exact_cost_usd = 0.0


class ValidService:
    _provider = type("Provider", (), {"selected_model": "offline-model"})()

    async def generate(self, _request: object) -> None:
        return None


class TruncatedService(ValidService):
    async def generate(self, _request: object) -> None:
        self.last_verified_metrics = {"edit_rewrite_diagnostics": ({
            "parse_category": "truncated_json", "finish_reason": "length",
            "native_finish_reason": "max_tokens", "prompt_token_count": 101,
            "completion_token_count": 12, "requested_max_tokens": None,
            "response_format_type": "json_schema", "response_length": 9,
            "provider": "openrouter", "model": "offline-model",
        },)}
        raise InvalidModelResponseError("invalid")


def test_probe_runs_exactly_three_attempts_per_historical_case() -> None:
    result = asyncio.run(run_probe(ValidService(), Recorder(), persist=False))

    assert [(item["case_id"], item["attempt_number"]) for item in result["attempts"]] == [
        (case["id"], attempt) for case in CASES for attempt in (1, 2, 3)
    ]
    assert result["aggregate"]["attempts_completed"] == 9
    assert result["aggregate"]["valid_responses"] == 9
    assert all(tuple(item) == METADATA_FIELDS for item in result["attempts"])


def test_probe_persists_only_sanitized_metadata_and_aggregates_truncation(tmp_path: Path) -> None:
    results_path, report_path = tmp_path / "probe.json", tmp_path / "probe.md"
    result = asyncio.run(run_probe(TruncatedService(), Recorder(), results_path=results_path, report_path=report_path))

    saved = json.loads(results_path.read_text(encoding="utf-8"))
    assert result["aggregate"]["truncated_json_count"] == 9
    assert result["aggregate"]["failures_by_finish_reason"] == {"length": 9}
    assert all(set(item) == set(METADATA_FIELDS) for item in saved["attempts"])
    persisted = results_path.read_text(encoding="utf-8") + report_path.read_text(encoding="utf-8")
    assert "raw_response" not in persisted
    assert "replacement_text" not in persisted

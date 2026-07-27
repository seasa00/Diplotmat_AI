import asyncio
import json

from backend.app.core.config import GenerationMode
from backend.app.models.internal import EditPlan
from backend.app.services.edit_rewrite import EditPlanValidator
from backend.app.services.generation_service import GenerationService
from evaluation.edit_rewrite_smoke import RecordingClient, SanitizedPlanRecorder, run_suite


class Provider:
    selected_model = "test-model"

    async def generate_structured(self, **kwargs):
        request = kwargs["user_prompt"]
        # The service source text is unavailable to a provider test double; each
        # case uses one harmless all-KEEP plan constructed from its known request.
        for raw in (
            "I will not take additional work.",
            "I will not revise again until final requirements arrive on Friday.",
            "The account ID is missing. Please provide it for investigation.",
            "I have not verified the cause. Please provide supporting records.",
        ):
            if raw in request:
                return EditPlanValidator().source_plan(raw)
        raise AssertionError("case source was not present in prompt")


def test_runner_persists_sanitized_four_case_measurements(tmp_path):
    recorder = RecordingClient()
    provider = SanitizedPlanRecorder(Provider())
    service = GenerationService(provider, generation_mode=GenerationMode.EDIT_REWRITE)
    results, report = tmp_path / "results.json", tmp_path / "report.md"
    try:
        output = asyncio.run(run_suite(service, recorder, results_path=results, report_path=report))
    finally:
        asyncio.run(recorder.aclose())

    saved = json.loads(results.read_text())
    assert output["aggregate"]["cases_attempted"] == 4
    assert saved["aggregate"]["valid_responses"] == 4
    assert saved["aggregate"]["provider_calls"] == 0
    assert all(
        set(case["operation_counts"]) == {"keep", "delete", "replace"}
        and case["operation_counts"]["keep"] == sum(case["span_classifications"].values())
        and case["operation_counts"]["delete"] == 0
        and case["operation_counts"]["replace"] == 0
        and case["exact_source_reconstruction"]
        for case in saved["cases"]
    )
    artifact = results.read_text() + report.read_text()
    assert "OPENROUTER_API_KEY" not in artifact
    assert "I will not take additional work" not in artifact

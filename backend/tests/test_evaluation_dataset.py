import json
from pathlib import Path

from backend.app.models.requests import GenerateRequest


DATASET = Path(__file__).parents[2] / "evaluation" / "dataset.json"


def test_evaluation_dataset_covers_required_categories_with_valid_requests() -> None:
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    expected_categories = {
        "unclear_requirements",
        "late_payment",
        "repeated_revisions",
        "declining_extra_work",
        "deadline_conflict",
        "firm_boundaries",
        "thai_input",
        "english_input",
    }

    assert {case["category"] for case in cases} == expected_categories
    assert len({case["id"] for case in cases}) == len(cases) == 8
    for case in cases:
        GenerateRequest.model_validate(case["input"])
        assert set(case["expected"]) == {
            "facts",
            "requested_actions",
            "boundaries",
            "forbidden",
        }

import json
from pathlib import Path

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.response_validator import ResponseValidator


ROOT = Path(__file__).parents[2]
FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures/nemotron_output_failures.json").read_text(
        encoding="utf-8"
    )
)
CASES = {
    case["id"]: case
    for case in json.loads((ROOT / "evaluation/dataset.json").read_text(encoding="utf-8"))
}


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda item: item["case_id"])
def test_captured_nemotron_failure_is_rejected_for_exact_reason(
    fixture: dict[str, str],
) -> None:
    request = GenerateRequest.model_validate(CASES[fixture["case_id"]]["input"])
    response = GenerateResponse.model_validate_json(
        fixture["sanitized_assistant_content"]
    )

    with pytest.raises(InvalidModelResponseError) as captured:
        ResponseValidator().validate(request, response)

    assert str(captured.value) == fixture["expected_failure"]

    corrected_content = fixture.get("sanitized_corrected_content")
    if corrected_content is not None:
        corrected = GenerateResponse.model_validate_json(corrected_content)
        assert ResponseValidator().validate(request, corrected) is corrected

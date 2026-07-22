import pytest
from pydantic import ValidationError

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import ExtractionResult
from backend.app.services.relation_validator import RelationValidator
from backend.tests.test_generation_service import draft, extraction


def test_regression_rejects_specification_replacing_handling_as_cause() -> None:
    with pytest.raises(InvalidModelResponseError, match="atomic_fact_subject_replaced") as captured:
        RelationValidator().validate_generation(extraction(), draft(subject="specification"))
    assert captured.value.validation_details == ({
        "field_path": "realized_atomic_facts",
        "error_type": "relationship_mismatch",
        "issue": "invalid",
    },)


def test_exact_relationship_ledger_is_accepted() -> None:
    generated = draft()
    assert RelationValidator().validate_generation(extraction(), generated) is generated


def test_internal_extraction_schema_is_strict() -> None:
    payload = extraction().model_dump()
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate(payload)

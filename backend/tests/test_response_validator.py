import pytest
from pydantic import ValidationError

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.response_validator import ResponseValidator


def request(**changes: str) -> GenerateRequest:
    values = {
        "message": "The requirements are unclear and payment is late.",
        "channel": "email",
        "tone": "firm",
        "goal": "Request clarification and payment before further revisions",
        "recipient": "client",
        "language": "en",
    }
    values.update(changes)
    return GenerateRequest.model_validate(values)


def response(**draft_changes: str | None) -> GenerateResponse:
    draft = {"subject": "Requirements and payment", "body": "Please clarify the requirements and resolve the late payment before further revisions."}
    draft.update(draft_changes)
    return GenerateResponse.model_validate(
        {
            "draft": draft,
            "analysis": {
                "emotions": ["frustration"],
                "original_intent": "Pause revisions until the issues are resolved",
                "facts": ["Requirements are unclear", "Payment is late"],
                "requested_actions": ["Clarify requirements", "Resolve payment"],
                "boundaries": ["No further revisions until resolution"],
                "risk_flags": [],
            },
            "transformation": {
                "preserved_points": ["Further revisions are paused"],
                "removed_elements": [],
            },
            "warnings": [],
        }
    )


@pytest.mark.parametrize(
    "body",
    [
        "I apologize. Please clarify the requirements.",
        "I promise to complete this after payment.",
        "I will complete the work after payment.",
        "This is my fault. Please clarify the requirements.",
        "Please see the attached file.",
        "Please respond by [DATE].",
        "Please respond by 15 July.",
    ],
)
def test_rejects_unsupported_draft_content(body: str) -> None:
    with pytest.raises(InvalidModelResponseError):
        ResponseValidator().validate(request(), response(body=body))


def test_allows_an_explicitly_requested_apology() -> None:
    result = ResponseValidator().validate(
        request(goal="Apologize and request clarification"),
        response(body="I apologize. Please clarify the requirements."),
    )
    assert result.draft.body.startswith("I apologize")


def test_requires_subject_only_for_email() -> None:
    with pytest.raises(InvalidModelResponseError):
        ResponseValidator().validate(request(), response(subject=None))

    chat_request = request(channel="chat")
    with pytest.raises(InvalidModelResponseError):
        ResponseValidator().validate(chat_request, response())


def test_response_schema_rejects_null_arrays_empty_text_and_extra_fields() -> None:
    payload = response().model_dump()
    payload["analysis"]["facts"] = None
    with pytest.raises(ValidationError):
        GenerateResponse.model_validate(payload)


def test_firm_boundary_th_rejects_temporary_inability_and_preserves_refusal() -> None:
    firm_request = request(
        message="ฉันจะไม่ทำงานเพิ่มนอกขอบเขต กรุณายืนยันขอบเขตเดิมก่อน",
        channel="chat",
        goal="ยืนยันว่าจะไม่รับงานนอกขอบเขต",
        recipient="client",
        language="th",
    )
    with pytest.raises(InvalidModelResponseError):
        ResponseValidator().validate(
            firm_request,
            response(
                subject=None,
                body="ยังไม่สามารถรับดำเนินงานส่วนที่เพิ่มเติมนอกขอบเขตเดิมได้",
            ),
        )

    accepted = ResponseValidator().validate(
        firm_request,
        response(
            subject=None,
            body="จะไม่รับงานเพิ่มเติมนอกขอบเขต กรุณายืนยันขอบเขตเดิมก่อน",
        ),
    )
    assert "จะไม่รับ" in accepted.draft.body


def test_late_payment_th_rejects_unsupported_agreement_claim() -> None:
    late_payment_request = request(
        message="จะไม่แก้ให้แล้ว งานก็สั่งไม่รู้เรื่อง เงินก็ยังไม่จ่าย",
        goal="ขอให้ชี้แจงขอบเขตงานและชำระเงินก่อนแก้ไขเพิ่มเติม",
        language="th",
    )
    with pytest.raises(InvalidModelResponseError):
        ResponseValidator().validate(
            late_payment_request,
            response(body="กรุณาชำระเงินตามข้อตกลงก่อนแก้ไขเพิ่มเติม"),
        )


def test_repeated_revisions_allows_need_without_treating_it_as_a_promise() -> None:
    repeated_request = request(
        message=(
            "This is the fourth revision caused by changing instructions. "
            "I need final requirements before making more changes."
        ),
        channel="chat",
        tone="professional",
        goal="Obtain final requirements before more revisions",
        recipient="coworker",
    )
    accepted = ResponseValidator().validate(
        repeated_request,
        response(
            subject=None,
            body=(
                "This is the fourth revision due to changing instructions. "
                "I will need the final requirements before making further changes."
            ),
        ),
    )
    assert "I will need" in accepted.draft.body


def test_normalizes_literal_newlines_and_rejects_uncontrolled_risk_flags() -> None:
    normalized = ResponseValidator().validate(
        request(), response(body="First paragraph.\\n\\nSecond paragraph.")
    )
    assert normalized.draft.body == "First paragraph.\n\nSecond paragraph."

    payload = response().model_dump()
    payload["analysis"]["risk_flags"] = ["Potential project delay"]
    with pytest.raises(InvalidModelResponseError):
        ResponseValidator().validate(request(), GenerateResponse.model_validate(payload))

    payload = response().model_dump()
    payload["analysis"]["original_intent"] = ""
    with pytest.raises(ValidationError):
        GenerateResponse.model_validate(payload)


def test_thai_unclear_details_must_remain_explicit() -> None:
    unclear_request = request(
        message="สั่งงานมั่วมาก ช่วยส่งรายละเอียดที่ชัดเจนมาก่อน",
        channel="chat",
        tone="professional",
        goal="ขอรายละเอียดงานที่ชัดเจน",
        recipient="coworker",
        language="th",
    )
    missing_fact = response(
        subject=None,
        body="ขอรายละเอียดงานที่ชัดเจนก่อนดำเนินการครับ",
    )
    missing_fact.analysis.facts = []
    with pytest.raises(InvalidModelResponseError, match="unclear_details_fact_missing"):
        ResponseValidator().validate(unclear_request, missing_fact)

    explicit_fact = response(
        subject=None,
        body="รายละเอียดงานปัจจุบันยังไม่ชัดเจน กรุณาส่งรายละเอียดที่ชัดเจนก่อนดำเนินการ",
    )
    explicit_fact.analysis.facts = ["รายละเอียดงานปัจจุบันยังไม่ชัดเจน"]
    assert ResponseValidator().validate(unclear_request, explicit_fact) is explicit_fact

    payload = response().model_dump()
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        GenerateResponse.model_validate(payload)

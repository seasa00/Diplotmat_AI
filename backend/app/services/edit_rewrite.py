import re

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import EditOperationType, EditPlan, TextSpan
from backend.app.models.requests import Channel, GenerateRequest


_BOUNDARY = re.compile(r"(?:[.!?]+(?:[ \t\r\n]+|$)|\n+)")
_SUBJECTS = {
    "en": {
        "general": "Workplace message",
        "unclear_requirements": "Request for clarification",
        "decline_extra_work": "Workload request",
        "late_payment": "Payment status request",
        "deadline_conflict": "Deadline discussion",
        "repeated_revisions": "Revision request",
        "complaint_response": "Response to your concern",
        "escalation": "Request for review",
    },
    "th": {
        "general": "ข้อความเกี่ยวกับการทำงาน",
        "unclear_requirements": "ขอความชัดเจนเกี่ยวกับรายละเอียดงาน",
        "decline_extra_work": "คำขอเกี่ยวกับภาระงาน",
        "late_payment": "ขอติดตามสถานะการชำระเงิน",
        "deadline_conflict": "หารือเกี่ยวกับกำหนดส่งงาน",
        "repeated_revisions": "คำขอเกี่ยวกับการแก้ไขงาน",
        "complaint_response": "การตอบกลับข้อกังวล",
        "escalation": "ขอให้ตรวจสอบ",
    },
}


class EditPlanValidator:
    """Own deterministic span structure and assemble bounded model edits."""

    def source_plan(self, raw_response: str) -> EditPlan:
        spans = split_text_spans(raw_response)
        return EditPlan(
            spans=spans,
            operations=[
                {"span_id": span.id, "operation": EditOperationType.KEEP}
                for span in spans
            ],
        )

    def validate(self, raw_response: str, plan: EditPlan) -> None:
        expected = split_text_spans(raw_response)
        if plan.spans != expected:
            raise InvalidModelResponseError("edit_plan_source_spans_modified")
        if len(plan.operations) != len(expected):
            raise InvalidModelResponseError("edit_plan_operation_count_mismatch")
        for span, operation in zip(expected, plan.operations):
            if operation.span_id != span.id:
                raise InvalidModelResponseError("edit_plan_operations_reordered")
            if operation.operation == EditOperationType.REPLACE:
                if not operation.replacement_text or not operation.replacement_text.strip():
                    raise InvalidModelResponseError("edit_plan_replace_text_required")
            elif operation.replacement_text is not None:
                raise InvalidModelResponseError("edit_plan_unexpected_replacement_text")

    @staticmethod
    def assemble(plan: EditPlan) -> str:
        return "".join(
            span.text if operation.operation == EditOperationType.KEEP
            else "" if operation.operation == EditOperationType.DELETE
            else operation.replacement_text or ""
            for span, operation in zip(plan.spans, plan.operations)
        )

    @staticmethod
    def subject_for(request: GenerateRequest) -> str | None:
        if request.channel is Channel.CHAT:
            return None
        language = request.language.value
        scenario = request.scenario.value
        return _SUBJECTS[language].get(scenario, _SUBJECTS[language]["general"])


def split_text_spans(raw_response: str) -> list[TextSpan]:
    """Partition a Python Unicode string without discarding its delimiters."""
    spans: list[TextSpan] = []
    start = 0
    for match in _BOUNDARY.finditer(raw_response):
        end = match.end()
        if end > start:
            spans.append(TextSpan(
                id=f"span.{len(spans)}", start=start, end=end,
                text=raw_response[start:end],
            ))
            start = end
    if start < len(raw_response):
        spans.append(TextSpan(
            id=f"span.{len(spans)}", start=start, end=len(raw_response),
            text=raw_response[start:],
        ))
    return spans

import re
import unicodedata

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import EditOperationType, EditPlan, TextSpan
from backend.app.models.requests import Channel, GenerateRequest
from backend.app.services.anchor_extractor import AnchorExtractor


_BOUNDARY = re.compile(r"(?:[.!?]+(?:[ \t\r\n]+|$)|\n+)")
_NUMBER = re.compile(r"(?<!\w)\d+(?:[.,:/-]\d+)*(?!\w)")
_DATE_TIME = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|"
    r"today|tomorrow|yesterday|noon|midnight|\d{1,2}:\d{2}(?:\s*[ap]m)?)\b|"
    r"วันนี้|พรุ่งนี้|เมื่อวาน|วัน(?:จันทร์|อังคาร|พุธ|พฤหัสบดี|ศุกร์|เสาร์|อาทิตย์)",
    re.I,
)
_IDENTIFIER = re.compile(
    r"\b(?:account|ticket|order|invoice)\s+ID\b|"
    r"\b(?:ID|PO)[-#: ]+[A-Z0-9][A-Z0-9._/-]*\b", re.I,
)
_QUOTED = re.compile(r'"[^"\n]+"|“[^”\n]+”|\'[^\'\n]+\'')
_REFUSAL = re.compile(r"\b(?:I|we)\s+(?:will not|won't|refuse to|cannot|can't)\b|จะไม่|ไม่รับ|ไม่ดำเนินการต่อ", re.I)
_REQUEST = re.compile(r"\b(?:please|could you|can you|provide|confirm|send|clarify|review|pay)\b|กรุณา|โปรด|ขอให้|ยืนยัน|ส่ง|ชี้แจง|ตรวจสอบ|ชำระ", re.I)
_ACTION = re.compile(r"\b(?:provide|confirm|send|clarify|review|approve|pay|revise|submit)\b|ยืนยัน|ส่ง|ชี้แจง|ตรวจสอบ|อนุมัติ|ชำระ|แก้ไข", re.I)
_THAI_PAYMENT_STATUS_CONFIRMATION = re.compile(
    r"(?:กรุณา|โปรด|ขอให้)?\s*ยืนยันสถานะการชำระเงิน", re.I
)
_CONDITION = re.compile(r"\b(?:until|before|unless|if)\b|จนกว่า|ก่อน|เว้นแต่|หาก", re.I)
_TIMING = re.compile(r"\b(?:by|before|after|until|today|tomorrow|yesterday)\b|ภายใน|ก่อน|หลัง|จนกว่า", re.I)
_COMPLAINT = re.compile(r"\b(?:missing|late|ignored|unclear|wrong|failed|delay|outstanding|overdue)\b|หาย|ล่าช้า|ไม่ชัดเจน|ผิด|เพิกเฉย|ค้าง", re.I)
_ATTACK = re.compile(r"\b(?:idiot|stupid|incompetent|useless)\b|โง่|ไร้ความสามารถ", re.I)
_EMOTION = re.compile(r"\b(?:damn|fuck|shit|hell)\b|เว้ย|โว้ย|เหี้ย", re.I)
_NEGATION = re.compile(r"\b(?:not|never|no|won't|cannot|can't|refuse)\b|ไม่|ห้าม", re.I)
_FUTURE = re.compile(r"\b(?:I|we)\s+(?:will|shall)\s+(?!not\b)|\b(?:I'll|we'll)\b|(?:ฉัน|เรา)\s*จะ(?!ไม่)", re.I)
_APOLOGY = re.compile(r"\b(?:sorry|apolog(?:y|ize|ise))\b|ขอโทษ|ขออภัย", re.I)
_AGREEMENT = re.compile(r"\b(?:as agreed|we agree|I agree)\b|ตามที่ตกลง|เราเห็นด้วย", re.I)
_CAUSE = re.compile(r"\b(?:because|caused?|due to|therefore)\b|เพราะ|เนื่องจาก", re.I)
_FIRST_PERSON = re.compile(r"\b(?:I|we)\b|(?:ฉัน|เรา)", re.I)
_SECOND_PERSON = re.compile(r"\b(?:you|your)\b|คุณ", re.I)
_WORD = re.compile(r"[A-Za-zก-๙]{3,}")
_SAFE_DELIVERY_WORDS = {
    "please", "kindly", "request", "requested", "regarding", "about", "the",
    "and", "or", "to", "of", "for", "with", "that", "this", "your", "our",
    "remain", "remains", "need", "needs", "needed", "can", "cannot", "unable",
    "proceed", "continue", "clarification", "clarify", "confirm", "confirmation",
    "review", "provide", "provided", "be", "is", "are", "will", "not",
}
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

    def __init__(self) -> None:
        # Deliberately excludes source or generated text.
        self.last_diagnostics: tuple[dict[str, object], ...] = ()
        self._last_protected_component: str | None = None

    def source_plan(self, raw_response: str) -> EditPlan:
        spans = split_text_spans(raw_response)
        return EditPlan(
            spans=spans,
            operations=[
                {"span_id": span.id, "operation": EditOperationType.KEEP}
                for span in spans
            ],
        )

    def validate(
        self, raw_response: str, plan: EditPlan, *, request: GenerateRequest | None = None
    ) -> EditPlan:
        self.last_diagnostics = ()
        self._last_protected_component = None
        expected = split_text_spans(raw_response)
        if plan.spans != expected:
            self._record_failure(
                span_id=None, span_classification="plan", operation_type=None,
                failure_category="provider_schema_invalid",
                validator_reason="source_spans_modified", replacement_present=False,
                expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
            )
            raise InvalidModelResponseError("edit_plan_source_spans_modified")
        if len(plan.operations) != len(expected):
            self._record_failure(
                span_id=None, span_classification="plan", operation_type=None,
                failure_category="operation_count_invalid",
                validator_reason="operation_count_mismatch", replacement_present=False,
                expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
            )
            raise InvalidModelResponseError("edit_plan_operation_count_mismatch")
        for span, operation in zip(expected, plan.operations):
            if operation.span_id != span.id:
                self._record_failure(
                    span_id=operation.span_id, span_classification=self.classify_span(span.text),
                    operation_type=operation.operation.value,
                    failure_category=("span_id_invalid" if operation.span_id not in {item.id for item in expected} else "operation_order_invalid"),
                    validator_reason=("span_id_unknown" if operation.span_id not in {item.id for item in expected} else "operation_span_order_mismatch"),
                    replacement_present=operation.replacement_text is not None,
                    expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
                )
                raise InvalidModelResponseError("edit_plan_operations_reordered")

        normalized_plan = self._normalize_operations(expected, plan)

        for span, operation in zip(expected, normalized_plan.operations):
            if operation.operation == EditOperationType.REPLACE:
                if not operation.replacement_text or not operation.replacement_text.strip():
                    self._record_failure(
                        span_id=span.id, span_classification=self.classify_span(span.text),
                        operation_type=operation.operation.value, failure_category="replace_missing_replacement",
                        validator_reason="replacement_required", replacement_present=False,
                        expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
                    )
                    raise InvalidModelResponseError("edit_plan_replace_text_required")
            elif operation.replacement_text is not None:
                self._record_failure(
                    span_id=span.id, span_classification=self.classify_span(span.text),
                    operation_type=operation.operation.value, failure_category="keep_delete_has_replacement",
                    validator_reason="replacement_not_allowed", replacement_present=True,
                    expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
                )
                raise InvalidModelResponseError("edit_plan_unexpected_replacement_text")

        if request is None:
            return normalized_plan
        for span, operation in zip(expected, normalized_plan.operations):
            classification = self.classify_span(span.text)
            try:
                if operation.operation is EditOperationType.DELETE:
                    self._validate_delete(request, span.text, classification)
                elif operation.operation is EditOperationType.REPLACE:
                    assert operation.replacement_text is not None
                    self._validate_replacement(request, span.text, operation.replacement_text, classification)
            except InvalidModelResponseError as exc:
                self._record_failure(
                    span_id=span.id, span_classification=classification,
                    operation_type=operation.operation.value,
                    failure_category=self._failure_category(str(exc), operation.operation),
                    validator_reason=self._bounded_reason(str(exc)),
                    replacement_present=operation.replacement_text is not None,
                    expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
                )
                raise

        body = self.assemble(normalized_plan)
        try:
            self._validate_assembled_body(request, body)
        except InvalidModelResponseError as exc:
            self._record_failure(
                span_id=None, span_classification="plan", operation_type=None,
                failure_category="plan_level_validation_failed",
                validator_reason=self._bounded_reason(str(exc)), replacement_present=False,
                expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
            )
            raise
        return normalized_plan

    def _record_failure(self, **diagnostic: object) -> None:
        self.last_diagnostics = (diagnostic,)

    @staticmethod
    def _bounded_reason(reason: str) -> str:
        return reason[:80]

    @staticmethod
    def _failure_category(reason: str, operation: EditOperationType) -> str:
        if operation is EditOperationType.DELETE:
            return "delete_not_allowed"
        if reason == "edit_replace_protected_content_missing":
            return "protected_content_missing"
        if reason.startswith("edit_unsupported") or reason == "edit_external_context_promoted":
            return "unsupported_content_added"
        return "replacement_meaning_not_preserved"

    def _normalize_operations(self, spans: list[TextSpan], plan: EditPlan) -> EditPlan:
        """Apply source-derived operation choices before replacement validation."""
        normalized_plan = plan.model_copy(deep=True)
        for span, operation in zip(spans, normalized_plan.operations):
            category = self._normalization_category(span.text)
            if category == "standalone_unprofessional":
                operation.operation = EditOperationType.DELETE
                operation.replacement_text = None
            elif category == "clean_substantive":
                operation.operation = EditOperationType.KEEP
                operation.replacement_text = None
            elif category == "mixed" and operation.operation is not EditOperationType.REPLACE:
                self._record_failure(
                    span_id=span.id, span_classification=self.classify_span(span.text),
                    operation_type=operation.operation.value,
                    failure_category="mixed_span_requires_replace",
                    validator_reason="mixed_span_requires_replace",
                    replacement_present=operation.replacement_text is not None,
                    expected_operation_count=len(spans),
                    observed_operation_count=len(plan.operations),
                )
                raise InvalidModelResponseError("edit_plan_mixed_span_requires_replace")
        return normalized_plan

    @staticmethod
    def _normalization_category(text: str) -> str:
        has_unprofessional = bool(_ATTACK.search(text) or _EMOTION.search(text))
        substantive = any(pattern.search(text) for pattern in (
            _REFUSAL, _REQUEST, _CONDITION, _TIMING, _COMPLAINT, _NUMBER,
            _DATE_TIME, _IDENTIFIER, _QUOTED,
        ))
        if has_unprofessional and substantive:
            return "mixed"
        if has_unprofessional:
            return "standalone_unprofessional"
        if substantive:
            return "clean_substantive"
        return "unknown"

    @staticmethod
    def classify_span(text: str) -> str:
        """Conservative deterministic category; mixed substantive spans stay protected."""
        has_attack, has_emotion = bool(_ATTACK.search(text)), bool(_EMOTION.search(text))
        substantive = any(pattern.search(text) for pattern in (
            _REFUSAL, _REQUEST, _CONDITION, _TIMING, _COMPLAINT, _NUMBER,
            _DATE_TIME, _IDENTIFIER, _QUOTED,
        ))
        if has_attack and not substantive:
            return "personal_attack"
        if has_emotion and not substantive:
            return "emotional_expression"
        if _REFUSAL.search(text) and _CONDITION.search(text):
            return "boundary"
        if _REFUSAL.search(text):
            return "refusal"
        if _REQUEST.search(text):
            return "request"
        if _CONDITION.search(text):
            return "condition"
        if _TIMING.search(text) or _DATE_TIME.search(text):
            return "timing"
        if _COMPLAINT.search(text):
            return "complaint"
        if any(pattern.search(text) for pattern in (_NUMBER, _IDENTIFIER, _QUOTED)):
            return "fact"
        return "neutral"

    def _validate_delete(self, request: GenerateRequest, source: str, classification: str) -> None:
        if classification not in {"emotional_expression", "personal_attack"}:
            self._reject("edit_delete_not_eligible", classification)
        if self._has_protected_content(request, source):
            self._reject("edit_delete_protected_content", "protected_literal")

    def _validate_replacement(self, request: GenerateRequest, source: str, replacement: str, classification: str) -> None:
        replacement_normalized = self._normalize(replacement)
        if request.received_message:
            received = self._normalize(request.received_message)
            raw = self._normalize(request.raw_response)
            if received and received not in raw and received in replacement_normalized:
                self._reject("edit_external_context_promoted", "received_message")
        for kind, values in self._protected_values(request, source).items():
            for value in values:
                if self._normalize(value) not in replacement_normalized:
                    self._reject("edit_replace_protected_content_missing", kind)
        if _NEGATION.search(source) and not _NEGATION.search(replacement):
            self._reject("edit_replace_negation_missing", "negation")
        if classification == "refusal" and not _REFUSAL.search(replacement):
            self._reject("edit_replace_refusal_weakened", "refusal")
        if classification == "request" and not _REQUEST.search(replacement):
            self._reject("edit_replace_request_missing", "request")
        if classification == "boundary" and (not _REFUSAL.search(replacement) or not _CONDITION.search(replacement)):
            self._reject("edit_replace_boundary_missing", "boundary")
        if classification == "condition" and not _CONDITION.search(replacement):
            self._reject("edit_replace_condition_missing", "condition")
        if classification == "timing" and not (_TIMING.search(replacement) or _DATE_TIME.search(replacement)):
            self._reject("edit_replace_timing_missing", "timing")
        self._validate_unsupported_additions(request, replacement, source)
        if bool(_FIRST_PERSON.search(source)) != bool(_FIRST_PERSON.search(replacement)):
            self._reject("edit_replace_actor_changed", "actor")
        if bool(_SECOND_PERSON.search(source)) != bool(_SECOND_PERSON.search(replacement)):
            self._reject("edit_replace_actor_changed", "actor")

    def _validate_assembled_body(self, request: GenerateRequest, body: str) -> None:
        normalized = self._normalize(body)
        for item in request.must_include:
            if self._normalize(item) not in normalized:
                self._reject("edit_must_include_missing", "must_include")
        if any(self._normalize(item) in normalized for item in request.must_not_say):
            self._reject("edit_must_not_say_present", "must_not_say")
        # received_message is context, never an allowable source of assertions.
        if request.received_message:
            received = self._normalize(request.received_message)
            raw = self._normalize(request.raw_response)
            if received and received not in raw and received in normalized:
                self._reject("edit_external_context_promoted", "received_message")
        self._validate_unsupported_additions(request, body, request.raw_response)

    def _validate_unsupported_additions(self, request: GenerateRequest, text: str, allowed_source: str) -> None:
        normalized = self._normalize(text)
        for pattern, category in ((_APOLOGY, "unsupported_apology"), (_FUTURE, "unsupported_future_commitment"), (_AGREEMENT, "unsupported_agreement"), (_CAUSE, "unsupported_cause")):
            if pattern.search(text) and not pattern.search(allowed_source):
                self._reject(f"edit_{category}", category)
        if _REQUEST.search(text) and not _REQUEST.search(allowed_source):
            self._reject("edit_unsupported_recipient_action", "recipient_action")
        source_actions = self._recipient_actions(allowed_source)
        if _REQUEST.search(text) and self._recipient_actions(text) - source_actions:
            self._reject("edit_unsupported_recipient_action", "recipient_action")
        source_words = {word.casefold() for word in _WORD.findall(allowed_source)}
        unsupported = {
            word.casefold() for word in _WORD.findall(text)
            if word.casefold() not in source_words and word.casefold() not in _SAFE_DELIVERY_WORDS
        }
        if unsupported:
            self._reject("edit_unsupported_fact", "fact")

    def _protected_values(self, request: GenerateRequest, text: str) -> dict[str, list[str]]:
        values = {
            "number": _NUMBER.findall(text), "date_time": _DATE_TIME.findall(text),
            "identifier": _IDENTIFIER.findall(text), "quoted_text": _QUOTED.findall(text),
            "must_include": [item for item in request.must_include if self._normalize(item) in self._normalize(text)],
            "name": [],
        }
        names = AnchorExtractor._protected_names(text)
        values["name"] = [item.value for item in names]
        return values

    def _has_protected_content(self, request: GenerateRequest, text: str) -> bool:
        values = self._protected_values(request, text)
        return any(values.values()) or bool(_NEGATION.search(text) or _CONDITION.search(text) or _TIMING.search(text))

    @staticmethod
    def _recipient_actions(text: str) -> set[str]:
        """Extract bounded action meanings without treating a payment object as payment action."""
        actions: set[str] = set()
        remaining = _THAI_PAYMENT_STATUS_CONFIRMATION.sub(" ", text)
        if _THAI_PAYMENT_STATUS_CONFIRMATION.search(text):
            actions.add("thai_confirm_payment_status")
        actions.update(item.casefold() for item in _ACTION.findall(remaining))
        return actions

    @staticmethod
    def _normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(value.split())

    def _reject(self, category: str, component: str) -> None:
        self._last_protected_component = component
        raise InvalidModelResponseError(category)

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

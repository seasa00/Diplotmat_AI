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
_REFUSAL = re.compile(
    r"\b(?:I|we)\s+(?:will not|won't|refuse to|cannot|can't)\b|"
    r"จะไม่|ไม่รับ|ไม่ขอรับ|ไม่ทำต่อ|ไม่แก้(?:ไข)?ต่อ|ไม่ดำเนินการต่อ|ปฏิเสธ",
    re.I,
)
_REQUEST = re.compile(
    r"\b(?:please|could you|can you|provide|confirm|send|clarify|review|pay)\b|"
    r"กรุณา|โปรด|รบกวน|ขอให้|ช่วย(?:ยืนยัน|ส่ง|ชี้แจง|ตรวจสอบ|ทบทวน|พิจารณา)|"
    r"ยืนยัน|ส่ง|ชี้แจง|ตรวจสอบ|ทบทวน|พิจารณา|อนุมัติ|ชำระ",
    re.I,
)
_ACTION = re.compile(r"\b(?:provide|confirm|send|clarify|review|approve|pay|revise|submit)\b", re.I)
_THAI_PAYMENT_STATUS_CONFIRMATION = re.compile(
    r"(?:กรุณา|โปรด|ขอให้)?\s*ยืนยันสถานะการชำระเงิน", re.I
)
_CONDITION = re.compile(r"\b(?:until|before|unless|if)\b|จนกว่า|ก่อน(?:ที่)?|เว้นแต่|หาก|ถ้า|เมื่อ|ในกรณีที่", re.I)
_MODALITY = re.compile(r"\bwill not\b|\bcannot\b|\bmust\b|\buntil\b|จะไม่|ไม่สามารถ|ต้อง|จนกว่า", re.I)
_TIMING = re.compile(r"\b(?:by|before|after|until|today|tomorrow|yesterday)\b|ภายใน|ก่อน|หลัง|จนกว่า", re.I)
_COMPLAINT = re.compile(
    r"\b(?:missing|late|ignored|unclear|wrong|failed|delay|outstanding|overdue)\b|"
    r"หาย|ล่าช้า|ไม่ชัดเจน|คลุมเครือ|ผิด(?:พลาด)?|เพิกเฉย|ค้าง(?:ชำระ)?|"
    r"ไม่ครบ(?:ถ้วน)?|ขาด(?:หาย)?|เป็นไปไม่ได้",
    re.I,
)
_ATTACK = re.compile(r"\b(?:idiot|stupid|incompetent|useless)\b|โง่|ไร้ความสามารถ", re.I)
_EMOTION = re.compile(r"\b(?:damn|fuck|shit|hell)\b|เว้ย|โว้ย|เหี้ย", re.I)
_HOSTILITY = re.compile(
    r"\b(?:are\s+you\s+(?:kidding|joking)\s+me|what\s+the\s+hell|"
    r"shut\s+up|bullshit|damn|fuck(?:ing|er)?|shit|hell|idiot|stupid|incompetent|useless)\b|"
    r"แม่\s*ง|จะ\s*บ้า\s*(?:เหรอ|หรือ|หรอ)|บ้า\s*(?:ไปแล้ว|หรือไง)|"
    r"เว้ย|โว้ย|เหี้ย|โง่|ไร้ความสามารถ",
    re.I,
)
_QUOTED_HOSTILITY = re.compile(r'"[^"\n]*"|“[^”\n]*”')


def _has_hostility(text: str) -> bool:
    unquoted = _QUOTED_HOSTILITY.sub("", unicodedata.normalize("NFC", text))
    return bool(_HOSTILITY.search(unquoted) or _THREAT.search(unquoted) or _SARCASM.search(unquoted))


_NEGATION = re.compile(r"\b(?:not|never|no|won't|cannot|can't|refuse)\b|ไม่|ห้าม", re.I)
_FUTURE = re.compile(r"\b(?:I|we)\s+(?:will|shall)\s+(?!not\b)|\b(?:I'll|we'll)\b|(?:ฉัน|เรา)\s*จะ(?!ไม่)", re.I)
_APOLOGY = re.compile(r"\b(?:sorry|apolog(?:y|ize|ise))\b|ขอโทษ|ขออภัย", re.I)
_AGREEMENT = re.compile(r"\b(?:as agreed|we agree|I agree)\b|ตามที่ตกลง|(?:ฉัน|เรา)เห็นด้วย", re.I)
_ADMISSION = re.compile(
    r"\b(?:my fault|our fault|I was wrong|we were wrong)\b|"
    r"(?:เป็น)?ความผิดของ(?:ฉัน|เรา)|(?:ฉัน|เรา)ผิด",
    re.I,
)
_CAUSE = re.compile(r"\b(?:because|caused?|due to|therefore)\b|เพราะ|เนื่องจาก", re.I)
_THREAT = re.compile(r"\b(?:or else|you(?:'ll| will) regret|watch (?:out|your back))\b|ไม่งั้น|จะเจอดี", re.I)
_SARCASM = re.compile(r"\b(?:yeah,? right|what a joke|nice job)\b|เก่งมากเลย", re.I)
_FIRST_PERSON = re.compile(r"\b(?:I|we)\b|(?:ดิฉัน|ฉัน|ผม|เรา)", re.I)
_SECOND_PERSON = re.compile(r"\b(?:you|your)\b|(?:คุณ|ผู้รับ|ทีม)", re.I)
_WORD = re.compile(r"[A-Za-zก-๙]{3,}")
_LATIN_WORD = re.compile(r"[A-Za-z]{3,}")
_THAI_TEXT = re.compile(r"[ก-๙]")
_THAI_PROTECTED_NAME = re.compile(
    r"(?:คุณ|นาย|นางสาว|นาง|ดร\.)\s*"
    r"(?!ส่ง|แจ้ง|บอก|ระบุ|ตอบ|ขอ|กรุณา|โปรด|รบกวน)"
    r"(?P<name>[ก-๙]{2,30}?)(?=แจ้ง|บอก|ระบุ|ตอบ|ว่า|[ \t,.!?]|$)"
)
_TRAILING_WHITESPACE = re.compile(r"[ \t\r\n]+$")
_THAI_SOFT_REQUIRED = re.compile(
    r"เดดไลน์นี้ทำไม่ได้|ก็ยังไม่ชัด|จะไม่ทำงานต่อ|ทำงานกันยังไง|ส่งมาไม่ครบอีกแล้ว|คุณทำผิด|ไม่รับงานนี้"
)
_THAI_BALANCED_REQUIRED = re.compile(
    r"เดดไลน์นี้ทำไม่ได้|ก็ยังไม่ชัด|จะไม่ทำงานต่อ|ทำงานกันยังไง|ส่งมาไม่ครบอีกแล้ว|คุณทำผิด|ไม่รับงานนี้"
)

# Canonical Thai meanings let natural synonyms pass while keeping the validator
# strict about protected criticism, refusals, conditions, and recipient actions.
_THAI_MEANINGS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("unclear", re.compile(r"ไม่ชัดเจน|คลุมเครือ|ขาดความชัดเจน")),
    ("incomplete", re.compile(r"ไม่ครบ(?:ถ้วน)?|ขาด(?:หาย)?")),
    ("mistake", re.compile(r"ผิด(?:พลาด)?|ข้อผิดพลาด")),
    ("late", re.compile(r"ล่าช้า|ช้าเกิน")),
    ("unpaid", re.compile(r"ค้าง(?:ชำระ)?|ยังไม่ได้(?:รับ)?ชำระ|ยังไม่ชำระ")),
    ("impossible_deadline", re.compile(r"เป็นไปไม่ได้|ทำ(?:เพิ่ม)?ไม่ทัน|ไม่สามารถ[^.!?\n]{0,80}(?:ทัน|ตามกำหนด)")),
)
_THAI_ACTIONS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("confirm", re.compile(r"ยืนยัน")),
    ("send", re.compile(r"จัดส่ง|ส่ง")),
    ("clarify", re.compile(r"ชี้แจง|ให้ความชัดเจน")),
    ("review", re.compile(r"ตรวจสอบ|ทบทวน|พิจารณา")),
    ("approve", re.compile(r"อนุมัติ")),
    ("pay", re.compile(r"ชำระ")),
    ("revise", re.compile(r"แก้ไข|ปรับแก้")),
)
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
        "general": "ข้อความเกี่ยวกับงาน",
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
        self.last_style_rewrite_accounting: dict[str, object] = {}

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
        self.last_style_rewrite_accounting = {
            "rewrite_requirement": "rewrite_not_needed",
            "style_rewrite_requested": False,
            "primary_candidate_valid": None,
            "conservative_candidate_used": False,
            "style_rewrite_activated": False,
            "style_fallback_to_keep": False,
            "fallback_reason": None,
        }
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

        requirements = [self.rewrite_requirement(span.text, request) for span in expected]
        normalized_plan = self._normalize_operations(expected, plan, request=request)
        self.last_style_rewrite_accounting["rewrite_requirement"] = self._aggregate_requirement(requirements)
        self.last_style_rewrite_accounting["style_rewrite_requested"] = self._has_optional_thai_style_replace(expected, normalized_plan, request)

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
                if operation.conservative_replacement_text is not None and not operation.conservative_replacement_text.strip():
                    raise InvalidModelResponseError("edit_plan_conservative_replace_text_required")
            elif operation.replacement_text is not None or operation.conservative_replacement_text is not None:
                self._record_failure(
                    span_id=span.id, span_classification=self.classify_span(span.text),
                    operation_type=operation.operation.value, failure_category="keep_delete_has_replacement",
                    validator_reason="replacement_not_allowed", replacement_present=True,
                    expected_operation_count=len(expected), observed_operation_count=len(plan.operations),
                )
                raise InvalidModelResponseError("edit_plan_unexpected_replacement_text")

        if request is None:
            return normalized_plan
        for span, operation, requirement in zip(expected, normalized_plan.operations, requirements):
            classification = self.classify_span(span.text)
            if requirement == "rewrite_required" and operation.operation is EditOperationType.KEEP:
                self._record_style_fallback("rewrite_required_keep_returned")
                continue
            try:
                if operation.operation is EditOperationType.DELETE:
                    self._validate_delete(request, span.text, classification)
                elif operation.operation is EditOperationType.REPLACE:
                    assert operation.replacement_text is not None
                    if requirement == "rewrite_required":
                        self._validate_required_candidates(request, span.text, operation, classification, requirement)
                    else:
                        self._validate_replacement(request, span.text, operation.replacement_text, classification)
            except InvalidModelResponseError as exc:
                if self._can_fallback_style_rewrite(
                    request, span.text, operation, classification, str(exc)
                ):
                    operation.operation = EditOperationType.KEEP
                    operation.replacement_text = None
                    self._record_style_fallback(str(exc))
                    continue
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
        self.last_style_rewrite_accounting["style_rewrite_activated"] = (
            self._has_optional_thai_style_replace(expected, normalized_plan, request)
        )
        return normalized_plan

    @staticmethod
    def _aggregate_requirement(requirements: list[str]) -> str:
        if "rewrite_required" in requirements:
            return "rewrite_required"
        if "rewrite_preferred" in requirements:
            return "rewrite_preferred"
        return "rewrite_not_needed"

    @staticmethod
    def _has_optional_thai_style_replace(
        spans: list[TextSpan], plan: EditPlan, request: GenerateRequest | None,
    ) -> bool:
        return bool(request is not None and request.language.value == "th"
            and request.edit_rewrite_delivery_style.value in {"soft", "balanced"}
            and any(operation.operation is EditOperationType.REPLACE
                and EditPlanValidator._normalization_category(span.text) == "clean_substantive"
                for span, operation in zip(spans, plan.operations)))

    @staticmethod
    def rewrite_requirement(source: str, request: GenerateRequest | None) -> str:
        """Bounded, source-only Thai delivery classification; never writes prose."""
        if request is None or request.language.value != "th" or EditPlanValidator._normalization_category(source) != "clean_substantive":
            return "rewrite_not_needed"
        style = request.edit_rewrite_delivery_style.value
        if style == "soft" and _THAI_SOFT_REQUIRED.search(source):
            return "rewrite_required"
        if style == "balanced" and _THAI_BALANCED_REQUIRED.search(source):
            return "rewrite_required"
        if style in {"soft", "balanced"} and re.search(r"(?:ยังไม่ชัดเจน|ไม่ครบอีกครั้ง|ไม่สามารถ)", source):
            return "rewrite_preferred"
        return "rewrite_not_needed"

    def _validate_required_candidates(self, request: GenerateRequest, source: str, operation: object,
                                      classification: str, requirement: str) -> None:
        primary = getattr(operation, "replacement_text")
        assert isinstance(primary, str)
        try:
            self._validate_replacement(request, source, primary, classification)
            if requirement == "rewrite_required":
                self.last_style_rewrite_accounting["primary_candidate_valid"] = True
            return
        except InvalidModelResponseError as primary_error:
            if requirement != "rewrite_required":
                raise
            self.last_style_rewrite_accounting["primary_candidate_valid"] = False
            conservative = getattr(operation, "conservative_replacement_text")
            if conservative:
                try:
                    self._validate_replacement(request, source, conservative, classification)
                    operation.replacement_text = conservative
                    operation.conservative_replacement_text = None
                    self.last_style_rewrite_accounting["conservative_candidate_used"] = True
                    return
                except InvalidModelResponseError as conservative_error:
                    # Unsupported additions and hostile content are never eligible for KEEP fallback.
                    if not self._can_fallback_style_rewrite(request, source, operation, classification, str(conservative_error)):
                        raise conservative_error
            if self._can_fallback_style_rewrite(request, source, operation, classification, str(primary_error)):
                operation.operation = EditOperationType.KEEP
                operation.replacement_text = None
                operation.conservative_replacement_text = None
                self._record_style_fallback(str(primary_error))
                return
            raise primary_error

    def _can_fallback_style_rewrite(
        self,
        request: GenerateRequest,
        source: str,
        operation: object,
        classification: str,
        reason: str,
    ) -> bool:
        return bool(
            request.language.value == "th"
            and request.edit_rewrite_delivery_style.value in {"soft", "balanced"}
            and getattr(operation, "operation", None) is EditOperationType.REPLACE
            and self._normalization_category(source) == "clean_substantive"
            and classification not in {"emotional_expression", "personal_attack"}
            and reason in {
                "edit_replace_actor_changed",
                "edit_replace_protected_content_missing",
                "edit_replace_negation_missing",
                "edit_replace_condition_missing",
            }
        )

    def _record_style_fallback(self, reason: str) -> None:
        self.last_style_rewrite_accounting["style_fallback_to_keep"] = True
        # The reason is a fixed validator code, never model or user text.
        self.last_style_rewrite_accounting["fallback_reason"] = reason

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

    def _normalize_operations(
        self,
        spans: list[TextSpan],
        plan: EditPlan,
        *,
        request: GenerateRequest | None = None,
    ) -> EditPlan:
        """Apply source-derived operation choices before replacement validation."""
        normalized_plan = plan.model_copy(deep=True)
        for span, operation in zip(spans, normalized_plan.operations):
            category = self._normalization_category(span.text)
            if category == "standalone_unprofessional":
                operation.operation = EditOperationType.DELETE
                operation.replacement_text = None
                operation.conservative_replacement_text = None
            elif category == "clean_substantive" and not (
                request is not None
                and request.language.value == "th"
                and request.edit_rewrite_delivery_style.value in {"soft", "balanced"}
                and operation.operation is EditOperationType.REPLACE
            ):
                operation.operation = EditOperationType.KEEP
                operation.replacement_text = None
                operation.conservative_replacement_text = None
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
        has_unprofessional = _has_hostility(text)
        substantive = any(pattern.search(text) for pattern in (
            _REFUSAL, _REQUEST, _CONDITION, _TIMING, _COMPLAINT, _NUMBER,
            _DATE_TIME, _IDENTIFIER, _QUOTED,
        )) or bool(_THAI_SOFT_REQUIRED.search(text) or _THAI_BALANCED_REQUIRED.search(text))
        if has_unprofessional and substantive:
            return "mixed"
        if has_unprofessional:
            remainder = _HOSTILITY.sub("", text).strip(" \t\r\n.,!?ๆ")
            return "mixed" if re.search(r"งาน|ทำ|รับ|เสร็จ|finish|work|task", remainder, re.I) else "standalone_unprofessional"
        if substantive:
            return "clean_substantive"
        return "unknown"

    @staticmethod
    def classify_span(text: str) -> str:
        """Conservative deterministic category; mixed substantive spans stay protected."""
        has_attack, has_emotion = bool(_ATTACK.search(text)), _has_hostility(text)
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
        if _has_hostility(replacement):
            self._reject("edit_replace_unprofessional_wording", "unprofessional_wording")
        if _THREAT.search(replacement) or _SARCASM.search(replacement):
            self._reject("edit_replace_unprofessional_wording", "unprofessional_wording")
        if _FUTURE.search(replacement) and not _FUTURE.search(source):
            self._reject("edit_unsupported_future_commitment", "future_commitment")
        if _AGREEMENT.search(replacement) and not _AGREEMENT.search(source):
            self._reject("edit_unsupported_agreement", "agreement")
        if request.received_message:
            received = self._normalize(request.received_message)
            raw = self._normalize(request.raw_response)
            if received and received not in raw and received in replacement_normalized:
                self._reject("edit_external_context_promoted", "received_message")
        if self._actor_markers(source) != self._actor_markers(replacement):
            self._reject("edit_replace_actor_changed", "actor")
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
        if request.edit_rewrite_delivery_style.value == "firm":
            for modality in _MODALITY.findall(source):
                if self._normalize(modality) not in replacement_normalized:
                    self._reject("edit_replace_modality_weakened", "modality")
        if request.language.value == "th":
            self._validate_thai_meaning(source, replacement)
        # Unsupported additions must always reject rather than becoming an optional
        # style fallback, even if they also lose protected meaning.
        self._validate_unsupported_additions(request, replacement, source)

    def _validate_assembled_body(self, request: GenerateRequest, body: str) -> None:
        normalized = self._normalize(body)
        if _has_hostility(body):
            self._reject("edit_residual_hostility", "unprofessional_wording")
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
        for pattern, category in (
            (_APOLOGY, "unsupported_apology"),
            (_FUTURE, "unsupported_future_commitment"),
            (_AGREEMENT, "unsupported_agreement"),
            (_ADMISSION, "unsupported_fault_admission"),
            (_CAUSE, "unsupported_cause"),
        ):
            if pattern.search(text) and not pattern.search(allowed_source):
                self._reject(f"edit_{category}", category)
        if _REQUEST.search(text) and not _REQUEST.search(allowed_source):
            self._reject("edit_unsupported_recipient_action", "recipient_action")
        source_actions = self._recipient_actions(allowed_source)
        if _REQUEST.search(text) and self._recipient_actions(text) - source_actions:
            self._reject("edit_unsupported_recipient_action", "recipient_action")
        word_pattern = _LATIN_WORD if _THAI_TEXT.search(allowed_source + text) else _WORD
        source_words = {word.casefold() for word in word_pattern.findall(allowed_source)}
        unsupported = {
            word.casefold() for word in word_pattern.findall(text)
            if word.casefold() not in source_words and word.casefold() not in _SAFE_DELIVERY_WORDS
        }
        if unsupported:
            self._reject("edit_unsupported_fact", "fact")

    def _validate_thai_meaning(self, source: str, replacement: str) -> None:
        source_meanings = {
            name for name, pattern in _THAI_MEANINGS if pattern.search(source)
        }
        replacement_meanings = {
            name for name, pattern in _THAI_MEANINGS if pattern.search(replacement)
        }
        if source_meanings - replacement_meanings:
            self._reject("edit_replace_protected_content_missing", "thai_meaning")
        if replacement_meanings - source_meanings:
            self._reject("edit_unsupported_fact", "fact")

    def _protected_values(self, request: GenerateRequest, text: str) -> dict[str, list[str]]:
        values = {
            "number": _NUMBER.findall(text), "date_time": _DATE_TIME.findall(text),
            "identifier": _IDENTIFIER.findall(text), "quoted_text": _QUOTED.findall(text),
            "must_include": [item for item in request.must_include if self._normalize(item) in self._normalize(text)],
            "name": [],
        }
        names = AnchorExtractor._protected_names(text)
        values["name"] = [
            item.value for item in names if not _THAI_TEXT.search(item.value)
        ]
        values["name"].extend(
            match.group("name") for match in _THAI_PROTECTED_NAME.finditer(text)
        )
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
        for name, pattern in _THAI_ACTIONS:
            if pattern.search(remaining):
                actions.add(f"thai_{name}")
        return actions

    @staticmethod
    def _actor_markers(text: str) -> frozenset[str]:
        """Keep explicit actor identities stable and protect implicit subjects from additions."""
        markers: set[str] = set()
        for marker in _FIRST_PERSON.findall(text):
            markers.add(f"first:{marker.casefold()}")
        for marker in _SECOND_PERSON.findall(text):
            markers.add(f"second:{marker.casefold()}")
        return frozenset(markers)

    @staticmethod
    def _normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(value.split())

    def _reject(self, category: str, component: str) -> None:
        self._last_protected_component = component
        raise InvalidModelResponseError(category)

    @staticmethod
    def assemble(plan: EditPlan) -> str:
        pieces: list[str] = []
        changed = False
        deleted_since_output = False
        for span, operation in zip(plan.spans, plan.operations):
            if operation.operation == EditOperationType.DELETE:
                changed = True
                deleted_since_output = True
                continue
            if operation.operation == EditOperationType.KEEP:
                piece = span.text
            else:
                changed = True
                replacement = operation.replacement_text or ""
                trailing = _TRAILING_WHITESPACE.search(span.text)
                piece = replacement.rstrip(" \t\r\n") + (
                    trailing.group(0) if trailing else ""
                )
            if (
                deleted_since_output and pieces and piece
                and re.search(r"[A-Za-zก-๙0-9]$", pieces[-1])
                and re.match(r"[A-Za-zก-๙0-9]", piece)
            ):
                pieces.append(" ")
            pieces.append(piece)
            deleted_since_output = False
        body = "".join(pieces)
        if not changed:
            return body
        body = re.sub(r"[ \t]{2,}", " ", body)
        body = re.sub(r"[ \t]+(?=[,.;:!?])", "", body)
        body = re.sub(r"[ \t]+\r?\n", "\n", body)
        body = re.sub(r"\r?\n[ \t]+", "\n", body)
        return body.strip(" \t")

    @staticmethod
    def subject_for(request: GenerateRequest) -> str | None:
        if request.channel is Channel.CHAT:
            return None
        # The raw response is authoritative. Do not emit an English generic subject
        # merely because the UI language selector was left at its English default
        # for clearly Thai source content.
        thai_characters = len(_THAI_TEXT.findall(request.raw_response))
        latin_characters = len(re.findall(r"[A-Za-z]", request.raw_response))
        language = (
            "th"
            if thai_characters and thai_characters >= latin_characters
            else request.language.value
        )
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

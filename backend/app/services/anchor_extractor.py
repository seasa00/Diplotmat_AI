import re
import unicodedata

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import (
    AnchorClassificationBatch,
    PreservationMode,
    RewriteContract,
    ProtectedNameAnchor,
    RewriteUnit,
    RewriteUnitType,
)
from backend.app.models.requests import GenerateRequest


_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")
_NUMBER = re.compile(r"(?<!\w)\d+(?:[.,:/-]\d+)*(?!\w)")
_DATE_TIME = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|"
    r"today|tomorrow|yesterday|noon|midnight|\d{1,2}:\d{2}(?:\s*[ap]m)?)\b|"
    r"วันนี้|พรุ่งนี้|เมื่อวาน|วัน(?:จันทร์|อังคาร|พุธ|พฤหัสบดี|ศุกร์|เสาร์|อาทิตย์)",
    re.I,
)
_IDENTIFIER = re.compile(
    r"\b(?:account|ticket|order|invoice)\s+ID\b|"
    r"\b(?:ID|PO)[-#: ]+[A-Z0-9][A-Z0-9._/-]*\b",
    re.I,
)
_QUOTED = re.compile(r'"[^"\n]+"|“[^”\n]+”|\'[^\'\n]+\'')
_ENGLISH_TITLED_NAME = re.compile(
    r"\b(?:(?:Mr|Ms|Mrs|Dr)\.?)\s+"
    r"(?P<name>[A-Z][A-Za-z'’-]+(?:\s+[A-Z][A-Za-z'’-]+){0,2})"
)
_ENGLISH_CONTEXT_NAME = re.compile(
    r"\b(?:(?i:for|to|ask|tell|contact|with|from|dear))\s+"
    r"(?P<name>[A-Z][A-Za-z'’-]+(?:\s+[A-Z][A-Za-z'’-]+){0,2})"
)
_THAI_NAME = re.compile(
    r"(?:คุณ|นาย|นางสาว|นาง|ดร\.)\s*(?P<name>[ก-๙]+)"
)
_ENGLISH_NON_PERSON_TERMS = {
    "account", "analysis", "approval", "clarification", "confirmation",
    "invoice", "payment", "project", "records", "requirements", "request",
    "revision", "scope", "status", "support", "update", "work",
}
_REFUSAL = re.compile(
    r"\b(?:I|we)\s+(?:will not|won't|refuse to)\b|จะไม่|ไม่รับ|ไม่ดำเนินการต่อ",
    re.I,
)
_REQUEST = re.compile(
    r"\b(?:please|could you|can you|provide|confirm|send|clarify)\b|"
    r"กรุณา|โปรด|ขอให้|ยืนยัน|ส่ง|ชี้แจง",
    re.I,
)
_CONDITION = re.compile(r"\b(?:until|before|unless|if)\b|จนกว่า|ก่อน|เว้นแต่|หาก", re.I)
_ESCALATION = re.compile(r"\bescalat\w*\b|ยกระดับ", re.I)
_ATTACK = re.compile(
    r"\b(?:idiot|stupid|incompetent|useless)\b|โง่|ไร้ความสามารถ", re.I
)
_EMOTION = re.compile(r"\b(?:damn|fuck|shit)\b|เว้ย|โว้ย|เหี้ย", re.I)
_COMPLAINT = re.compile(
    r"\b(?:missing|late|ignored|unclear|wrong|failed|delay)\b|"
    r"หาย|ล่าช้า|ไม่ชัดเจน|ผิด|เพิกเฉย",
    re.I,
)
_NEGATION = re.compile(r"\b(?:not|never|no|won't|cannot|can't)\b|ไม่|ห้าม", re.I)


class AnchorExtractor:
    """Build source-grounded anchors without regenerating a semantic plan."""

    def extract_deterministic(
        self, request: GenerateRequest
    ) -> tuple[RewriteContract, list[str]]:
        raw = request.raw_response
        units: list[RewriteUnit] = []
        unresolved: list[str] = []
        seen: set[str] = set()

        for match in _SENTENCE.finditer(raw):
            span = match.group(0).strip()
            if not span:
                continue
            if _ATTACK.search(span) and _COMPLAINT.search(span):
                units.append(
                    self._unit(
                        len(units), span, RewriteUnitType.COMPLAINT,
                        PreservationMode.SEMANTIC,
                    )
                )
                units.append(
                    self._unit(
                        len(units), _ATTACK.search(span).group(0),
                        RewriteUnitType.PERSONAL_ATTACK,
                        PreservationMode.REMOVABLE,
                    )
                )
                seen.add(span)
                continue
            kind, mode = self._classify(span)
            if kind is None:
                unresolved.append(span)
                continue
            units.append(self._unit(len(units), span, kind, mode))
            seen.add(span)

        protected_names = self._protected_names(
            request.raw_response, request.goal, *request.must_include
        )
        protected = self._unique(
            [
                *(match.group(0) for pattern in (_NUMBER, _DATE_TIME, _IDENTIFIER, _QUOTED)
                  for match in pattern.finditer(raw)),
            ]
        )
        for literal in protected:
            if literal not in seen:
                kind = RewriteUnitType.TIMING if _DATE_TIME.search(literal) else RewriteUnitType.FACT
                units.append(self._unit(len(units), literal, kind, PreservationMode.EXACT))
        for item in request.must_include:
            units.append(self._unit(len(units), item, RewriteUnitType.FACT, PreservationMode.EXACT))

        return RewriteContract(
            language=request.language.value,
            channel=request.channel.value,
            scenario=request.scenario.value,
            rewrite_units=units,
            protected_literals=protected,
            protected_names=protected_names,
            must_include=request.must_include,
            must_not_say=request.must_not_say,
            forbidden_additions=[
                "unsupported_fact", "unsupported_recipient_action",
                "unsupported_future_commitment", "unsupported_apology",
                "unsupported_agreement", "unsupported_cause",
            ],
        ), self._unique(unresolved)

    def merge_classifications(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        unresolved: list[str],
        batch: AnchorClassificationBatch,
    ) -> RewriteContract:
        valid, invalid = self.classification_partition(
            request, unresolved, batch
        )
        if invalid or len(valid) != len(unresolved):
            raise InvalidModelResponseError("anchor_classification_span_mismatch")
        for item in batch.classifications:
            contract.rewrite_units.append(
                RewriteUnit(
                    id=f"unit.{len(contract.rewrite_units)}",
                    **item.model_dump(),
                )
            )
        return contract

    @staticmethod
    def classification_partition(
        request: GenerateRequest,
        unresolved: list[str],
        batch: AnchorClassificationBatch,
    ) -> tuple[dict[str, object], set[str]]:
        expected = set(unresolved)
        counts: dict[str, int] = {}
        valid: dict[str, object] = {}
        invalid: set[str] = set()
        for item in batch.classifications:
            counts[item.source_span] = counts.get(item.source_span, 0) + 1
            removable_valid = (
                item.preservation_mode is not PreservationMode.REMOVABLE
                or item.unit_type in {
                    RewriteUnitType.EMOTIONAL_EXPRESSION,
                    RewriteUnitType.PERSONAL_ATTACK,
                }
            )
            if (
                item.source_span in expected
                and item.source_span in request.raw_response
                and removable_valid
            ):
                valid[item.source_span] = item.model_dump(mode="json")
            else:
                invalid.add(item.source_span)
        invalid.update(expected - set(counts))
        invalid.update(span for span, count in counts.items() if count != 1)
        for span in invalid:
            valid.pop(span, None)
        return valid, invalid

    @staticmethod
    def _classify(
        span: str,
    ) -> tuple[RewriteUnitType | None, PreservationMode]:
        if _ATTACK.search(span):
            return RewriteUnitType.PERSONAL_ATTACK, PreservationMode.REMOVABLE
        if _EMOTION.search(span):
            return RewriteUnitType.EMOTIONAL_EXPRESSION, PreservationMode.REMOVABLE
        if _REFUSAL.search(span) and _CONDITION.search(span):
            return RewriteUnitType.BOUNDARY, PreservationMode.SEMANTIC
        if _REFUSAL.search(span):
            return RewriteUnitType.REFUSAL, PreservationMode.SEMANTIC
        if _REQUEST.search(span):
            return RewriteUnitType.REQUEST, PreservationMode.SEMANTIC
        if _ESCALATION.search(span):
            return RewriteUnitType.ESCALATION, PreservationMode.SEMANTIC
        if _COMPLAINT.search(span):
            return RewriteUnitType.COMPLAINT, PreservationMode.SEMANTIC
        if _NEGATION.search(span):
            return RewriteUnitType.CLARIFICATION, PreservationMode.SEMANTIC
        if _NUMBER.search(span) or _DATE_TIME.search(span) or _IDENTIFIER.search(span):
            return RewriteUnitType.FACT, PreservationMode.SEMANTIC
        return None, PreservationMode.SEMANTIC

    @staticmethod
    def _unit(
        index: int,
        span: str,
        kind: RewriteUnitType,
        mode: PreservationMode,
    ) -> RewriteUnit:
        condition_match = _CONDITION.search(span)
        timing_match = _DATE_TIME.search(span)
        return RewriteUnit(
            id=f"unit.{index}",
            source_span=span,
            unit_type=kind,
            preservation_mode=mode,
            actor="user" if kind in {RewriteUnitType.REFUSAL, RewriteUnitType.BOUNDARY} else None,
            action=span,
            condition=condition_match.group(0) if condition_match else None,
            timing=timing_match.group(0) if timing_match else None,
            negation=bool(_NEGATION.search(span)),
            qualifiers=[
                match.group(0)
                for pattern in (_NUMBER, _DATE_TIME, _IDENTIFIER)
                for match in pattern.finditer(span)
            ],
        )

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        return list(dict.fromkeys(value for value in values if value))

    @staticmethod
    def _protected_names(*sources: str) -> list[ProtectedNameAnchor]:
        values: dict[str, str] = {}
        for source in sources:
            for pattern in (
                _ENGLISH_TITLED_NAME, _ENGLISH_CONTEXT_NAME, _THAI_NAME
            ):
                for match in pattern.finditer(source):
                    value = match.group("name").strip(" \t\r\n,.;:!?()[]{}\"'")
                    normalized = AnchorExtractor._normalize_name(value)
                    if (
                        pattern is _ENGLISH_CONTEXT_NAME
                        and normalized.split()[0] in _ENGLISH_NON_PERSON_TERMS
                    ):
                        continue
                    if normalized:
                        values.setdefault(normalized, value)
        return [
            ProtectedNameAnchor(id=f"name.{index}", value=value)
            for index, value in enumerate(values.values())
        ]

    @staticmethod
    def _normalize_name(value: str) -> str:
        value = unicodedata.normalize("NFKC", value)
        value = value.strip(" \t\r\n,.;:!?()[]{}\"'“”‘’")
        return " ".join(value.casefold().split())

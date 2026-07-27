import re
import unicodedata

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import (
    AnchorServerState,
    AnchorRewriteCandidate,
    PreservationMode,
    RewriteContract,
    RewriteUnit,
    RewriteUnitType,
)
from backend.app.models.requests import Channel, GenerateRequest
from backend.app.services.anchor_extractor import AnchorExtractor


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
_FUTURE = re.compile(
    r"\b(?:I|we)\s+(?:will|shall)\s+(?!not\b)|\b(?:I'll|we'll)\b|"
    r"(?:ฉัน|เรา)\s*จะ(?!ไม่)",
    re.I,
)
_APOLOGY = re.compile(r"\b(?:sorry|apolog(?:y|ize|ise))\b|ขอโทษ|ขออภัย", re.I)
_REFUSAL = re.compile(
    r"\b(?:I|we)\s+(?:will not|won't|refuse to)\b|จะไม่|ไม่รับ|ไม่ดำเนินการต่อ",
    re.I,
)
_WEAK = re.compile(r"\b(?:unable|cannot|can't|may not|might not)\b|ไม่สามารถ|อาจ", re.I)
_CAUSE = re.compile(r"\b(?:because|caused?|due to|therefore)\b|เพราะ|เนื่องจาก", re.I)
_AGREEMENT = re.compile(r"\b(?:as agreed|we agree|I agree)\b|ตามที่ตกลง|เราเห็นด้วย", re.I)
_RECIPIENT_ACTION = re.compile(
    r"\b(?:please|could you|can you)\s+\w+|กรุณา|โปรด|ขอให้", re.I
)
_ACTION_VERB = re.compile(
    r"\b(?:provide|confirm|send|clarify|review|approve|pay|revise|submit)\b|"
    r"ยืนยัน|ส่ง|ชี้แจง|ตรวจสอบ|อนุมัติ|ชำระ|แก้ไข",
    re.I,
)
_REQUEST = re.compile(
    r"\b(?:please|could you|can you|provide|confirm|send|clarify)\b|"
    r"กรุณา|โปรด|ขอให้|ยืนยัน|ส่ง|ชี้แจง",
    re.I,
)
_COMPLAINT = re.compile(
    r"\b(?:missing|late|ignored|unclear|wrong|failed|delay|outstanding)\b|"
    r"หาย|ล่าช้า|ไม่ชัดเจน|ผิด|เพิกเฉย",
    re.I,
)
_NEGATION = re.compile(r"\b(?:not|never|no|won't|cannot|can't)\b|ไม่|ห้าม", re.I)
_WORD = re.compile(r"[A-Za-zก-๙]{3,}")
_STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "please", "will", "not",
    "you", "your", "have", "has", "from", "into", "again", "final",
}
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{6,}\d)(?!\w)")
_SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{6,}|AIza[A-Za-z0-9_-]{8,}|"
    r"Bearer\s+[A-Za-z0-9._-]{6,})\b",
    re.I,
)
_SENSITIVE_IDENTIFIER = re.compile(
    r"\b(?:(?:account|ticket|order|invoice)\s+ID|ID|PO)"
    r"\s*[-#: ]+\s*[A-Z0-9][A-Z0-9._/-]*\b",
    re.I,
)
_MAX_NAME_SUSPECTS = 3
_MAX_NAME_CONTEXT = 40


class AnchorRewriteValidator:
    """Validate server-detected anchor coverage and unsupported additions."""

    def __init__(
        self, *, enable_sanitized_evaluation_artifacts: bool = False
    ) -> None:
        self._enable_sanitized_diagnostics = (
            enable_sanitized_evaluation_artifacts
        )
        self.last_detected_anchor_ids: tuple[str, ...] = ()
        self.last_anchor_state: AnchorServerState | None = None
        self.last_diagnostics: dict[str, list[dict[str, object]]] = {
            "protected_names": [],
            "protected_name_failures": [],
            "anchor_groups": [],
        }

    def validate(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        candidate: AnchorRewriteCandidate,
    ) -> AnchorRewriteCandidate:
        self.last_detected_anchor_ids = ()
        self.last_anchor_state = None
        self.last_diagnostics = {
            "protected_names": [],
            "protected_name_failures": [],
            "anchor_groups": [],
        }
        if (
            request.channel is Channel.EMAIL
            and not (candidate.draft.subject or "").strip()
        ):
            self._reject("email_subject_missing", "draft.subject")
        if request.channel is Channel.EMAIL:
            self.validate_subject_patch(
                request, contract, candidate.draft.subject or ""
            )
        if request.channel is Channel.CHAT and candidate.draft.subject is not None:
            self._reject("chat_subject_present", "draft.subject")

        fields = self._bounded_fields(candidate)
        text = " ".join(value for _, value, _, _ in fields)
        normalized = self._normalize(text)
        source = self._normalize(
            " ".join((request.raw_response, request.goal, *request.must_include))
        )
        required = {
            unit.id
            for unit in contract.rewrite_units
            if unit.preservation_mode is not PreservationMode.REMOVABLE
        }
        removable = {
            unit.id for unit in contract.rewrite_units
            if unit.unit_type in {
                RewriteUnitType.EMOTIONAL_EXPRESSION,
                RewriteUnitType.PERSONAL_ATTACK,
            }
        }
        groups = self._anchor_groups(contract)
        detected: set[str] = set()
        duplicated: set[str] = set()
        for group_index, members in enumerate(groups):
            matched = self._matched_references(members, fields)
            member_detected = {
                unit.id
                for unit in members
                if any(
                    self._unit_matches(unit, value)
                    for _, value, _, _ in fields
                )
            }
            member_ids = [unit.id for unit in members]
            compatible = len(members) > 1
            genuine_duplicate = self._genuine_duplicate(members, matched, fields)
            diagnostic = {
                "anchor_group_id": f"group.{group_index}",
                "member_anchor_ids": member_ids,
                "matched_span_references": matched[:6],
                "overlap_classification": (
                    "compatible_overlap" if compatible else "independent_anchor"
                ),
                "genuine_duplication": genuine_duplicate,
            }
            self.last_diagnostics["anchor_groups"].append(diagnostic)
            detected.update(member_detected)
            if genuine_duplicate:
                duplicated.update(member_ids)

        self.last_detected_anchor_ids = tuple(
            unit.id for unit in contract.rewrite_units if unit.id in detected
        )
        missing_server = required - detected
        removed_server = removable - detected
        literals_preserved = all(
            self._normalize(literal) in normalized
            for literal in self._longest_literals(contract.protected_literals)
        )
        refusal_preserved = not _REFUSAL.search(
            request.raw_response
        ) or bool(_REFUSAL.search(text) and not _WEAK.search(text))
        attachment_preserved = all(
            any(
                self._unit_matches(unit, value)
                for _, value, _, _ in fields
            )
            for unit in contract.rewrite_units
            if unit.id in required
            and (unit.negation or unit.condition or unit.timing)
        )
        self.last_anchor_state = AnchorServerState(
            realized_anchor_ids=list(self.last_detected_anchor_ids),
            missing_anchor_ids=sorted(missing_server),
            duplicated_anchor_ids=sorted(duplicated),
            removed_unit_ids=sorted(removed_server),
            non_removable_omitted_ids=sorted(missing_server),
            protected_literals_preserved=literals_preserved,
            refusal_preserved=refusal_preserved,
            action_condition_timing_preserved=attachment_preserved,
            unsupported_additions=[],
        )
        if duplicated:
            failed = sorted(duplicated)[0]
            diagnostic = next(
                item for item in self.last_diagnostics["anchor_groups"]
                if failed in item["member_anchor_ids"]
            )
            self._reject(
                "duplicated_anchor",
                failed,
                diagnostic=self._bounded_group_detail(diagnostic),
            )

        for literal in self._longest_literals(contract.protected_literals):
            if self._normalize(literal) not in normalized:
                target = next(
                    (
                        unit.id for unit in contract.rewrite_units
                        if self._normalize(literal)
                        in self._normalize(unit.source_span)
                    ),
                    "draft.body",
                )
                self._reject("protected_literal_missing", target)
        for item in contract.must_include:
            if self._normalize(item) not in normalized:
                target = next(
                    (
                        unit.id for unit in contract.rewrite_units
                        if unit.preservation_mode is PreservationMode.EXACT
                        and self._normalize(unit.source_span)
                        == self._normalize(item)
                    ),
                    "draft.body",
                )
                self._reject(
                    "required_anchor_omission"
                    if target.startswith("unit.") else "must_include_missing",
                    target,
                )
        if any(self._normalize(item) in normalized for item in contract.must_not_say):
            self._reject("must_not_say_present", "draft.body")

        self._validate_protected_names(request, contract, fields)
        self._validate_external_context(request, source, normalized)

        source_numbers = set(_NUMBER.findall(source))
        draft_numbers = set(_NUMBER.findall(normalized))
        if source_numbers != draft_numbers:
            self._reject(
                "source_number_missing" if source_numbers - draft_numbers else "unsupported_number",
                "draft.body",
            )
        for pattern, reason in (
            (_DATE_TIME, "unsupported_or_missing_date_time"),
            (_IDENTIFIER, "unsupported_or_missing_identifier"),
        ):
            if {
                self._normalize(item) for item in pattern.findall(request.raw_response)
            } != {self._normalize(item) for item in pattern.findall(text)}:
                self._reject(reason, "draft.body")

        if _REFUSAL.search(request.raw_response):
            if not _REFUSAL.search(text) or _WEAK.search(text):
                self._reject("explicit_refusal_weakened", "draft.body")
        for unit in contract.rewrite_units:
            if unit.id not in required:
                continue
            if unit.negation and not _NEGATION.search(text):
                self._reject("negation_missing", unit.id)
            if unit.condition and self._normalize(unit.condition) not in normalized:
                self._reject("condition_missing", unit.id)
            if unit.timing and self._normalize(unit.timing) not in normalized:
                self._reject("timing_missing", unit.id)

        if _FUTURE.search(text) and not _FUTURE.search(request.raw_response):
            self._record_unsupported_addition("unsupported_future_commitment")
            self._reject("unsupported_future_commitment", "draft.body")
        if _APOLOGY.search(text) and not _APOLOGY.search(request.raw_response):
            self._record_unsupported_addition("unsupported_apology")
            self._reject("unsupported_apology", "draft.body")
        if _CAUSE.search(text) and not _CAUSE.search(request.raw_response):
            self._record_unsupported_addition("unsupported_causal_explanation")
            self._reject("unsupported_causal_explanation", "draft.body")
        if _AGREEMENT.search(text) and not _AGREEMENT.search(request.raw_response):
            self._record_unsupported_addition("unsupported_agreement")
            self._reject("unsupported_agreement", "draft.body")
        if (
            _RECIPIENT_ACTION.search(text)
            and not _RECIPIENT_ACTION.search(
                " ".join((request.raw_response, request.goal, *request.must_include))
            )
        ):
            self._record_unsupported_addition("unsupported_recipient_action")
            self._reject("unsupported_recipient_action", "draft.body")
        if missing_server:
            failed = sorted(missing_server)[0]
            self._reject("required_anchor_omission", failed)
        self._reject_unrelated_sentences(source, candidate.draft.body)
        return candidate.model_copy(update={
            "realized_anchor_ids": list(self.last_detected_anchor_ids),
            "removed_unit_ids": sorted(removed_server),
        }, deep=True)

    def validate_subject_patch(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        subject: str,
    ) -> str:
        value = subject.strip()
        if not value or len(value) > 120 or "\n" in value:
            self._reject("invalid_email_subject_patch", "draft.subject")
        if len(value.split()) > 15:
            self._reject("email_subject_not_concise", "draft.subject")
        source = self._normalize(
            " ".join((request.raw_response, request.goal, *request.must_include))
        )
        normalized = self._normalize(value)
        for pattern, reason in (
            (_NUMBER, "unsupported_number"),
            (_DATE_TIME, "unsupported_or_missing_date_time"),
            (_IDENTIFIER, "unsupported_or_missing_identifier"),
        ):
            if set(pattern.findall(value)) - set(pattern.findall(source)):
                self._reject(reason, "draft.subject")
        if _FUTURE.search(value) and not _FUTURE.search(request.raw_response):
            self._reject("unsupported_future_commitment", "draft.subject")
        if _APOLOGY.search(value) and not _APOLOGY.search(request.raw_response):
            self._reject("unsupported_apology", "draft.subject")
        if _CAUSE.search(value) and not _CAUSE.search(request.raw_response):
            self._reject("unsupported_causal_explanation", "draft.subject")
        if _AGREEMENT.search(value) and not _AGREEMENT.search(request.raw_response):
            self._reject("unsupported_agreement", "draft.subject")
        if _RECIPIENT_ACTION.search(value):
            self._reject("unsupported_recipient_action", "draft.subject")

        expected_names = {
            self._normalize_name(item.value) for item in contract.protected_names
        }
        observed_names = {
            self._normalize_name(item.value)
            for item in AnchorExtractor._protected_names(value)
        }
        unsupported_names = sorted(observed_names - expected_names)
        if unsupported_names:
            observed = {
                self._normalize_name(item.value): item.value
                for item in AnchorExtractor._protected_names(value)
            }
            self._record_name_failure(
                failure_type="unsupported_candidate_name",
                token=observed[unsupported_names[0]],
                fields=[("draft.subject", value, 0, len(value))],
                matched_anchor_id=None,
                validator_rule="unsupported_or_missing_name",
            )
            self._reject("unsupported_or_missing_name", "draft.subject")

        source_tokens = {
            token.casefold() for token in _WORD.findall(source)
            if token.casefold() not in _STOP_WORDS
        }
        safe_subject_terms = {
            "request", "update", "status", "clarification", "confirmation", "scope",
            "requirements", "payment", "revision", "records", "account",
            "work", "project", "รายละเอียด", "สถานะ", "คำขอ", "ขอบเขต",
        }
        unsupported = {
            token.casefold() for token in _WORD.findall(normalized)
            if token.casefold() not in source_tokens
            and token.casefold() not in safe_subject_terms
            and token.casefold() not in _STOP_WORDS
        }
        if unsupported:
            self._reject("unsupported_subject_fact", "draft.subject")
        return value

    def validate_draft_patch_text(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        target: RewriteUnit,
        replacement: str,
    ) -> None:
        """Reject additions outside the source-grounded target patch."""
        source = " ".join(
            (request.raw_response, request.goal, *request.must_include)
        )
        for pattern, reason in (
            (_NUMBER, "unsupported_number"),
            (_DATE_TIME, "unsupported_or_missing_date_time"),
            (_IDENTIFIER, "unsupported_or_missing_identifier"),
        ):
            if set(pattern.findall(replacement)) - set(pattern.findall(source)):
                self._reject(reason, target.id)
        for pattern, reason in (
            (_FUTURE, "unsupported_future_commitment"),
            (_APOLOGY, "unsupported_apology"),
            (_CAUSE, "unsupported_causal_explanation"),
            (_AGREEMENT, "unsupported_agreement"),
        ):
            if pattern.search(replacement) and not pattern.search(source):
                self._reject(reason, target.id)

        allowed_actions = {
            self._normalize(item) for item in _ACTION_VERB.findall(source)
        }
        replacement_actions = {
            self._normalize(item) for item in _ACTION_VERB.findall(replacement)
        }
        if replacement_actions - allowed_actions:
            self._reject("unsupported_recipient_action", target.id)

        expected_names = {
            self._normalize_name(item.value) for item in contract.protected_names
        }
        observed_names = {
            self._normalize_name(item.value)
            for item in AnchorExtractor._protected_names(replacement)
        }
        unsupported_names = sorted(observed_names - expected_names)
        if unsupported_names:
            observed = {
                self._normalize_name(item.value): item.value
                for item in AnchorExtractor._protected_names(replacement)
            }
            self._record_name_failure(
                failure_type="unsupported_candidate_name",
                token=observed[unsupported_names[0]],
                fields=[("draft.body", replacement, 0, len(replacement))],
                matched_anchor_id=None,
                validator_rule="unsupported_or_missing_name",
            )
            self._reject("unsupported_or_missing_name", target.id)

        # Unit patches are source-bound, so English content words cannot appear
        # from nowhere. Thai remains covered by the hard semantic markers above
        # until deterministic tokenization can be added without false positives.
        if re.search(r"[A-Za-z]", replacement):
            allowed = {
                token.casefold() for token in _WORD.findall(source)
            }
            delivery_terms = {
                "please", "kindly", "request", "requested", "confirm",
                "provide", "clarify", "regarding", "about", "the", "and",
                "or", "to", "of", "for", "with", "that", "this", "your",
            }
            unsupported = {
                token.casefold() for token in _WORD.findall(replacement)
                if token.casefold() not in allowed
                and token.casefold() not in delivery_terms
            }
            if unsupported:
                self._reject("unsupported_patch_addition", target.id)

    def _validate_protected_names(
        self,
        request: GenerateRequest,
        contract: RewriteContract,
        fields: list[tuple[str, str, int, int]],
    ) -> None:
        text = " ".join(value for _, value, _, _ in fields)
        normalized_text = self._normalize_name(text)
        expected = {
            self._normalize_name(item.value): item
            for item in contract.protected_names
        }
        observed_anchors = AnchorExtractor._protected_names(text)
        observed = {
            self._normalize_name(item.value): item.value
            for item in observed_anchors
        }
        for normalized, anchor in expected.items():
            matched = normalized if self._contains_normalized(normalized_text, normalized) else None
            classification = "matched" if matched else "missing"
            detail = {
                "protected_name_anchor_id": anchor.id,
                "expected_normalized_name": normalized[:80],
                "observed_normalized_match": (matched or "")[:80],
                "classification": classification,
            }
            self.last_diagnostics["protected_names"].append(detail)
            if matched is None:
                self._record_name_failure(
                    failure_type="missing_protected_name",
                    token=anchor.value,
                    fields=fields,
                    matched_anchor_id=anchor.id,
                    validator_rule="unsupported_or_missing_name",
                )
                self._reject(
                    "unsupported_or_missing_name", anchor.id,
                    diagnostic=self._bounded_name_detail(detail),
                )
        unsupported = sorted(set(observed) - set(expected))
        if unsupported:
            external = {
                self._normalize_name(item.value)
                for item in AnchorExtractor._protected_names(
                    request.received_message or ""
                )
            }
            normalized_token = unsupported[0]
            detail = {
                "protected_name_anchor_id": "name.unsupported",
                "expected_normalized_name": "",
                "observed_normalized_match": normalized_token[:80],
                "classification": "unsupported",
            }
            self.last_diagnostics["protected_names"].append(detail)
            self._record_unsupported_addition("unsupported_name")
            self._record_name_failure(
                failure_type=(
                    "external_name_promotion"
                    if normalized_token in external
                    else "unsupported_candidate_name"
                ),
                token=observed[normalized_token],
                fields=fields,
                matched_anchor_id=None,
                validator_rule="unsupported_or_missing_name",
            )
            self._reject(
                "unsupported_or_missing_name", "name.unsupported",
                diagnostic=self._bounded_name_detail(detail),
            )

        # A name from received_message is external context unless an authorized
        # source independently produced the same protected name anchor.
        if request.received_message:
            external = {
                self._normalize_name(item.value)
                for item in AnchorExtractor._protected_names(request.received_message)
            }
            promoted = sorted((external - set(expected)) & set(observed))
            if promoted:
                self._record_name_failure(
                    failure_type="external_name_promotion",
                    token=observed[promoted[0]],
                    fields=fields,
                    matched_anchor_id=None,
                    validator_rule="external_name_promoted",
                )
                self._reject("external_name_promoted", "name.unsupported")

    def _record_name_failure(
        self,
        *,
        failure_type: str,
        token: str,
        fields: list[tuple[str, str, int, int]],
        matched_anchor_id: str | None,
        validator_rule: str,
    ) -> None:
        failures = self.last_diagnostics["protected_name_failures"]
        if (
            not self._enable_sanitized_diagnostics
            or len(failures) >= _MAX_NAME_SUSPECTS
        ):
            return
        location, value, token_start, field_start = self._locate_name_token(
            token, fields
        )
        normalized_token = self._sanitize_name_value(
            self._normalize_name(token)
        )
        failures.append({
            "failure_type": failure_type,
            "normalized_candidate_token": normalized_token[:80],
            "token_location": location,
            "bounded_context": self._bounded_name_context(
                value, token, token_start
            ),
            "sentence_initial": bool(
                token_start is not None
                and not value[:token_start].strip()
            ),
            "subject_initial": bool(
                location == "subject"
                and token_start is not None
                and field_start + token_start == 0
            ),
            "all_caps": bool(token.isupper() and any(char.isalpha() for char in token)),
            "title_case": token.istitle(),
            "matched_protected_name_anchor": matched_anchor_id is not None,
            "matched_protected_name_anchor_id": matched_anchor_id,
            "validator_rule": validator_rule,
        })

    @classmethod
    def _locate_name_token(
        cls,
        token: str,
        fields: list[tuple[str, str, int, int]],
    ) -> tuple[str, str, int | None, int]:
        for field_name, value, field_start, _ in fields:
            match = re.search(re.escape(token), value, re.I)
            if match:
                return (
                    "subject" if field_name == "draft.subject" else "body",
                    value,
                    match.start(),
                    field_start,
                )
        return "body", "", None, 0

    @classmethod
    def _bounded_name_context(
        cls, value: str, token: str, token_start: int | None
    ) -> str:
        if token_start is None:
            return ""
        replaced = (
            value[:token_start]
            + "[candidate]"
            + value[token_start + len(token):]
        )
        replaced = cls._redact_sensitive(replaced)
        marker = replaced.find("[candidate]")
        start = max(0, marker - 20)
        opening = replaced.rfind("[", 0, start + 1)
        if opening >= 0 and replaced.find("]", opening) >= start:
            start = opening
        context = replaced[start:start + _MAX_NAME_CONTEXT]
        return context[:_MAX_NAME_CONTEXT]

    @staticmethod
    def _sanitize_name_value(value: str) -> str:
        return AnchorRewriteValidator._redact_sensitive(value)

    @staticmethod
    def _redact_sensitive(value: str) -> str:
        value = _EMAIL.sub("[redacted-email]", value)
        value = _PHONE.sub("[redacted-phone]", value)
        value = _SENSITIVE_IDENTIFIER.sub("[redacted-id]", value)
        return _SECRET.sub("[redacted-secret]", value)

    @staticmethod
    def _anchor_groups(contract: RewriteContract) -> list[list[RewriteUnit]]:
        units = [
            unit for unit in contract.rewrite_units
            if unit.preservation_mode is not PreservationMode.REMOVABLE
        ]
        parents = list(range(len(units)))

        def find(index: int) -> int:
            while parents[index] != index:
                parents[index] = parents[parents[index]]
                index = parents[index]
            return index

        def union(left: int, right: int) -> None:
            a, b = find(left), find(right)
            if a != b:
                parents[b] = a

        must_include = {
            AnchorRewriteValidator._normalize(item)
            for item in contract.must_include
        }
        for left, first in enumerate(units):
            for right in range(left + 1, len(units)):
                second = units[right]
                a = AnchorRewriteValidator._normalize(first.source_span)
                b = AnchorRewriteValidator._normalize(second.source_span)
                overlap = a in b or b in a
                exact_overlap = overlap and (
                    first.preservation_mode is PreservationMode.EXACT
                    or second.preservation_mode is PreservationMode.EXACT
                    or a in must_include
                    or b in must_include
                )
                same_relationship = all(
                    not getattr(first, field)
                    or not getattr(second, field)
                    or AnchorRewriteValidator._normalize(getattr(first, field))
                    == AnchorRewriteValidator._normalize(getattr(second, field))
                    for field in ("actor", "action", "object")
                )
                if exact_overlap or (overlap and same_relationship):
                    union(left, right)

        grouped: dict[int, list[RewriteUnit]] = {}
        for index, unit in enumerate(units):
            grouped.setdefault(find(index), []).append(unit)
        return list(grouped.values())

    @classmethod
    def _matched_references(
        cls,
        members: list[RewriteUnit],
        fields: list[tuple[str, str, int, int]],
    ) -> list[str]:
        references = []
        for field_name, value, start, end in fields:
            if any(cls._unit_matches(unit, value) for unit in members):
                references.append(f"{field_name}:{start}-{end}")
        return references

    @classmethod
    def _unit_matches(cls, unit: RewriteUnit, value: str) -> bool:
        normalized = cls._normalize(value)
        source = cls._normalize(unit.source_span)
        if unit.preservation_mode is PreservationMode.EXACT:
            return source in normalized
        if unit.unit_type in {RewriteUnitType.REFUSAL, RewriteUnitType.BOUNDARY}:
            return bool(
                _REFUSAL.search(value)
                and (not unit.condition or cls._normalize(unit.condition) in normalized)
                and (not unit.timing or cls._normalize(unit.timing) in normalized)
            )
        if unit.unit_type is RewriteUnitType.REQUEST:
            return bool(_REQUEST.search(value) and cls._token_overlap(source, normalized))
        if unit.unit_type is RewriteUnitType.COMPLAINT:
            return bool(_COMPLAINT.search(value) and cls._token_overlap(source, normalized))
        if unit.negation:
            return bool(_NEGATION.search(value) and cls._token_overlap(source, normalized))
        return cls._token_overlap(source, normalized)

    @staticmethod
    def _token_overlap(source: str, observed: str) -> bool:
        source_tokens = {
            item.casefold() for item in _WORD.findall(source)
            if item.casefold() not in _STOP_WORDS
        }
        observed_tokens = {
            item.casefold() for item in _WORD.findall(observed)
            if item.casefold() not in _STOP_WORDS
        }
        return bool(source_tokens & observed_tokens)

    @staticmethod
    def _genuine_duplicate(
        members: list[RewriteUnit],
        matched: list[str],
        fields: list[tuple[str, str, int, int]],
    ) -> bool:
        body_matches = [item for item in matched if item.startswith("draft.body:")]
        if len(body_matches) > 1:
            return True
        longest_exact = sorted(
            (
                unit.source_span for unit in members
                if unit.preservation_mode is PreservationMode.EXACT
            ),
            key=len,
            reverse=True,
        )
        if not longest_exact:
            return False
        literal = AnchorRewriteValidator._normalize(longest_exact[0])
        body = " ".join(
            value for name, value, _, _ in fields if name == "draft.body"
        )
        return AnchorRewriteValidator._normalize(body).count(literal) > 1

    @staticmethod
    def _bounded_fields(
        candidate: AnchorRewriteCandidate,
    ) -> list[tuple[str, str, int, int]]:
        fields: list[tuple[str, str, int, int]] = []
        for name, value in (
            ("draft.subject", candidate.draft.subject),
            ("draft.body", candidate.draft.body),
        ):
            if not value:
                continue
            for match in re.finditer(r"[^.!?\n]+(?:[.!?]+|$)", value):
                if match.group(0).strip():
                    fields.append((name, match.group(0), match.start(), match.end()))
        return fields

    @staticmethod
    def _longest_literals(values: list[str]) -> list[str]:
        result = []
        for value in sorted(values, key=len, reverse=True):
            normalized = AnchorRewriteValidator._normalize(value)
            if not any(
                normalized in AnchorRewriteValidator._normalize(existing)
                for existing in result
            ):
                result.append(value)
        return result

    def _validate_external_context(
        self, request: GenerateRequest, source: str, normalized: str
    ) -> None:
        if not request.received_message:
            return
        external_claims = [
            self._normalize(item)
            for item in re.split(r"[.!?\n]+", request.received_message)
            if self._normalize(item)
        ]
        if any(claim in normalized and claim not in source for claim in external_claims):
            self._record_unsupported_addition("external_claim_promoted")
            self._reject("external_claim_promoted", "draft.body")

    def _record_unsupported_addition(self, reason: str) -> None:
        if self.last_anchor_state is None:
            return
        additions = list(self.last_anchor_state.unsupported_additions)
        if reason not in additions:
            additions.append(reason)
            self.last_anchor_state = self.last_anchor_state.model_copy(
                update={"unsupported_additions": additions}
            )

    @staticmethod
    def failure_unit(error: InvalidModelResponseError) -> str | None:
        if not error.validation_details:
            return None
        field = error.validation_details[0].get("field_path")
        return (
            field
            if isinstance(field, str)
            and (field.startswith("unit.") or field.startswith("name."))
            else None
        )

    @staticmethod
    def _normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", value)
        return " ".join(value.casefold().split())

    @staticmethod
    def _normalize_name(value: str) -> str:
        value = unicodedata.normalize("NFKC", value)
        value = value.strip(" \t\r\n,.;:!?()[]{}\"'“”‘’")
        return " ".join(value.casefold().split())

    @staticmethod
    def _contains_normalized(text: str, expected: str) -> bool:
        if re.search(r"[ก-๙]", expected):
            return expected in text
        return bool(re.search(
            rf"(?<![\wก-๙]){re.escape(expected)}(?![\wก-๙])",
            text,
            re.I,
        ))

    @staticmethod
    def _reject_unrelated_sentences(source: str, body: str) -> None:
        source_words = set(re.findall(r"[A-Za-zก-๙]{4,}", source.casefold()))
        allowed = {
            "please", "regards", "hello", "dear", "thank", "thanks",
            "กรุณา", "เรียน", "ขอบคุณ",
        }
        for sentence in re.split(r"[.!?\n]+", body):
            words = set(re.findall(r"[A-Za-zก-๙]{4,}", sentence.casefold()))
            meaningful = words - allowed
            if len(meaningful) >= 2 and not meaningful & source_words:
                AnchorRewriteValidator._reject(
                    "unrelated_new_sentence", "draft.body"
                )

    @staticmethod
    def _bounded_name_detail(value: dict[str, object]) -> dict[str, str]:
        return {
            "anchor_id": str(value["protected_name_anchor_id"])[:80],
            "expected": str(value["expected_normalized_name"])[:80],
            "observed": str(value["observed_normalized_match"])[:80],
            "classification": str(value["classification"])[:40],
        }

    @staticmethod
    def _bounded_group_detail(value: dict[str, object]) -> dict[str, str]:
        return {
            "group_id": str(value["anchor_group_id"])[:80],
            "member_anchor_ids": ",".join(value["member_anchor_ids"])[:160],
            "matched_span_references": ",".join(value["matched_span_references"])[:160],
            "overlap_classification": str(value["overlap_classification"])[:40],
            "genuine_duplication": str(value["genuine_duplication"]).lower(),
        }

    @staticmethod
    def _reject(
        reason: str,
        field: str,
        *,
        diagnostic: dict[str, str] | None = None,
    ) -> None:
        detail = {
            "field_path": field,
            "error_type": "anchor_validation",
            "issue": "invalid",
        }
        if diagnostic:
            detail.update(diagnostic)
        raise InvalidModelResponseError(reason, validation_details=(detail,))

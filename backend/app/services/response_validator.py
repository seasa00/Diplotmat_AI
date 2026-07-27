import re

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import Channel, GenerateRequest, Scenario
from backend.app.models.responses import GenerateResponse, ReadyToSend
from backend.app.models.diagnostics import RiskFlagProvenance


_APOLOGY_MARKERS = (
    "apologize",
    "apologise",
    "apology",
    "i am sorry",
    "i'm sorry",
    "we are sorry",
    "เสียใจ",
    "ขออภัย",
    "ขอโทษ",
)
_PROMISE_MARKERS = (
    "i promise",
    "we promise",
    "i commit",
    "we commit",
    "i assure",
    "we assure",
    "i guarantee",
    "we guarantee",
    "สัญญา",
    "ขอรับรอง",
    "รับประกัน",
)
_BLAME_MARKERS = (
    "my fault",
    "our fault",
    "i take responsibility",
    "we take responsibility",
    "เป็นความผิดของฉัน",
    "เป็นความผิดของเรา",
    "ขอรับผิดชอบ",
)
_ATTACHMENT_MARKERS = (
    "attached",
    "enclosed",
    "แนบไฟล์",
    "ไฟล์แนบ",
    "เอกสารแนบ",
)
_PLACEHOLDER_PATTERN = re.compile(r"\[[^\]]+\]|<[^>]+>|\b(?:tbd|todo)\b", re.I)
_NUMBER_PATTERN = re.compile(r"(?<!\w)\d+(?:[.,:/-]\d+)*(?!\w)")
_FUTURE_COMMITMENT_PATTERN = re.compile(
    r"\b(?:i|we)\s+(?:will|shall)\s+(?!not\b|need\b)|\b(?:i'll|we'll)\s+|(?:ฉัน|เรา)\s*จะ(?!ไม่)", re.I
)
_EXPLICIT_REFUSAL_PATTERNS = (
    re.compile(r"\b(?:i|we)\s+(?:will not|won't)\b", re.I),
    re.compile(r"จะไม่|ไม่รับ|ไม่ดำเนินการต่อ"),
)
_TEMPORARY_LIMITATION_PATTERNS = (
    re.compile(r"\b(?:currently|presently|at (?:this|the) (?:time|moment))?\s*(?:am|are|is)?\s*(?:unable|cannot|can't)\b", re.I),
    re.compile(r"ยังไม่สามารถ|อาจไม่สามารถ|ไม่สามารถในขณะนี้"),
)
_CONDITION_MARKERS = (
    (re.compile(r"\buntil\b", re.I), re.compile(r"\buntil\b", re.I)),
    (re.compile(r"\bbefore\b", re.I), re.compile(r"\bbefore\b", re.I)),
    (re.compile(r"จนกว่า"), re.compile(r"จนกว่า")),
    (re.compile(r"ก่อน"), re.compile(r"ก่อน")),
)
_EXPLICIT_CAUSAL_PATTERN = re.compile(
    r"(?P<cause>[A-Za-z][A-Za-z '-]{0,100}?)\s+caused\s+(?!by\b)(?P<effect>[A-Za-z][A-Za-z '-]{0,100}?)(?:[.!?]|$)",
    re.I,
)
_CAUSAL_STOP_WORDS = {
    "a", "an", "and", "are", "careless", "incompetent", "our", "the", "their",
    "this", "your",
}
_UNSUPPORTED_FACT_MARKERS = (
    "as agreed",
    "as previously discussed",
    "as previously agreed",
    "ตามข้อตกลง",
    "ตามที่ได้หารือ",
    "ตามที่ตกลงไว้",
)
_FIRM_BOUNDARY_MARKERS = (
    "i will not",
    "i won't",
    "we will not",
    "we won't",
    "จะไม่",
    "ไม่รับ",
    "ไม่ดำเนินการต่อ",
)
_WEAKENED_BOUNDARY_MARKERS = (
    "currently unable",
    "may not be able",
    "might not be able",
    "ยังไม่สามารถ",
    "อาจไม่สามารถ",
)
_RISK_FLAG_PATTERNS = {
    "accusatory_language": re.compile(
        r"\byou\s+(?:never|always)\b|make no sense|สั่งงานมั่ว|สั่งงานไม่รู้เรื่อง",
        re.I,
    ),
    "personal_attack": re.compile(
        r"\byou\s+never\s+listen\b|\b(?:idiot|stupid|incompetent)\b|โง่|ไร้ความสามารถ",
        re.I,
    ),
    "sarcasm": re.compile(r"\b(?:yeah,? right|great job)\b|ประชด", re.I),
    "aggressive_tone": re.compile(r"make no sense|เว้ย|มั่วมาก|โว้ย", re.I),
    "threat": re.compile(r"\b(?:threaten|or else|you'll regret)\b|ขู่|ไม่งั้น", re.I),
    "profanity": re.compile(r"\b(?:fuck|shit|damn)\b|เหี้ย|ควย|สัส", re.I),
}
_UNCLEAR_DETAILS_SOURCE_PATTERN = re.compile(r"สั่งงานมั่ว|สั่งงานไม่รู้เรื่อง", re.I)
_EXPLICIT_UNCLEAR_DETAILS_PATTERN = re.compile(r"ไม่ชัดเจน|คลุมเครือ|\bunclear\b", re.I)
_ACTION_REQUIRED_SCENARIOS = {
    Scenario.UNCLEAR_REQUIREMENTS,
    Scenario.LATE_PAYMENT,
    Scenario.DEADLINE_CONFLICT,
    Scenario.REPEATED_REVISIONS,
    Scenario.COMPLAINT_RESPONSE,
    Scenario.ESCALATION,
}


class ResponseValidator:
    """Rejects clear rule violations that can be checked without another model."""

    def validate(
        self, request: GenerateRequest, response: GenerateResponse,
        *, action_required: bool | None = None,
        required_actions_preserved: bool | None = None,
    ) -> GenerateResponse:
        response.draft.body = response.draft.body.replace("\\n", "\n")
        draft = " ".join(
            part for part in (response.draft.subject, response.draft.body) if part
        ).casefold()
        source = " ".join(
            [request.raw_response, request.goal, *request.must_include]
        ).casefold()

        if request.channel is Channel.EMAIL and response.draft.subject is None:
            self._reject("email_subject_missing")
        if request.channel is Channel.CHAT and response.draft.subject is not None:
            self._reject("chat_subject_present")
        if self._unsupported_marker(draft, source, _APOLOGY_MARKERS):
            self._reject("unsupported_apology")
        if self._unsupported_marker(draft, source, _PROMISE_MARKERS):
            self._reject("unsupported_promise")
        unsupported_commitment = self._unsupported_future_commitment(response, source)
        if unsupported_commitment is not None:
            self._reject(
                "unsupported_future_commitment",
                validation_details=(unsupported_commitment,),
            )
        if self._unsupported_marker(draft, source, _BLAME_MARKERS):
            self._reject("unsupported_blame_acceptance")
        if self._unsupported_marker(draft, source, _ATTACHMENT_MARKERS):
            self._reject("unsupported_attachment_claim")
        if self._unsupported_marker(draft, source, _UNSUPPORTED_FACT_MARKERS):
            self._reject("unsupported_fact_claim")
        if not self._required_points_are_present(request, draft):
            self._reject("must_include_missing")
        if self._forbidden_statement_is_present(request, draft):
            self._reject("must_not_say_present")
        if self._explicit_refusal_weakened(request.raw_response, draft):
            self._reject(
                "explicit_refusal_weakened",
                validation_details=(
                    {
                        "field_path": "draft.body",
                        "error_type": "semantic_relationship",
                        "evidence": "explicit_refusal_modality_not_preserved",
                    },
                ),
            )
        if any(marker in source for marker in _FIRM_BOUNDARY_MARKERS):
            if any(marker in draft for marker in _WEAKENED_BOUNDARY_MARKERS):
                self._reject("firm_boundary_weakened")
            if not any(marker in draft for marker in _FIRM_BOUNDARY_MARKERS):
                self._reject("firm_boundary_missing")
        missing_condition = self._missing_boundary_condition(request.raw_response, draft)
        if missing_condition is not None:
            self._reject(
                "boundary_condition_detached",
                validation_details=(
                    {
                        "field_path": "draft.body",
                        "error_type": "semantic_relationship",
                        "evidence": missing_condition,
                    },
                ),
            )
        if not self._causal_direction_preserved(request.raw_response, draft):
            self._reject(
                "causal_direction_changed",
                validation_details=(
                    {
                        "field_path": "draft.body",
                        "error_type": "semantic_relationship",
                        "evidence": "explicit_cause_effect_direction_not_preserved",
                    },
                ),
            )
        if not self._risk_flags_are_source_backed(request, response):
            self._reject("unsupported_risk_flag")
        if _UNCLEAR_DETAILS_SOURCE_PATTERN.search(request.message):
            represented = " ".join([draft, *response.analysis.facts])
            if not _EXPLICIT_UNCLEAR_DETAILS_PATTERN.search(represented):
                self._reject("unclear_details_fact_missing")
        if _PLACEHOLDER_PATTERN.search(draft):
            self._reject("placeholder_present")
        if set(_NUMBER_PATTERN.findall(draft)) - set(_NUMBER_PATTERN.findall(source)):
            self._reject("unsupported_number")
        if set(_NUMBER_PATTERN.findall(request.raw_response.casefold())) - set(
            _NUMBER_PATTERN.findall(draft)
        ):
            self._reject(
                "source_qualifier_missing",
                validation_details=(
                    {
                        "field_path": "draft.body",
                        "error_type": "semantic_relationship",
                        "evidence": "explicit_numeric_qualifier_missing",
                    },
                ),
            )
        has_clear_action = (
            required_actions_preserved
            if action_required is not None
            else bool(response.analysis.requested_actions)
        )
        should_require_action = (
            action_required
            if action_required is not None
            else request.scenario in _ACTION_REQUIRED_SCENARIOS
        )
        if should_require_action and not has_clear_action:
            self._reject("clear_recipient_action_missing")
        if action_required is False:
            has_clear_action = True

        response.ready_to_send = ReadyToSend(
            has_clear_action=has_clear_action,
            boundaries_preserved=self._boundary_relationships_preserved(
                request.raw_response, draft
            ),
            must_include_satisfied=self._required_points_are_present(request, draft),
            must_not_say_satisfied=not self._forbidden_statement_is_present(
                request, draft
            ),
            unsupported_facts_detected=False,
            unsupported_commitments_detected=False,
        )

        return response

    @staticmethod
    def _explicit_refusal_weakened(source: str, draft: str) -> bool:
        explicit = any(pattern.search(source) for pattern in _EXPLICIT_REFUSAL_PATTERNS)
        if not explicit:
            return False
        refusal_retained = any(pattern.search(draft) for pattern in _EXPLICIT_REFUSAL_PATTERNS)
        return not refusal_retained or any(
            pattern.search(draft) for pattern in _TEMPORARY_LIMITATION_PATTERNS
        )

    @staticmethod
    def _missing_boundary_condition(source: str, draft: str) -> str | None:
        for source_pattern, draft_pattern in _CONDITION_MARKERS:
            if source_pattern.search(source) and not draft_pattern.search(draft):
                return f"condition_marker_missing:{source_pattern.pattern}"
        return None

    @staticmethod
    def _boundary_relationships_preserved(source: str, draft: str) -> bool:
        return (
            not ResponseValidator._explicit_refusal_weakened(source, draft)
            and ResponseValidator._missing_boundary_condition(source, draft) is None
        )

    @staticmethod
    def _causal_direction_preserved(source: str, draft: str) -> bool:
        relation = _EXPLICIT_CAUSAL_PATTERN.search(source)
        if relation is None:
            return True

        def anchor(value: str, *, last: bool) -> str | None:
            tokens = [
                token.casefold()
                for token in re.findall(r"[A-Za-z]+", value)
                if token.casefold() not in _CAUSAL_STOP_WORDS
            ]
            if not tokens:
                return None
            return tokens[-1] if last else tokens[0]

        cause = anchor(relation.group("cause"), last=True)
        effect = anchor(relation.group("effect"), last=False)
        if not cause or not effect:
            return True
        return bool(re.search(
            rf"\b{re.escape(cause)}\b.{{0,100}}\bcaus(?:e|es|ed|ing)\b.{{0,100}}\b{re.escape(effect)}\b",
            draft,
            re.I,
        ))

    @staticmethod
    def _required_points_are_present(
        request: GenerateRequest, draft: str
    ) -> bool:
        normalized = " ".join(draft.split())
        return all(" ".join(item.casefold().split()) in normalized for item in request.must_include)

    @staticmethod
    def _forbidden_statement_is_present(
        request: GenerateRequest, draft: str
    ) -> bool:
        normalized = " ".join(draft.split())
        return any(" ".join(item.casefold().split()) in normalized for item in request.must_not_say)

    @staticmethod
    def risk_flag_details(
        request: GenerateRequest, response: GenerateResponse
    ) -> dict[str, str | list[str]]:
        """Describe controlled risk flags without including source or draft text."""
        source = request.message.casefold()
        supported = [
            flag
            for flag, pattern in _RISK_FLAG_PATTERNS.items()
            if pattern.search(source)
        ]
        unsupported = [
            flag for flag in response.analysis.risk_flags if flag not in supported
        ]
        return {
            "field": "analysis.risk_flags",
            "unsupported_values": unsupported,
            "source_backed_values": supported,
        }

    @staticmethod
    def risk_flag_provenance(request: GenerateRequest, flags: list[str]) -> list[RiskFlagProvenance]:
        """Return bounded evidence; received_message is diagnostic context, never authority."""
        raw = request.raw_response
        external = request.received_message or ""
        result: list[RiskFlagProvenance] = []
        for flag in flags:
            pattern = _RISK_FLAG_PATTERNS.get(flag)
            raw_match = pattern.search(raw) if pattern else None
            external_match = pattern.search(external) if pattern else None
            match = raw_match or external_match
            result.append(RiskFlagProvenance(
                risk_flag=flag,
                source_field="raw_response" if raw_match else "received_message" if external_match else None,
                bounded_source_evidence=(match.group(0)[:80] if match else None),
                supported_by_raw_response=raw_match is not None,
            ))
        return result

    @staticmethod
    def risk_flag_evidence_supports(flag: str, evidence: str) -> bool:
        pattern = _RISK_FLAG_PATTERNS.get(flag)
        return bool(pattern and pattern.search(evidence))

    @staticmethod
    def _risk_flags_are_source_backed(
        request: GenerateRequest, response: GenerateResponse
    ) -> bool:
        return not ResponseValidator.risk_flag_details(request, response)[
            "unsupported_values"
        ]

    @staticmethod
    def _unsupported_marker(
        draft: str, source: str, markers: tuple[str, ...]
    ) -> bool:
        return any(marker in draft and marker not in source for marker in markers)

    @staticmethod
    def _unsupported_future_commitment(
        response: GenerateResponse, source: str
    ) -> dict[str, str] | None:
        if _FUTURE_COMMITMENT_PATTERN.search(source):
            return None

        for field_path, value in (
            ("draft.subject", response.draft.subject),
            ("draft.body", response.draft.body),
        ):
            if not value:
                continue
            match = _FUTURE_COMMITMENT_PATTERN.search(value)
            if match is None:
                continue
            start = max(
                value.rfind(".", 0, match.start()),
                value.rfind("!", 0, match.start()),
                value.rfind("?", 0, match.start()),
                value.rfind("\n", 0, match.start()),
            ) + 1
            ends = [
                index
                for separator in (".", "!", "?", "\n")
                if (index := value.find(separator, match.end())) != -1
            ]
            end = min(ends) + 1 if ends else len(value)
            return {
                "field_path": field_path,
                "error_type": "unsupported_future_commitment",
                "evidence": " ".join(value[start:end].split())[:200],
            }
        return None

    @staticmethod
    def _reject(
        reason: str,
        *,
        validation_details: tuple[dict[str, str], ...] = (),
    ) -> None:
        raise InvalidModelResponseError(
            reason, validation_details=validation_details
        )

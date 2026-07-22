import re

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import Channel, GenerateRequest, Scenario
from backend.app.models.responses import GenerateResponse, ReadyToSend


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
    r"\b(?:i|we)\s+(?:will|shall)\s+(?!not\b|need\b)|\b(?:i'll|we'll)\s+", re.I
)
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
        self, request: GenerateRequest, response: GenerateResponse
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
        if any(marker in source for marker in _FIRM_BOUNDARY_MARKERS):
            if any(marker in draft for marker in _WEAKENED_BOUNDARY_MARKERS):
                self._reject("firm_boundary_weakened")
            if not any(marker in draft for marker in _FIRM_BOUNDARY_MARKERS):
                self._reject("firm_boundary_missing")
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
        if not self._required_points_are_present(request, draft):
            self._reject("must_include_missing")
        if self._forbidden_statement_is_present(request, draft):
            self._reject("must_not_say_present")
        has_clear_action = bool(response.analysis.requested_actions)
        if request.scenario in _ACTION_REQUIRED_SCENARIOS and not has_clear_action:
            self._reject("clear_recipient_action_missing")

        response.ready_to_send = ReadyToSend(
            has_clear_action=has_clear_action,
            boundaries_preserved=True,
            must_include_satisfied=True,
            must_not_say_satisfied=True,
            unsupported_facts_detected=False,
            unsupported_commitments_detected=False,
        )

        return response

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

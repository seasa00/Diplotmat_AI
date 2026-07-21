import re

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import Channel, GenerateRequest
from backend.app.models.responses import GenerateResponse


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


class ResponseValidator:
    """Rejects clear rule violations that can be checked without another model."""

    def validate(
        self, request: GenerateRequest, response: GenerateResponse
    ) -> GenerateResponse:
        response.draft.body = response.draft.body.replace("\\n", "\n")
        draft = " ".join(
            part for part in (response.draft.subject, response.draft.body) if part
        ).casefold()
        source = f"{request.message} {request.goal}".casefold()

        if request.channel is Channel.EMAIL and response.draft.subject is None:
            self._reject("email_subject_missing")
        if request.channel is Channel.CHAT and response.draft.subject is not None:
            self._reject("chat_subject_present")
        if self._unsupported_marker(draft, source, _APOLOGY_MARKERS):
            self._reject("unsupported_apology")
        if self._unsupported_marker(draft, source, _PROMISE_MARKERS):
            self._reject("unsupported_promise")
        if (
            _FUTURE_COMMITMENT_PATTERN.search(draft)
            and not _FUTURE_COMMITMENT_PATTERN.search(source)
        ):
            self._reject("unsupported_future_commitment")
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

        return response

    @staticmethod
    def _risk_flags_are_source_backed(
        request: GenerateRequest, response: GenerateResponse
    ) -> bool:
        source = request.message.casefold()
        return all(
            flag in _RISK_FLAG_PATTERNS and _RISK_FLAG_PATTERNS[flag].search(source)
            for flag in response.analysis.risk_flags
        )

    @staticmethod
    def _unsupported_marker(
        draft: str, source: str, markers: tuple[str, ...]
    ) -> bool:
        return any(marker in draft and marker not in source for marker in markers)

    @staticmethod
    def _reject(reason: str) -> None:
        raise InvalidModelResponseError(reason)

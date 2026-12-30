"""Bounded semantic checks for the opt-in direct rewrite experiment."""

import re
from dataclasses import dataclass

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import Language
from backend.app.services.edit_rewrite import _DATE_TIME


_RHETORICAL_HOSTILITY = re.compile(
    r"(?:จะให้(?:ขอ|บอก)|(?:พี่|คุณ)(?:จะ)?(?:เปลี่ยน|แก้))[^.!?\n]{0,60}"
    r"อีกกี่(?:ครั้ง|รอบ|หน)(?:แล้ว)?(?:วะ|เหรอ|ครับ|คะ|\?|\s|$)|"
    r"อย่ามา\s*โยน(?:งาน|ภาระ|ความผิด)|"
    r"\bhow many (?:more )?times (?:do|must) (?:I|we) (?:have to )?(?:ask|tell)\b",
    re.I,
)

_EN_MODAL = r"will not|won't|refuse to|cannot|can not|can't|(?:am|are|is) unable to"
_EN_SUBJECT = r"I|we|you|he|she|they|it"
_EN_CLAUSE_BREAK = re.compile(
    rf"[.!?;\n]+|(?:,\s*)?\b(?:and|but)\s+(?=(?:(?:{_EN_SUBJECT})\s+)?(?:{_EN_MODAL})\b)",
    re.I,
)
_EN_PREDICATE = re.compile(
    rf"^(?:(?P<actor>{_EN_SUBJECT})\s+)?(?P<modal>{_EN_MODAL})\b\s*(?P<action>.*)", re.I,
)
_EN_LEADING_MODIFIER = re.compile(r"^(?:unfortunately|for now|at present)[, ]+|^(?:today|tomorrow),? ", re.I)
_TH_INABILITY = re.compile(
    r"(?:จะ)?(?:ยัง)?ไม่สามารถ(?P<prefix>[^\s.!?]+)|"
    r"(?P<suffix>(?:ทำ(?!งานเดิม)|ตรวจสอบ|ส่ง|รับ|แก้|ดำเนินการ|จัดการ)[^\s.!?]*?)"
    r"(?:ไม่ทัน|ไม่ได้)(?!รับ|ส่ง|ชำระ)"
)
_TH_REFUSAL = re.compile(
    r"(?:จะ(?:ยัง)?ไม่|ขอ(?:ยัง)?ไม่)(?!สามารถ|ทัน|ได้)|"
    r"ขอพัก|ไม่รับ|ยังไม่(?:เริ่ม|ทำ|แก้|ส่ง)|ไม่ดำเนินการ"
)
_THAI_ACTOR = re.compile(r"ดิฉัน|ฉัน|ผม|หนู|เรา|คุณ")
_THAI_FRONTED_TIME = re.compile(r"^(?:และ)?(?:ใน)?(สัปดาห์(?:นี้|หน้า|ที่แล้ว))")
_THAI_CLAUSE_BREAK = re.compile(r"\s+|[.!?]+|และ(?=จะ|ผม|ไม่รับ|ไม่สามารถ)|แต่(?=จะ|ผม|ไม่สามารถ)")
# Action families whose substitution or expansion changes the boundary.
_ACTIONS = {
    "investigate": r"\b(?:investigate|investigation|look into)\b|ตรวจสอบ",
    "fix": r"\b(?:fix|resolve|repair)\b|แก้ไขปัญหา",
    "accept": r"\b(?:accept|take on)\b|รับ(?:งาน|เวร)",
    "revise": r"\b(?:revise|revisions?)\b|แก้(?!ไขปัญหา)|พักการแก้ไข",
    "start": r"^(?:start|begin)\b|เริ่ม",
    "send": r"\b(?:send|ship|deliver|submit)\b|ส่ง",
    "finish": r"\b(?:finish|complete)\b|(?<!ให้)เสร็จ|ทำ(?:งาน)?เพิ่ม",
    "work": r"^work\b|(?:^|ไม่|สามารถ)ทำงาน(?!เพิ่ม)",
}
_TIMING_DIRECTION = re.compile(r"\b(?:after|before|by) (?P<date>\w+)\b|(?P<thai>หลัง|ก่อน)(?=วัน|พรุ่งนี้|วันนี้)", re.I)
_RELATIVE_TIME = re.compile(r"\b(?:tonight|(?:this|next|last) (?:week|month))\b|คืนนี้|สัปดาห์(?:นี้|หน้า|ที่แล้ว)", re.I)
_PERMANENT = re.compile(r"\b(?:anymore|ever again|never again)\b|ทำแทน[^\s]*?(?:อีก|แล้ว)(?:แล้ว)?(?:ครับ|ค่ะ|$)", re.I)
_FACT_PATTERNS = tuple(re.compile(pattern, re.I) for pattern in (
    r"(?:ข้อมูล|รายละเอียด)(?:ที่(?:ส่ง|ได้รับ)มา)?(?:ยัง)?ไม่ครบ(?:ถ้วน)?",
    r"งาน(?:เดิม|ก่อนหน้า)(?:ก็)?ยัง(?:ไม่ได้?เสร็จ|ไม่เสร็จ)",
    r"นอกเวลา(?:ทำ)?งาน|\boutside (?:of )?(?:working|business) hours\b",
    r"คุณ(?:เป็นคน)?รับผิดชอบ|(?:อยู่ใน)?ความรับผิดชอบของคุณ|\byou are responsible\b",
    r"คุณ(?:ยัง)?ไม่(?:ได้)?ส่ง(?:เอกสาร)?หลักฐาน|ยังไม่(?:ได้)?ส่งหลักฐาน[^\n.!?]*?จากคุณ",
    r"คุณ(?:ยัง)?ไม่(?:ได้)?ส่ง|ยังไม่(?:ได้)?ส่ง[^\n.!?]*?จากคุณ|\byou (?:have not|haven't|did not|didn't) (?:send|sent)\b",
))
_HANDOFF_REQUEST = re.compile(r"(?:กรุณา|รบกวน|ช่วย|โปรด)[^.!?\n]{0,24}(?:แจ้ง|บอก)หัวหน้าทีม")
_URGENCY = re.compile(r"โดยเร็ว|เร็วที่สุด|ทันที|\b(?:as soon as possible|immediately|ASAP)\b", re.I)
_CONDITION = re.compile(r"\b(?:until|before|unless|if)\b|จนกว่า|ก่อน|หาก|ถ้า", re.I)
_TH_UNTIL = re.compile(r"จนกว่า(?:จะ)?(?P<event>[^.!?\n]+)")
_EN_UNTIL = re.compile(r"\b(?:until|unless)\s+(?P<event>[^.!?;,]+)", re.I)
_CONDITION_EVENTS = {
    "proof_received": r"^ได้รับ(?:เอกสาร)?หลักฐาน",
    "payment_received": r"^(?:ได้รับ(?:เงิน|ยอดชำระ)|ชำระ(?:เงิน)?(?:ครบ|เรียบร้อย|แล้ว))",
    "working_hours": r"^(?:ถึง|เข้า)เวลา(?:ทำ)?งาน",
    "scope_confirmed": r"\byou (?:confirm|clarify) (?:the )?(?:scope|requirements)\b",
    "scope_clear": r"\b(?:the )?(?:scope|requirements) (?:is|are) clear\b",
    "requirements_clear": r"(?:ข้อสรุป|สรุป|Requirement)[^.!?\n]{0,60}(?<!ไม่)ชัดเจน",
}
_EVENT_PATTERNS = {key: re.compile(pattern, re.I) for key, pattern in _CONDITION_EVENTS.items()}
_TH_CLARITY_IF = re.compile(r"(?:ถ้า|หาก)(?:ยัง)?ไม่(?:สรุป[^.!?\n]{0,35})?ชัดเจน")
_TH_CLARITY_PAUSE = re.compile(
    r"(?:สรุป|Requirement)[^.!?\n]{0,55}ชัดเจน(?:ก่อน|[^.!?\n]{0,16}ก่อน).*ระหว่างนี้"
    r"|ระหว่างนี้.*(?:สรุป|Requirement)[^.!?\n]{0,55}ชัดเจน(?:ก่อน|[^.!?\n]{0,16}ก่อน)",
    re.S,
)
_INVESTIGATION_BEFORE = re.compile(r"\bbefore I (?:can )?investigate\b", re.I)
_INVESTIGATION_NEED = re.compile(
    r"\b(?:I (?:need|require)|I'll need) (?P<input>[^.!?;]+?) "
    r"to (?:investigate|(?:start|begin) (?:investigating|the investigation))\b",
    re.I,
)
_REQUESTED_INPUT = re.compile(
    r"\b(?:provide|send|share) (?:me )?(?P<input>it|the [\w -]+?)"
    r"(?=\s+before\b|[.!?;]|$)",
    re.I,
)
_MISSING_INPUT = re.compile(r"\b(?P<input>the [\w -]+?) is missing\b", re.I)


@dataclass(frozen=True)
class Boundary:
    kind: str
    actor: str
    action: str

    @property
    def actions(self) -> set[str]:
        action = re.split(r"\b(?:until|unless|before|if)\b|จนกว่า", self.action, maxsplit=1, flags=re.I)[0]
        return {key for key, pattern in _ACTIONS.items() if re.search(pattern, action, re.I)}

    @property
    def times(self) -> set[str]:
        text = self.action.casefold()
        times = set(_DATE_TIME.findall(text) + _RELATIVE_TIME.findall(text))
        for match in _TIMING_DIRECTION.finditer(text):
            if match["thai"] or match["date"] in times:
                direction = match[0].split()[0]
                times.add("after" if direction in {"after", "หลัง"} else "before_or_by")
        return times


def _english_boundaries(text: str) -> list[Boundary]:
    boundaries = []
    actor = ""
    for clause in _EN_CLAUSE_BREAK.split(text.replace("’", "'")):
        # A leading condition or discourse marker can precede an explicit subject.
        predicate = clause.strip(" ,")
        modifier = _EN_LEADING_MODIFIER.match(predicate)
        if modifier:
            predicate = predicate[modifier.end():]
        match = _EN_PREDICATE.match(predicate)
        if not match and "," in predicate:
            match = _EN_PREDICATE.match(predicate.rsplit(",", 1)[1].lstrip())
        if not match:
            actor = ""
            continue
        actor = (match["actor"] or actor).casefold()
        if not actor:
            continue
        modal, action = match["modal"].casefold(), match["action"]
        kind = "refusal" if modal in {"will not", "won't", "refuse to"} else "inability"
        if kind == "refusal" and action.casefold().startswith("be able to "):
            kind = "inability"
            action = action[len("be able to "):]
        boundaries.append(Boundary(kind, actor, action + (" " + modifier[0] if modifier else "")))
    return boundaries


def _thai_boundaries(text: str) -> list[Boundary]:
    boundaries = []
    actor = ""
    for clause in _THAI_CLAUSE_BREAK.split(text):
        fronted_time = ""
        if match := _THAI_FRONTED_TIME.match(clause):
            fronted_time = match[1]
            clause = clause[match.end():]
        if match := _THAI_ACTOR.match(clause):
            actor = match[0]
            clause = clause[match.end():]
        # A factual non-delivery or non-receipt does not express inability or refusal.
        if re.match(r"(?:ยัง)?ไม่ได้(?:รับ|ส่ง|ชำระ|เสร็จ)|(?:ยัง)?ไม่ได้เงิน", clause):
            continue
        if actor == "คุณ" and re.match(r"ยังไม่(?:ส่ง|ทำ|แก้|เริ่ม|รับ)", clause):
            continue
        if match := _TH_INABILITY.search(clause):
            action = match["prefix"] or match["suffix"]
            # Include a deadline after ไม่ทัน.
            boundaries.append(Boundary("inability", actor, action + clause[match.end():] + fronted_time))
            continue
        if match := _TH_REFUSAL.search(clause):
            boundaries.append(Boundary("refusal", actor, clause[match.start():] + fronted_time))
    return boundaries


def _validate_boundaries(source: list[Boundary], draft: list[Boundary], until: re.Pattern) -> None:
    for original in sorted(source, key=lambda boundary: boundary.kind != "refusal"):
        same_kind = [item for item in draft if item.kind == original.kind]
        if not same_kind:
            if original.kind == "refusal" and any(item.actions & original.actions for item in draft):
                raise InvalidModelResponseError("direct_refusal_weakened")
            raise InvalidModelResponseError(f"direct_{original.kind}_missing")
        # Thai commonly omits a recoverable subject. An explicit subject must still agree.
        same_actor = [
            item for item in same_kind
            if not original.actor or not item.actor or item.actor == original.actor
        ]
        if not same_actor:
            raise InvalidModelResponseError("direct_boundary_actor_changed")
        same_action = [
            item for item in same_actor if not original.actions or item.actions == original.actions
        ]
        if not same_action:
            raise InvalidModelResponseError("direct_boundary_action_scope_changed")
        same_time = [item for item in same_action if original.times == item.times]
        if not same_time:
            raise InvalidModelResponseError("direct_boundary_timing_changed")
        if original.kind == "refusal" and re.search(r"ไม่ทำงาน(?!ต่อ)", original.action) and all(
            "ไม่ทำงานต่อ" in item.action for item in same_time
        ):
            raise InvalidModelResponseError("direct_boundary_action_scope_changed")
        if _PERMANENT.search(original.action) and not any(_PERMANENT.search(item.action) for item in same_time):
            raise InvalidModelResponseError("direct_refusal_duration_changed")
        events = _events(until, original)
        if events and not any(events == _events(until, item) for item in same_time):
            raise InvalidModelResponseError("direct_boundary_condition_changed")


def _events(until: re.Pattern, boundary: Boundary) -> set[str]:
    match = until.search(boundary.action)
    if not match:
        return set()
    return {key for key, pattern in _EVENT_PATTERNS.items() if pattern.search(match["event"])}


def _keeps_investigation_prerequisite(source: str, body: str) -> bool:
    if not (needed := _INVESTIGATION_NEED.search(body)):
        return False
    requested = _REQUESTED_INPUT.search(source)
    if requested and requested["input"].casefold() == "it":
        requested = _MISSING_INPUT.search(source)
    if not requested:
        return False
    expected = requested["input"].casefold()
    if needed["input"].casefold() == expected:
        return True
    return needed["input"].casefold() in {"it", "that information"} and expected in body.casefold()


def validate_semantics(source: str, body: str, draft: str, language: Language) -> None:
    if _RHETORICAL_HOSTILITY.search(draft):
        raise InvalidModelResponseError("direct_placeholder_or_hostility")
    thai = language is Language.THAI
    extract = _thai_boundaries if thai else _english_boundaries
    source_boundaries, draft_boundaries = extract(source), extract(body)
    for pattern in _FACT_PATTERNS:
        if pattern.search(source) and not pattern.search(body):
            raise InvalidModelResponseError("direct_fact_or_actor_missing")
    if _HANDOFF_REQUEST.search(source) and not _HANDOFF_REQUEST.search(body):
        raise InvalidModelResponseError("direct_requested_action_missing")
    if _URGENCY.search(draft) and not _URGENCY.search(source):
        raise InvalidModelResponseError("direct_unsupported_urgency")
    if _INVESTIGATION_BEFORE.search(source):
        if not (_INVESTIGATION_BEFORE.search(body) or _keeps_investigation_prerequisite(source, body)):
            raise InvalidModelResponseError("direct_condition_missing")
    elif _CONDITION.search(source) and not _CONDITION.search(body):
        raise InvalidModelResponseError("direct_condition_missing")
    _validate_boundaries(source_boundaries, draft_boundaries, _TH_UNTIL if thai else _EN_UNTIL)
    if set(_RELATIVE_TIME.findall(source.casefold())) != set(_RELATIVE_TIME.findall(draft.casefold())):
        raise InvalidModelResponseError("direct_deadline_mismatch")
    if thai and _TH_CLARITY_IF.search(source) and not (
        _TH_CLARITY_IF.search(body) or _TH_CLARITY_PAUSE.search(body)
        or re.search(r"จนกว่า(?:จะ)?[^.!?\n]{0,60}ชัดเจน", body)
    ):
        raise InvalidModelResponseError("direct_boundary_condition_changed")

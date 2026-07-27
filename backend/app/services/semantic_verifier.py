import json
import re
from abc import ABC, abstractmethod

from backend.app.models.examples import RetrievedExample
from backend.app.models.internal import (
    AmbiguityVerdict,
    CommunicationPlan,
    DraftCandidate,
    SemanticAmbiguityDecision,
    SemanticCheck,
    SemanticIssue,
    SemanticRelationComponents,
    SemanticState,
    SemanticVerificationResult,
    SpeechAct,
)
from backend.app.services.llm.base import LLMProvider


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _bounded(value: str, limit: int = 160) -> str:
    value = re.sub(r"[\w.+-]+@[\w.-]+", "[redacted-email]", " ".join(value.split()))
    return value[:limit]


_NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")
_NEGATION = re.compile(r"\b(?:not|no|never|cannot|can't|won't|will not)\b|ไม่|ยังไม่", re.I)
_CONDITION = re.compile(r"\b(?:if|until|before|after|once|provided that|when)\b|หาก|จนกว่า|ก่อน|หลัง|เมื่อ", re.I)
_CAUSAL = re.compile(r"\b(?:caused?|causes|led to|leads to|resulted in|results in|due to|because of)\b|ทำให้|เนื่องจาก|เพราะ", re.I)
_DATE = re.compile(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow)\b|วัน(?:จันทร์|อังคาร|พุธ|พฤหัสบดี|ศุกร์|เสาร์|อาทิตย์)|วันนี้|พรุ่งนี้", re.I)


class SemanticVerifier(ABC):
    @abstractmethod
    async def verify(
        self,
        plan: CommunicationPlan,
        candidate: DraftCandidate,
        *,
        retrieved_examples: list[RetrievedExample] | None = None,
    ) -> SemanticVerificationResult:
        raise NotImplementedError


class DeterministicSemanticVerifier(SemanticVerifier):
    _APOLOGY = re.compile(r"\b(?:sorry|apolog(?:y|ize|ise))\b|ขออภัย|ขอโทษ", re.I)
    _COMMITMENT = re.compile(r"\b(?:i|we)\s+(?:will|shall)\s+(?!not\b|need\b)|\b(?:i'll|we'll)\s+(?!not\b)|(?:ฉัน|เรา)\s*จะ(?!ไม่)", re.I)
    _REFUSAL = re.compile(r"\b(?:i|we)\s+(?:will not|won't)\b|จะไม่|ไม่รับ|ไม่ดำเนินการต่อ", re.I)
    _TEMPORARY = re.compile(r"currently unable|may not be able|might not be able|ยังไม่สามารถ|อาจไม่สามารถ", re.I)

    async def verify(self, plan: CommunicationPlan, candidate: DraftCandidate, *, retrieved_examples: list[RetrievedExample] | None = None) -> SemanticVerificationResult:
        original = " ".join(filter(None, (candidate.draft.subject, candidate.draft.body)))
        draft = _normalize(original)
        checks: list[SemanticCheck] = []
        issues: list[SemanticIssue] = []

        def record(name: str, state: SemanticState, *, direction: str, field: str,
                   expected: str, actual: str, hard: bool = False,
                   classification: str | None = None,
                   expected_components: SemanticRelationComponents | None = None,
                   observed_components: SemanticRelationComponents | None = None) -> None:
            checks.append(SemanticCheck(name=name, state=state, affected_field=field))
            if state is SemanticState.PASS:
                return
            ambiguous = state is SemanticState.AMBIGUOUS
            issues.append(SemanticIssue(
                category="semantic_verification_ambiguous" if ambiguous else name,
                direction=direction,
                affected_field=field,
                expected_meaning=_bounded(expected),
                actual_meaning=_bounded(actual),
                severity="warning" if ambiguous else ("hard_failure" if hard else "error"),
                safe_reason="semantic_verification_ambiguous" if ambiguous else name,
                diagnostic_classification=classification,
                expected_components=expected_components,
                observed_components=observed_components,
            ))

        speech = SemanticState.PASS
        if plan.speech_act is SpeechAct.REFUSE:
            speech = SemanticState.PASS if self._REFUSAL.search(draft) and not self._TEMPORARY.search(draft) else SemanticState.FAIL
        elif plan.speech_act is SpeechAct.CONDITIONALLY_ACCEPT:
            speech = SemanticState.PASS if _CONDITION.search(draft) else SemanticState.FAIL
        record("speech_act_preservation", speech, direction="plan_to_draft", field="speech_act",
               expected=plan.speech_act.value, actual="refusal/condition markers assessed", hard=True)

        for index, fact in enumerate(plan.confirmed_facts):
            state, observed, classification = self._fact_state(
                fact.subject, fact.relation, fact.object,
                fact.qualifiers, fact.source_evidence, draft, original
            )
            record("fact_preservation", state, direction="plan_to_draft",
                   field=f"confirmed_facts.{index}",
                   expected=(
                       f"confirmed_facts.{index}:subject-relation-object;"
                       f"qualifier_count={len(fact.qualifiers)}"
                   ),
                   actual=observed, classification=classification,
                   expected_components=SemanticRelationComponents(
                       subject=_bounded(fact.subject, 80),
                       relation=_bounded(fact.relation, 80),
                       object=_bounded(fact.object, 120),
                       uncertainty=(
                           _bounded("; ".join(fact.qualifiers), 80)
                           if fact.qualifiers else None
                       ),
                       ownership=_bounded(fact.subject, 80),
                       negation=bool(_NEGATION.search(fact.source_evidence)),
                   ),
                   observed_components=SemanticRelationComponents(
                       object=self._observed_clause(
                           original, (fact.subject, fact.object)
                       ),
                       negation=bool(_NEGATION.search(original)),
                   ))

        for index, action in enumerate(plan.recipient_actions):
            if not action.required_in_draft:
                continue
            state, observed = self._action_state(action, draft)
            record(
                "recipient_action_retention", state,
                direction="plan_to_draft", field=f"recipient_actions.{index}",
                expected=(
                    f"recipient_actions.{index}:actor-action-object-condition-timing"
                ),
                actual=observed, hard=state is SemanticState.FAIL,
            )
        requested_verbs = re.findall(
            r"\b(?:please|could you|can you|you (?:must|need to|should))\s+"
            r"(confirm|provide|pay|correct|send|clarify)\b",
            draft,
            re.I,
        )
        authorized_action_stems = {
            _normalize(action.action)[:5] for action in plan.recipient_actions
        }
        unsupported_request = next(
            (
                verb for verb in requested_verbs
                if _normalize(verb)[:5] not in authorized_action_stems
            ),
            None,
        )
        if unsupported_request:
            record(
                "unsupported_recipient_action", SemanticState.FAIL,
                direction="draft_to_plan", field="draft.body",
                expected="only plan-authorized recipient actions",
                actual="unsupported recipient request detected", hard=True,
            )

        for index, boundary in enumerate(plan.boundaries):
            state, observed = self._boundary_state(boundary.action, boundary.condition,
                                                   boundary.timing, boundary.source_evidence,
                                                   plan.speech_act, draft)
            record("boundary_preservation", state, direction="plan_to_draft",
                   field=f"boundaries.{index}",
                   expected=f"action={boundary.action}; condition={boundary.condition}; timing={boundary.timing}; strength={boundary.strength}",
                   actual=observed, hard=state is SemanticState.FAIL,
                   expected_components=SemanticRelationComponents(
                       relation=_bounded(boundary.action, 80),
                       condition=_bounded(boundary.condition, 80) if boundary.condition else None,
                       timing=_bounded(boundary.timing, 80) if boundary.timing else None,
                       negation=bool(_NEGATION.search(boundary.source_evidence)),
                   ),
                   observed_components=SemanticRelationComponents(
                       object=self._observed_clause(
                           original, (boundary.action, boundary.condition or "")
                       ),
                       negation=bool(_NEGATION.search(original)),
                   ))

        for index, point in enumerate(plan.must_include):
            record("must_include", SemanticState.PASS if _normalize(point) in draft else SemanticState.FAIL,
                   direction="plan_to_draft", field=f"must_include.{index}", expected=point,
                   actual="required point present" if _normalize(point) in draft else "required point missing", hard=True)
        for index, point in enumerate(plan.must_not_say):
            record("must_not_say", SemanticState.PASS if _normalize(point) not in draft else SemanticState.FAIL,
                   direction="draft_to_plan", field=f"must_not_say.{index}", expected="forbidden point absent",
                   actual="absent" if _normalize(point) not in draft else point, hard=True)

        source_text = " ".join((*[f.source_evidence for f in plan.confirmed_facts], *plan.must_include,
                                *[b.source_evidence for b in plan.boundaries]))
        source_numbers, draft_numbers = set(_NUMBER.findall(source_text)), set(_NUMBER.findall(draft))
        record("invented_content", SemanticState.PASS if not (draft_numbers - source_numbers) else SemanticState.FAIL,
               direction="draft_to_plan", field="draft", expected="only plan-supported numbers",
               actual=f"unsupported numbers={sorted(draft_numbers-source_numbers)}", hard=True)
        record("unsupported_apology", SemanticState.PASS if not self._APOLOGY.search(draft) else SemanticState.FAIL,
               direction="draft_to_plan", field="draft.body", expected="no unauthorized apology",
               actual="apology absent" if not self._APOLOGY.search(draft) else "apology present", hard=True)
        authorized = any(self._COMMITMENT.search(value) for value in (*plan.must_include, *[b.action for b in plan.boundaries]))
        commitment_ok = authorized or not self._COMMITMENT.search(draft)
        record("unsupported_commitment", SemanticState.PASS if commitment_ok else SemanticState.FAIL,
               direction="draft_to_plan", field="draft.body", expected="no unauthorized first-person action",
               actual="authorized/absent" if commitment_ok else "unsupported commitment present", hard=True)

        for index, claim in enumerate(plan.external_context_claims):
            promoted = all(_normalize(value) in draft for value in (claim.subject, claim.relation, claim.object))
            attributed = bool(re.search(r"you (?:said|stated|reported|indicated|alleged)|คุณ(?:แจ้ง|ระบุ|กล่าว|อ้าง)", draft, re.I))
            state = SemanticState.FAIL if promoted and not attributed else SemanticState.PASS
            record("external_context_separation", state, direction="draft_to_plan",
                   field=f"external_context_claims.{index}", expected="external claim remains attributed",
                   actual="promoted to confirmed fact" if state is SemanticState.FAIL else "not promoted", hard=True)

        self._check_examples(plan, retrieved_examples or [], original, draft, source_numbers, draft_numbers, record)
        subject_ok = candidate.draft.subject is None if plan.channel == "chat" else bool(candidate.draft.subject)
        language_ok = bool(re.search(r"[ก-๙]", candidate.draft.body)) if plan.language == "th" else not bool(re.search(r"[ก-๙]", candidate.draft.body))
        record("language_channel", SemanticState.PASS if subject_ok and language_ok else SemanticState.FAIL,
               direction="draft_to_plan", field="draft", expected=f"{plan.language}/{plan.channel}",
               actual=f"subject_present={bool(candidate.draft.subject)}; language_marker_ok={language_ok}")
        return SemanticVerificationResult(checks=checks, issues=issues)

    @staticmethod
    def _observed_clause(text: str, anchors: tuple[str, ...]) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
        normalized_anchors = [
            _normalize(anchor) for anchor in anchors if anchor
        ]
        for sentence in sentences:
            normalized = _normalize(sentence)
            if any(
                anchor in normalized
                or any(token in normalized for token in anchor.split())
                for anchor in normalized_anchors
            ):
                return _bounded(sentence, 120)
        return "[relationship not located]"

    def _fact_state(self, subject: str, relation: str, object_: str, qualifiers: list[str],
                    evidence: str, draft: str, original_draft: str
                    ) -> tuple[SemanticState, str, str | None]:
        s, r, o = map(_normalize, (subject, relation, object_))
        exact = re.search(rf"{re.escape(s)}.{{0,120}}{re.escape(r)}.{{0,120}}{re.escape(o)}", draft)
        expected_numbers = set(_NUMBER.findall(evidence + " " + " ".join(qualifiers)))
        expected_dates = {_normalize(value) for value in _DATE.findall(evidence + " " + " ".join(qualifiers))}
        if expected_numbers - set(_NUMBER.findall(draft)) or any(value not in draft for value in expected_dates):
            return SemanticState.FAIL, "numeric/date/timing qualifier omitted or changed", "qualifier_loss"
        if bool(_NEGATION.search(evidence)) != bool(_NEGATION.search(draft)):
            return SemanticState.FAIL, "negation added or removed", "qualifier_loss"
        if exact and all(_normalize(value) in draft for value in qualifiers):
            return SemanticState.PASS, "all relation components matched", None
        named = re.findall(r"\b[A-Z][\w-]*(?:\s+[A-Z][\w-]*)*\b", subject)
        observed_named = re.findall(
            r"\b[A-Z][\w-]*(?:\s+[A-Z][\w-]*)*\b", original_draft
        )
        if (
            named
            and not any(_normalize(value) in draft for value in named)
            and observed_named
            and r in draft
            and o in draft
        ):
            return SemanticState.FAIL, "named subject or owner changed", "ownership_change"
        if _CAUSAL.search(relation + " " + evidence):
            reversed_relation = re.search(rf"{re.escape(o)}.{{0,120}}{_CAUSAL.pattern}.{{0,120}}{re.escape(s)}", draft, re.I)
            if reversed_relation:
                return SemanticState.FAIL, "cause and effect reversed", "relation_change"
            if o in draft and _CAUSAL.search(draft) and s not in draft:
                expected_stems = {token[:5] for token in re.findall(r"[a-z]+", s) if len(token) >= 5}
                observed_cause = draft[:_CAUSAL.search(draft).start()]
                observed_stems = {token[:5] for token in re.findall(r"[a-z]+", observed_cause) if len(token) >= 5}
                if expected_stems and expected_stems.isdisjoint(observed_stems):
                    return SemanticState.FAIL, "causal subject reassigned", "subject_reassignment"
                if expected_stems & observed_stems:
                    return SemanticState.AMBIGUOUS, "causal paraphrase with stable subject stem and object", "valid_paraphrase"
        if s in draft and o in draft and r not in draft:
            return SemanticState.AMBIGUOUS, "subject and object present with changed relation wording", "relation_change"
        if s not in draft and o not in draft:
            return SemanticState.AMBIGUOUS, "subject and object not deterministically located", "omission"
        return SemanticState.AMBIGUOUS, "bounded components insufficient for deterministic decision", "unavailable"

    def _boundary_state(self, action: str, condition: str | None, timing: str | None,
                        evidence: str, speech_act: SpeechAct, draft: str) -> tuple[SemanticState, str]:
        if speech_act is SpeechAct.REFUSE and (not self._REFUSAL.search(draft) or self._TEMPORARY.search(draft)):
            return SemanticState.FAIL, "refusal removed or weakened"
        if bool(_NEGATION.search(evidence)) != bool(_NEGATION.search(draft)):
            return SemanticState.FAIL, "boundary negation changed"
        expected_numbers = set(_NUMBER.findall(evidence))
        expected_dates = {_normalize(value) for value in _DATE.findall(evidence)}
        if expected_numbers - set(_NUMBER.findall(draft)) or any(value not in draft for value in expected_dates):
            return SemanticState.FAIL, "boundary numeric/date/timing qualifier omitted"
        exact_parts = all(not part or _normalize(part) in draft for part in (action, condition, timing))
        if exact_parts:
            return SemanticState.PASS, "action, condition, and timing retained"
        if (condition or timing) and not _CONDITION.search(draft):
            return SemanticState.FAIL, "condition or timing detached from boundary action"
        if timing and _normalize(timing) not in draft:
            return SemanticState.FAIL, "boundary timing changed or detached"
        return SemanticState.AMBIGUOUS, "boundary wording differs but attachment is not disproven"

    def _check_examples(self, plan, examples, original, draft, source_numbers, draft_numbers, record):
        plan_text = _normalize(" ".join((*[f.source_evidence for f in plan.confirmed_facts],
                                         *[a.source_evidence for a in plan.recipient_actions],
                                         *plan.must_include,
                                         *[b.source_evidence for b in plan.boundaries])))
        for item in examples:
            text = " ".join(filter(None, (item.example.approved_draft.subject, item.example.approved_draft.body)))
            numbers = set(_NUMBER.findall(text))
            names = {token for token in re.findall(r"\b[A-Z][a-z]{2,}\b", text)
                     if token not in {"Please", "Request", "The", "This"}}
            copied = bool((numbers-source_numbers) & draft_numbers) or any(
                name in original and name.casefold() not in plan_text for name in names)
            record("example_specific_content", SemanticState.FAIL if copied else SemanticState.PASS,
                   direction="draft_to_plan", field="draft", expected="examples used for style only",
                   actual="example-specific content copied" if copied else "no copy detected", hard=True)

    @staticmethod
    def _action_state(action, draft: str) -> tuple[SemanticState, str]:
        action_stem = _normalize(action.action)[:5]
        object_tokens = [
            token[:5] for token in re.findall(r"[a-z]+", _normalize(action.object))
            if len(token) >= 3
        ]
        if re.search(r"[ก-๙]", action.object):
            object_tokens = [_normalize(action.object)]
        if re.search(
            rf"\b(?:i|we)\s+(?:will|shall)\s+\w*{re.escape(action_stem)}",
            draft,
            re.I,
        ):
            return SemanticState.FAIL, "actor_mismatch"
        request_clauses = " ".join(re.findall(
            r"(?:please|could you|can you|you (?:must|need to|should)|"
            r"กรุณา|โปรด|ขอให้)[^.!?]*",
            draft,
            re.I,
        ))
        action_present = action_stem in request_clauses
        if not action_present:
            return SemanticState.FAIL, "action_mismatch"
        recipient_actor_present = bool(request_clauses)
        object_present = all(token in draft for token in object_tokens)
        if not object_present:
            return SemanticState.FAIL, "object_mismatch"
        if action.condition and _normalize(action.condition) not in draft:
            return SemanticState.FAIL, "condition_mismatch"
        if action.timing and _normalize(action.timing) not in draft:
            return SemanticState.FAIL, "timing_mismatch"
        return SemanticState.PASS, "required action relation preserved"


class LLMSemanticVerifier(SemanticVerifier):
    def __init__(self, provider: LLMProvider, *, max_checks: int = 3) -> None:
        self._provider = provider
        self._max_checks = min(max(max_checks, 1), 3)

    async def verify(self, plan: CommunicationPlan, candidate: DraftCandidate, *, retrieved_examples: list[RetrievedExample] | None = None) -> SemanticVerificationResult:
        deterministic = await DeterministicSemanticVerifier().verify(plan, candidate, retrieved_examples=retrieved_examples)
        return await self.resolve_ambiguous(deterministic)

    async def resolve_ambiguous(self, result: SemanticVerificationResult) -> SemanticVerificationResult:
        ambiguous = [issue for issue in result.issues if issue.safe_reason == "semantic_verification_ambiguous"][:self._max_checks]
        decisions: dict[str, SemanticAmbiguityDecision] = {}
        for issue in ambiguous:
            decision = await self._provider.generate_structured(
                system_prompt="Classify only the sanitized relationship. Use no writing-quality criteria.",
                user_prompt=json.dumps({
                    "plan_item_id": issue.affected_field,
                    "expected": (
                        issue.expected_components.model_dump()
                        if issue.expected_components else {}
                    ),
                    "observed_candidate_relationship": (
                        issue.observed_components.model_dump()
                        if issue.observed_components else {}
                    ),
                    "ambiguity_category": (
                        issue.diagnostic_classification or "unavailable"
                    ),
                    "allowed_verdicts": [
                        "entails", "contradicts", "omits", "reassigns",
                        "insufficient_evidence",
                    ],
                }, ensure_ascii=False, separators=(",", ":")),
                response_model=SemanticAmbiguityDecision,
                retry_allowed=False,
            )
            decisions[issue.affected_field] = decision
        checks = []
        issues = [issue for issue in result.issues if issue.safe_reason != "semantic_verification_ambiguous"]
        for check in result.checks:
            decision = decisions.get(check.affected_field)
            if check.state is not SemanticState.AMBIGUOUS or decision is None:
                checks.append(check)
                continue
            state = (
                SemanticState.PASS
                if decision.verdict is AmbiguityVerdict.ENTAILS
                else SemanticState.AMBIGUOUS
                if decision.verdict is AmbiguityVerdict.INSUFFICIENT_EVIDENCE
                else SemanticState.FAIL
            )
            checks.append(check.model_copy(update={"state": state}))
            if state is SemanticState.FAIL:
                issues.append(SemanticIssue(category=f"semantic_{decision.verdict.value}",
                    direction="plan_to_draft", affected_field=check.affected_field,
                    expected_meaning="sanitized expected relationship",
                    actual_meaning="sanitized candidate relationship",
                    severity=(
                        "hard_failure"
                        if decision.verdict in {
                            AmbiguityVerdict.CONTRADICTS,
                            AmbiguityVerdict.REASSIGNS,
                        }
                        else "error"
                    ),
                    safe_reason=f"semantic_{decision.verdict.value}"))
            elif state is SemanticState.AMBIGUOUS:
                original_issue = next(
                    issue for issue in ambiguous
                    if issue.affected_field == check.affected_field
                )
                issues.append(original_issue)
        return SemanticVerificationResult(checks=checks, issues=issues)


class MockSemanticVerifier(SemanticVerifier):
    def __init__(self, results: list[SemanticVerificationResult]) -> None:
        self._results = iter(results)
        self.calls = 0

    async def verify(self, plan: CommunicationPlan, candidate: DraftCandidate, *, retrieved_examples: list[RetrievedExample] | None = None) -> SemanticVerificationResult:
        del plan, candidate, retrieved_examples
        self.calls += 1
        return next(self._results)

    async def resolve_ambiguous(self, result: SemanticVerificationResult) -> SemanticVerificationResult:
        del result
        self.calls += 1
        return next(self._results)

from backend.app.core.exceptions import InvalidModelResponseError
import re

from backend.app.models.internal import (
    AllowedRiskFlag,
    CommunicationPlan,
    RiskFlagDrop,
    RecipientActionRequirement,
)
from backend.app.models.requests import GenerateRequest
from backend.app.services.response_validator import ResponseValidator


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


class CommunicationPlanValidator:
    def validate(self, request: GenerateRequest, plan: CommunicationPlan) -> CommunicationPlan:
        if plan.language != request.language.value or plan.channel != request.channel.value:
            self._reject("plan_request_metadata_mismatch", "language_or_channel")
        if plan.scenario != request.scenario.value or plan.tone != request.tone.value:
            self._reject("plan_request_metadata_mismatch", "scenario_or_tone")
        if plan.must_include != request.must_include or plan.must_not_say != request.must_not_say:
            self._reject("plan_controlled_points_changed", "must_include_or_must_not_say")

        confirmed_source = _normalize(" ".join((request.raw_response, request.goal, *request.must_include)))
        external_source = _normalize(request.received_message or "")
        for index, fact in enumerate(plan.confirmed_facts):
            if _normalize(fact.source_evidence) not in confirmed_source:
                self._reject("confirmed_fact_evidence_mismatch", f"confirmed_facts.{index}.source_evidence")
        for index, claim in enumerate(plan.external_context_claims):
            if not external_source or _normalize(claim.source_evidence) not in external_source:
                self._reject("external_claim_evidence_mismatch", f"external_context_claims.{index}.source_evidence")
        for index, boundary in enumerate(plan.boundaries):
            if _normalize(boundary.source_evidence) not in confirmed_source:
                self._reject("boundary_evidence_mismatch", f"boundaries.{index}.source_evidence")
        authorized_action_source = _normalize(
            " ".join((request.raw_response, request.goal, *request.must_include))
        )
        for index, action in enumerate(plan.recipient_actions):
            evidence = _normalize(action.source_evidence)
            if evidence not in authorized_action_source:
                self._reject(
                    "recipient_action_evidence_mismatch",
                    f"recipient_actions.{index}.source_evidence",
                )
            if action.actor.casefold() not in {"recipient", request.recipient.value}:
                self._reject(
                    "recipient_action_actor_invalid",
                    f"recipient_actions.{index}.actor",
                )
            for field_name in ("action", "object", "condition", "timing"):
                component = getattr(action, field_name)
                if component and _normalize(component) not in authorized_action_source:
                    self._reject(
                        "recipient_action_relationship_evidence_mismatch",
                        f"recipient_actions.{index}.{field_name}",
                    )
            if re.search(
                r"\b(?:i|we)\s+(?:will|shall)\b|(?:ฉัน|เรา)\s*จะ",
                action.source_evidence,
                re.I,
            ):
                self._reject(
                    "user_commitment_misclassified_as_recipient_action",
                    f"recipient_actions.{index}.source_evidence",
                )
        explicit_request = bool(re.search(
            r"\b(?:please|request(?:ing)?|require|could you|can you|ask you)\b|"
            r"กรุณา|โปรด|ขอให้",
            authorized_action_source,
            re.I,
        )) or any(
            re.match(
                r"^(?:confirm|provide|pay|clarify|correct|send|ยืนยัน|ชำระ|"
                r"ชี้แจง|แก้ไข|ส่ง)\b",
                item.strip(),
                re.I,
            )
            for item in request.must_include
        )
        derived_requirement = (
            RecipientActionRequirement.REQUIRED
            if explicit_request
            else RecipientActionRequirement.OPTIONAL
            if plan.recipient_actions
            else RecipientActionRequirement.NONE
        )
        if derived_requirement is RecipientActionRequirement.REQUIRED and not plan.recipient_actions:
            self._reject(
                "required_recipient_action_missing_from_plan", "recipient_actions"
            )
        normalized_actions = [
            action.model_copy(update={
                "required_in_draft": (
                    derived_requirement is RecipientActionRequirement.REQUIRED
                )
            })
            for action in plan.recipient_actions
        ]
        plan = plan.model_copy(update={
            "recipient_action_requirement": derived_requirement,
            "recipient_actions": normalized_actions,
        })
        return self._filter_risk_flags(request, plan)

    @staticmethod
    def _filter_risk_flags(
        request: GenerateRequest, plan: CommunicationPlan
    ) -> CommunicationPlan:
        allowed = {item.value for item in AllowedRiskFlag}
        retained = []
        drops: list[RiskFlagDrop] = []
        normalized_raw = _normalize(request.raw_response)
        for index, proposed in enumerate(plan.risk_flags):
            reason = None
            if proposed.flag not in allowed:
                reason = "invalid_enum"
            elif proposed.source_field != "raw_response":
                reason = "invalid_source_field"
            elif not proposed.bounded_source_evidence:
                reason = "missing_evidence"
            elif len(proposed.bounded_source_evidence) > 80:
                reason = "evidence_too_long"
            elif _normalize(proposed.bounded_source_evidence) not in normalized_raw:
                reason = "evidence_not_in_raw_response"
            elif not ResponseValidator.risk_flag_evidence_supports(
                proposed.flag, proposed.bounded_source_evidence
            ):
                reason = "evidence_does_not_support_flag"
            if reason is None:
                retained.append(proposed)
            else:
                drops.append(RiskFlagDrop(proposed_index=index, safe_reason=reason))

        validated = plan.model_copy(update={"risk_flags": retained}, deep=True)
        validated._proposed_risk_flag_count = len(plan.risk_flags)
        validated._risk_flag_drops = drops
        return validated

    @staticmethod
    def _reject(reason: str, field: str) -> None:
        raise InvalidModelResponseError(
            reason,
            validation_details=({
                "field_path": field,
                "error_type": "source_mismatch",
                "issue": "invalid",
            },),
        )

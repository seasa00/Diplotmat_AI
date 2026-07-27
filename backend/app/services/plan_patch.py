from dataclasses import dataclass
from typing import Any

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.internal import CommunicationPlan, PlanPatch
from backend.app.models.requests import GenerateRequest
from backend.app.services.communication_plan_validator import CommunicationPlanValidator


@dataclass(frozen=True)
class PlanPatchResult:
    plan: CommunicationPlan
    changed_paths: tuple[str, ...]
    preserved_paths: tuple[str, ...]


class PlanPatchService:
    """Apply one field-scoped patch without regenerating valid plan content."""

    def __init__(self, validator: CommunicationPlanValidator) -> None:
        self._validator = validator

    def apply(
        self,
        request: GenerateRequest,
        plan: CommunicationPlan,
        patch: PlanPatch,
        *,
        allowed_target: str,
    ) -> PlanPatchResult:
        if patch.target_field != allowed_target:
            self._reject("plan_patch_unrelated_field", patch.target_field)
        self._validate_evidence(request, patch)

        original = plan.model_dump(mode="python")
        merged = plan.model_dump(mode="python")
        parts = patch.target_field.split(".")
        parent, key = self._resolve_parent(merged, parts)
        if patch.operation == "replace":
            self._set(parent, key, patch.replacement_value)
        elif patch.operation == "remove":
            self._remove(parent, key)
        else:
            self._add(parent, key, patch.replacement_value)

        try:
            candidate = CommunicationPlan.model_validate(merged)
        except Exception:
            self._reject("plan_patch_schema_invalid", patch.target_field)
        validated = self._validator.validate(request, candidate)

        root = parts[0]
        preserved = tuple(
            field for field in original
            if field != root and original[field] == merged[field]
        )
        if len(preserved) != len(original) - 1:
            self._reject("plan_patch_modified_unrelated_field", patch.target_field)
        return PlanPatchResult(
            plan=validated,
            changed_paths=(patch.target_field,),
            preserved_paths=preserved,
        )

    @staticmethod
    def _validate_evidence(request: GenerateRequest, patch: PlanPatch) -> None:
        evidence = " ".join(patch.source_evidence.casefold().split())
        if patch.target_field.startswith("external_context_claims"):
            authorized = " ".join((request.received_message or "").casefold().split())
        else:
            authorized = " ".join(
                " ".join((request.raw_response, request.goal, *request.must_include))
                .casefold().split()
            )
        if not evidence or evidence not in authorized:
            PlanPatchService._reject(
                "plan_patch_evidence_mismatch", patch.target_field
            )

    @staticmethod
    def _resolve_parent(data: Any, parts: list[str]) -> tuple[Any, str]:
        current = data
        try:
            for part in parts[:-1]:
                current = current[int(part)] if isinstance(current, list) else current[part]
        except (KeyError, IndexError, TypeError, ValueError):
            PlanPatchService._reject("plan_patch_target_invalid", ".".join(parts))
        return current, parts[-1]

    @staticmethod
    def _set(parent: Any, key: str, value: Any) -> None:
        try:
            if isinstance(parent, list):
                parent[int(key)] = value
            else:
                parent[key] = value
        except (KeyError, IndexError, TypeError, ValueError):
            PlanPatchService._reject("plan_patch_target_invalid", key)

    @staticmethod
    def _remove(parent: Any, key: str) -> None:
        try:
            if isinstance(parent, list):
                parent.pop(int(key))
            else:
                parent.pop(key)
        except (KeyError, IndexError, TypeError, ValueError):
            PlanPatchService._reject("plan_patch_target_invalid", key)

    @staticmethod
    def _add(parent: Any, key: str, value: Any) -> None:
        try:
            target = parent[int(key)] if isinstance(parent, list) else parent[key]
            if not isinstance(target, list):
                PlanPatchService._reject("plan_patch_add_target_not_list", key)
            values = value if isinstance(value, list) else [value]
            target.extend(values)
        except (KeyError, IndexError, TypeError, ValueError):
            PlanPatchService._reject("plan_patch_target_invalid", key)

    @staticmethod
    def _reject(reason: str, field: str) -> None:
        raise InvalidModelResponseError(
            reason,
            validation_details=({
                "field_path": field,
                "error_type": "plan_patch",
                "issue": "invalid",
            },),
        )

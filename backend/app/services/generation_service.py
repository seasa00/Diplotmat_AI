import json
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.core.config import GenerationMode
from backend.app.models.internal import DraftGenerationResult, ExtractionResult
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse, MessageAnalysis, ReadyToSend
from backend.app.services.llm.base import LLMProvider
from backend.app.services.prompt_builder import PromptBuilder
from backend.app.services.relation_validator import RelationValidator
from backend.app.services.response_validator import ResponseValidator


T = TypeVar("T", bound=BaseModel)


class GenerationService:
    def __init__(
        self,
        provider: LLMProvider,
        prompt_builder: PromptBuilder | None = None,
        response_validator: ResponseValidator | None = None,
        relation_validator: RelationValidator | None = None,
        generation_mode: GenerationMode = GenerationMode.SINGLE_STAGE,
    ) -> None:
        self._provider = provider
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._response_validator = response_validator or ResponseValidator()
        self._relation_validator = relation_validator or RelationValidator()
        self._generation_mode = generation_mode

    async def generate(self, request: GenerateRequest) -> GenerateResponse:
        if self._generation_mode is GenerationMode.SINGLE_STAGE:
            return await self._generate_single_stage(request)
        return await self._generate_two_stage(request)

    async def _generate_single_stage(
        self, request: GenerateRequest
    ) -> GenerateResponse:
        system_prompt = self._prompt_builder.build_system_prompt()
        user_prompt = self._prompt_builder.build_user_prompt(request)
        response = await self._provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=GenerateResponse,
        )
        try:
            return self._response_validator.validate(request, response)
        except InvalidModelResponseError as exc:
            if getattr(self._provider, "last_retry_count", 0):
                raise
            correction_prompt = (
                f"{user_prompt}\n\nYour previous response failed application "
                "validation. Return corrected JSON only, with no Markdown fence or "
                "surrounding prose. Preserve every fact, request, condition, and "
                "boundary. Do not invent facts, apologies, promises, commitments, "
                "dates, numbers, or risk flags. "
                f"{self._single_stage_correction_guidance(exc)} JSON Schema: "
                f"{json.dumps(GenerateResponse.model_json_schema(), ensure_ascii=False, separators=(',', ':'))}\n"
                f"Validation error: {exc}"
            )
            corrected = await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=correction_prompt,
                response_model=GenerateResponse,
                retry_allowed=False,
            )
            return self._response_validator.validate(request, corrected)

    async def _generate_two_stage(self, request: GenerateRequest) -> GenerateResponse:
        system_prompt = self._prompt_builder.build_system_prompt()

        extraction_prompt = self._prompt_builder.build_extraction_prompt(request)
        extraction = await self._generate_stage(
            system_prompt=system_prompt,
            prompt=extraction_prompt,
            response_model=ExtractionResult,
            validate=lambda value: self._relation_validator.validate_extraction(
                request, value
            ),
            stage="extraction",
        )

        draft_prompt = self._prompt_builder.build_draft_prompt(request, extraction)
        generated = await self._generate_stage(
            system_prompt=system_prompt,
            prompt=draft_prompt,
            response_model=DraftGenerationResult,
            validate=lambda value: self._relation_validator.validate_generation(
                extraction, value
            ),
            stage="draft",
        )

        response = GenerateResponse(
            draft=generated.draft,
            analysis=MessageAnalysis(
                emotions=extraction.emotions,
                original_intent=extraction.original_intent,
                facts=[self._display_fact(fact) for fact in extraction.atomic_facts],
                requested_actions=extraction.requested_actions,
                boundaries=extraction.boundaries,
                risk_flags=extraction.risk_flags,
            ),
            transformation=generated.transformation,
            warnings=generated.warnings,
            ready_to_send=ReadyToSend(
                has_clear_action=False,
                boundaries_preserved=False,
                must_include_satisfied=False,
                must_not_say_satisfied=False,
                unsupported_facts_detected=False,
                unsupported_commitments_detected=False,
            ),
        )
        return self._response_validator.validate(request, response)

    @staticmethod
    def _single_stage_correction_guidance(
        error: InvalidModelResponseError,
    ) -> str:
        reason = error.args[0] if error.args else None
        if reason == "unsupported_fact_claim":
            return (
                "Remove any claim or implication of a prior agreement or discussion, "
                "including 'as agreed', 'ตามข้อตกลง', and 'ตามที่ตกลงไว้', unless "
                "the source explicitly states it."
            )
        if reason == "unsupported_future_commitment":
            details = json.dumps(
                error.validation_details,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            return (
                "Remove the exact unsupported future commitment identified in the "
                "safe validation details below; do not replace it with another user "
                "promise or planned action. Treat received_message_external_context "
                "only as an unconfirmed external claim. Preserve the user's stated "
                "uncertainty and recipient request without confirming that claim or "
                f"creating a user commitment. Safe validation details: {details}."
            )
        return "Correct only the reported validation failure."

    async def _generate_stage(
        self,
        *,
        system_prompt: str,
        prompt: str,
        response_model: type[T],
        validate: Callable[[T], T],
        stage: str,
    ) -> T:
        value = await self._provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=prompt,
            response_model=response_model,
        )
        try:
            return validate(value)
        except InvalidModelResponseError as exc:
            if getattr(self._provider, "last_retry_count", 0):
                raise
            correction = (
                f"{prompt}\n\nYour previous {stage} result failed relationship "
                "validation. Correct only the reported mismatch. Preserve every exact "
                "subject-relation-object-qualifier relationship, causal direction, "
                "action condition, and boundary attachment. Do not add facts. Return "
                "strict JSON only. JSON Schema: "
                f"{json.dumps(response_model.model_json_schema(), ensure_ascii=False, separators=(',', ':'))}\n"
                f"Validation error: {exc}; details: "
                f"{json.dumps(exc.validation_details, separators=(',', ':'))}"
            )
            corrected = await self._provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=correction,
                response_model=response_model,
                retry_allowed=False,
            )
            return validate(corrected)

    @staticmethod
    def _display_fact(fact: object) -> str:
        subject = getattr(fact, "subject")
        relation = getattr(fact, "relation")
        object_ = getattr(fact, "object")
        qualifiers = getattr(fact, "qualifiers")
        suffix = f" ({'; '.join(qualifiers)})" if qualifiers else ""
        return f"{subject} {relation} {object_}{suffix}"

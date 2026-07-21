import json

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.llm.base import LLMProvider
from backend.app.services.prompt_builder import PromptBuilder
from backend.app.services.response_validator import ResponseValidator


class GenerationService:
    def __init__(
        self,
        provider: LLMProvider,
        prompt_builder: PromptBuilder | None = None,
        response_validator: ResponseValidator | None = None,
    ) -> None:
        self._provider = provider
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._response_validator = response_validator or ResponseValidator()

    async def generate(self, request: GenerateRequest) -> GenerateResponse:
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
                f"{user_prompt}\n\n"
                "Your previous response failed application validation. Return corrected "
                "JSON only, with no Markdown fence or surrounding prose. Preserve every "
                "fact, request, condition, and boundary. Do not invent facts, apologies, "
                "promises, commitments, dates, numbers, or risk flags. "
                f"{self._correction_guidance(exc)} "
                "JSON Schema: "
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

    @staticmethod
    def _correction_guidance(error: InvalidModelResponseError) -> str:
        reason = error.args[0] if error.args else None
        if reason == "unsupported_fact_claim":
            return (
                "Remove any claim or implication of a prior agreement or discussion, "
                "including 'as agreed', 'ตามข้อตกลง', and 'ตามที่ตกลงไว้', "
                "unless the source explicitly states it."
            )
        return "Correct only the reported validation failure."

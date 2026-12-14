"""Opt-in offline/evaluation service; intentionally absent from the API factory."""
import json

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.edit_rewrite import EditPlanValidator, _has_hostility, _DATE_TIME
from backend.app.services.llm.base import LLMProvider
from backend.app.services.response_validator import ResponseValidator

SYSTEM_PROMPT = """You are a skilled workplace communication specialist.
Rewrite the whole message naturally, using contemporary workplace Thai or English
as selected. Understand the situation and relationship from context, distinguish
legitimate criticism from hostility, and choose a suitable communication strategy.
These instructions guide composition; do not output reasoning or a private analysis.
raw_response is the sole factual authority. received_message is context only.
Preserve all facts, actors, refusals, conditions, numbers, deadlines and requests.
Remove insults and hostility, while retaining criticism and firm boundaries.
Restructure sentences freely. Avoid bureaucratic phrasing, mechanical substitutions,
excessive politeness, and unnecessary apologies. Never invent causes, promises,
agreements, commitments, deadlines or facts. Do not accept blame for the user.
Soft is warm and tactful without weakening boundaries. Balanced is conversational,
clear and professional. Firm is concise and direct without aggression.
Use relationship-appropriate politeness without assuming gender or social status.
Return exactly GenerateResponse JSON. Subject is null for chat and concise for email.
Analysis fields contain only short source-grounded summaries, never reasoning.
Do not claim that automated checks guarantee safety. The result is a reviewable draft.
"""


class DirectRewriteExperiment:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    async def generate(self, request: GenerateRequest) -> GenerateResponse:
        response = await self.provider.generate_structured(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=json.dumps(request.model_dump(mode="json"), ensure_ascii=False),
            response_model=GenerateResponse,
            retry_allowed=False,
        )
        response = GenerateResponse.model_validate(response.model_dump())
        # Goals cannot authorize facts absent from the authoritative source.
        authoritative = request.model_copy(update={"goal": ""})
        response = ResponseValidator().validate(authoritative, response, action_required=False)
        validator = EditPlanValidator()
        draft = " ".join(filter(None, (response.draft.subject, response.draft.body)))
        if _has_hostility(draft):
            raise InvalidModelResponseError("direct_residual_hostility")
        if set(_DATE_TIME.findall(draft.casefold())) - set(_DATE_TIME.findall(request.raw_response.casefold())):
            raise InvalidModelResponseError("direct_unsupported_deadline")
        for values in validator._protected_values(authoritative, request.raw_response).values():
            for value in values:
                if validator._normalize(value) not in validator._normalize(draft):
                    raise InvalidModelResponseError("direct_protected_content_missing")
        # Summaries and readiness claims are model-authored, not semantic proof.
        response.warnings.append("Experimental rewrite. Review meaning and commitments before sending.")
        return response

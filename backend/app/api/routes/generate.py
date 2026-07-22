from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.factory import create_llm_provider
from backend.app.core.config import Settings


router = APIRouter()
_settings = Settings.from_env()
_generation_service = GenerationService(
    create_llm_provider(_settings), generation_mode=_settings.generation_mode
)


def get_generation_service() -> GenerationService:
    return _generation_service


@router.post("/generate", response_model=GenerateResponse)
async def generate_message(
    request: GenerateRequest,
    service: Annotated[GenerationService, Depends(get_generation_service)],
) -> GenerateResponse:
    return await service.generate(request)

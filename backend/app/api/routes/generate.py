from typing import Annotated
from dataclasses import replace
import unicodedata

from fastapi import APIRouter, Depends

from backend.app.models.requests import GenerateRequest
from backend.app.models.responses import GenerateResponse
from backend.app.core.exceptions import MustIncludeProvenanceError
from backend.app.services.generation_service import GenerationService
from backend.app.services.llm.factory import create_llm_provider
from backend.app.core.config import Settings
from backend.app.services.examples import (
    DeterministicExampleRetriever,
    JsonApprovedExampleRepository,
    MockExampleRetriever,
)
from backend.app.services.semantic_verifier import LLMSemanticVerifier


router = APIRouter()
_settings = Settings.from_env()
_provider = create_llm_provider(_settings)
_semantic_provider = (
    create_llm_provider(replace(_settings, llm_model=_settings.semantic_verifier_model))
    if _settings.enable_llm_semantic_verifier and _settings.semantic_verifier_model
    else _provider
)
_example_retriever = (
    DeterministicExampleRetriever(
        JsonApprovedExampleRepository(_settings.approved_examples_path)
    )
    if _settings.enable_approved_example_retrieval
    else MockExampleRetriever()
)
_generation_service = GenerationService(
    _provider,
    generation_mode=_settings.generation_mode,
    example_retriever=_example_retriever,
    candidate_count=_settings.draft_candidate_count,
    anchor_candidate_count=_settings.anchor_rewrite_candidate_count,
    llm_semantic_verifier=(
        LLMSemanticVerifier(_semantic_provider, max_checks=_settings.semantic_verifier_max_checks)
        if _settings.enable_llm_semantic_verifier
        else None
    ),
    enable_sanitized_evaluation_artifacts=_settings.enable_sanitized_evaluation_artifacts,
)


def get_generation_service() -> GenerationService:
    return _generation_service


def _normalized_for_provenance(value: str) -> str:
    """Normalize Unicode and whitespace for literal user-source matching."""
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _missing_must_include_items(request: GenerateRequest) -> list[str]:
    raw_response = _normalized_for_provenance(request.raw_response)
    return [
        item
        for item in request.must_include
        if (normalized_item := _normalized_for_provenance(item)) and normalized_item not in raw_response
    ]


@router.post("/generate", response_model=GenerateResponse)
async def generate_message(
    request: GenerateRequest,
    service: Annotated[GenerationService, Depends(get_generation_service)],
) -> GenerateResponse:
    missing_items = _missing_must_include_items(request)
    if missing_items:
        raise MustIncludeProvenanceError(missing_items)
    return await service.generate(request)

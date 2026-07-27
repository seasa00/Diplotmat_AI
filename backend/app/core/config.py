import os
from dataclasses import dataclass
from enum import Enum

from backend.app.core.exceptions import ConfigurationError


class GenerationMode(str, Enum):
    SINGLE_STAGE = "single_stage"
    TWO_STAGE = "two_stage"
    VERIFIED_PLAN_DRAFT = "verified_plan_draft"
    ANCHOR_REWRITE = "anchor_rewrite"
    EDIT_REWRITE = "edit_rewrite"


@dataclass(frozen=True)
class Settings:
    llm_provider: str = "mock"
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 1
    generation_mode: GenerationMode = GenerationMode.SINGLE_STAGE
    draft_candidate_count: int = 2
    anchor_rewrite_candidate_count: int = 1
    enable_approved_example_retrieval: bool = True
    approved_examples_path: str = "evaluation/approved-examples.json"
    enable_llm_semantic_verifier: bool = False
    semantic_verifier_model: str = ""
    semantic_verifier_max_checks: int = 3
    enable_sanitized_evaluation_artifacts: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        try:
            timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
            retries = int(os.getenv("LLM_MAX_RETRIES", "1"))
            candidate_count = int(os.getenv("DRAFT_CANDIDATE_COUNT", "2"))
            anchor_candidate_count = int(
                os.getenv("ANCHOR_REWRITE_CANDIDATE_COUNT", "1")
            )
            verifier_checks = int(os.getenv("SEMANTIC_VERIFIER_MAX_CHECKS", "3"))
        except ValueError as exc:
            raise ConfigurationError("Invalid numeric LLM configuration.") from exc

        if (
            timeout <= 0
            or retries < 0
            or not 1 <= candidate_count <= 3
            or not 1 <= anchor_candidate_count <= 2
            or not 1 <= verifier_checks <= 3
        ):
            raise ConfigurationError("Invalid LLM timeout or retry configuration.")

        def enabled(name: str, default: str) -> bool:
            value = os.getenv(name, default).strip().lower()
            if value not in {"true", "false"}:
                raise ConfigurationError(f"Invalid {name} configuration.")
            return value == "true"

        try:
            generation_mode = GenerationMode(
                os.getenv("GENERATION_MODE", "single_stage").strip().lower()
            )
        except ValueError as exc:
            raise ConfigurationError("Invalid GENERATION_MODE configuration.") from exc

        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower(),
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY") or None,
            openrouter_base_url=os.getenv(
                "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
            ).rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "gemini-2.5-flash"),
            llm_timeout_seconds=timeout,
            llm_max_retries=min(retries, 1),
            generation_mode=generation_mode,
            draft_candidate_count=candidate_count,
            anchor_rewrite_candidate_count=anchor_candidate_count,
            enable_approved_example_retrieval=enabled(
                "ENABLE_APPROVED_EXAMPLE_RETRIEVAL", "true"
            ),
            approved_examples_path=os.getenv(
                "APPROVED_EXAMPLES_PATH", "evaluation/approved-examples.json"
            ),
            enable_llm_semantic_verifier=enabled(
                "ENABLE_LLM_SEMANTIC_VERIFIER", "false"
            ),
            semantic_verifier_model=os.getenv("SEMANTIC_VERIFIER_MODEL", "").strip(),
            semantic_verifier_max_checks=verifier_checks,
            enable_sanitized_evaluation_artifacts=enabled(
                "ENABLE_SANITIZED_EVALUATION_ARTIFACTS", "false"
            ),
        )

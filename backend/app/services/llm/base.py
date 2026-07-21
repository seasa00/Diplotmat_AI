from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel


T = TypeVar("T", bound=BaseModel)


class LLMProvider(ABC):
    @property
    def last_retry_count(self) -> int:
        """Return retries used by the most recent generation call."""
        return 0

    @property
    @abstractmethod
    def selected_provider(self) -> str:
        """Return the provider identifier selected by the factory."""
        raise NotImplementedError

    @property
    @abstractmethod
    def selected_model(self) -> str | None:
        """Return the selected model, or None for providers without a model."""
        raise NotImplementedError

    @abstractmethod
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        retry_allowed: bool = True,
    ) -> T:
        """Generate and validate structured output using response_model."""
        raise NotImplementedError

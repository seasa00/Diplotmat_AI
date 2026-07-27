import json
from abc import ABC, abstractmethod
from pathlib import Path

from backend.app.models.examples import ApprovedExample, RetrievedExample
from backend.app.models.internal import CommunicationPlan


class ApprovedExampleRepository(ABC):
    @abstractmethod
    def list_approved(self) -> list[ApprovedExample]:
        raise NotImplementedError


class JsonApprovedExampleRepository(ApprovedExampleRepository):
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def list_approved(self) -> list[ApprovedExample]:
        values = json.loads(self._path.read_text(encoding="utf-8"))
        examples = [ApprovedExample.model_validate(value) for value in values]
        return [item for item in examples if item.approval_status == "approved"]


class ApprovedExampleSimilarity(ABC):
    @abstractmethod
    def score(self, plan: CommunicationPlan, example: ApprovedExample) -> float:
        raise NotImplementedError


class DeterministicMetadataSimilarity(ApprovedExampleSimilarity):
    def score(self, plan: CommunicationPlan, example: ApprovedExample) -> float:
        strength = plan.boundaries[0].strength if plan.boundaries else "none"
        return float(
            (example.boundary_strength == strength) * 2
            + (example.has_external_context == bool(plan.external_context_claims))
            + min(len(example.communication_plan.recipient_actions), len(plan.recipient_actions)) * 0.01
        )


class ExampleRetriever(ABC):
    @abstractmethod
    def retrieve(self, plan: CommunicationPlan, *, limit: int = 3) -> list[RetrievedExample]:
        raise NotImplementedError


class DeterministicExampleRetriever(ExampleRetriever):
    def __init__(
        self,
        repository: ApprovedExampleRepository,
        similarity: ApprovedExampleSimilarity | None = None,
    ) -> None:
        self._repository = repository
        self._similarity = similarity or DeterministicMetadataSimilarity()

    def retrieve(self, plan: CommunicationPlan, *, limit: int = 3) -> list[RetrievedExample]:
        maximum = min(max(limit, 0), 3)
        matches = [
            example
            for example in self._repository.list_approved()
            if example.language == plan.language
            and example.channel == plan.channel
            and example.scenario == plan.scenario
            and example.speech_act == plan.speech_act.value
        ]
        ranked = sorted(
            matches,
            key=lambda item: (-self._similarity.score(plan, item), item.id),
        )
        return [
            RetrievedExample(example=item, similarity_score=self._similarity.score(plan, item))
            for item in ranked[:maximum]
        ]


class MockExampleRetriever(ExampleRetriever):
    def __init__(self, examples: list[RetrievedExample] | None = None) -> None:
        self.examples = examples or []
        self.calls: list[CommunicationPlan] = []

    def retrieve(self, plan: CommunicationPlan, *, limit: int = 3) -> list[RetrievedExample]:
        self.calls.append(plan)
        return self.examples[: min(limit, 3)]

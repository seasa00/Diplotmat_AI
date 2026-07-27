from dataclasses import dataclass

from backend.app.models.internal import DraftCandidate, SemanticState, SemanticVerificationResult


@dataclass(frozen=True)
class CandidateAssessment:
    index: int
    candidate: DraftCandidate | None
    verification: SemanticVerificationResult
    application_valid: bool
    validation_reason: str | None = None
    failure_type: str | None = None
    llm_verified: bool = False

    @property
    def hard_failure(self) -> bool:
        return self.failure_type == "provider_structured_output_error" or not self.application_valid or self.verification.has_hard_failure


class CandidateRanker:
    PRIORITY = {
        "speech_act_preservation": 100,
        "fact_preservation": 80,
        "boundary_preservation": 70,
        "recipient_action_retention": 60,
        "must_include": 50,
        "invented_content": 40,
        "unsupported_commitment": 40,
        "unsupported_apology": 40,
        "language_channel": 20,
    }

    def passing(self, assessments: list[CandidateAssessment]) -> list[CandidateAssessment]:
        return [item for item in assessments if not item.hard_failure and item.verification.passed]

    def select(self, assessments: list[CandidateAssessment]) -> CandidateAssessment | None:
        passing = self.passing(assessments)
        if not passing:
            return None
        return max(passing, key=lambda item: (not item.llm_verified, self.score(item), -item.index))

    def closest(self, assessments: list[CandidateAssessment]) -> CandidateAssessment:
        return min(
            assessments,
            key=lambda item: (
                sum(issue.severity == "hard_failure" for issue in item.verification.issues),
                item.failure_type == "provider_structured_output_error",
                len(item.verification.issues),
                item.index,
            ),
        )

    def score(self, assessment: CandidateAssessment) -> tuple[int, int]:
        semantic = sum(
            self.PRIORITY.get(check.name, 10)
            for check in assessment.verification.checks
            if check.passed
        )
        additions_penalty = len(assessment.candidate.draft.body.split()) if assessment.candidate else 10_000
        return semantic, -additions_penalty

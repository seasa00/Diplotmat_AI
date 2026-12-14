import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.services.direct_rewrite_experiment import DirectRewriteExperiment
from backend.tests.test_response_validator import request, response


def test_direct_rewrite_accepts_whole_message_and_calls_once() -> None:
    generated = response(subject=None, body="Please clarify the requirements.")
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=generated))
    result = asyncio.run(DirectRewriteExperiment(provider).generate(
        request(raw_response="Please clarify the requirements.", channel="chat", goal="")
    ))
    assert result.draft.body == generated.draft.body
    assert result.warnings
    provider.generate_structured.assert_awaited_once()
    assert provider.generate_structured.await_args.kwargs["retry_allowed"] is False


@pytest.mark.parametrize("body", [
    "I apologize. Please clarify the requirements.",
    "Please clarify the requirements by Friday.",
    "Please clarify the requirements, idiot.",
    "I will clarify the requirements.",
])
def test_direct_rewrite_rejects_unsupported_or_hostile_output(body: str) -> None:
    provider = SimpleNamespace(generate_structured=AsyncMock(return_value=response(subject=None, body=body)))
    with pytest.raises(InvalidModelResponseError):
        asyncio.run(DirectRewriteExperiment(provider).generate(
            request(raw_response="Please clarify the requirements.", channel="chat", goal="")
        ))
    provider.generate_structured.assert_awaited_once()

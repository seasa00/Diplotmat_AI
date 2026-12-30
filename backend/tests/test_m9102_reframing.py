import asyncio
import json

import httpx

from backend.app.core.config import Settings
from evaluation.m9102_reframing import BASELINE, UNSEEN, evaluation_cases, run_evaluation


def test_evaluation_reuses_baseline_and_pairs_unseen_styles() -> None:
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    cases = evaluation_cases()
    assert len(cases) == 22
    assert [(name, request.model_dump(mode="json"), draft) for name, request, draft in cases[:16]] == [
        (item["case"], item["input"], item["raw_candidate"]) for item in baseline
    ]
    for name, fields in UNSEEN.items():
        variants = [request for case_id, request, _ in cases[16:] if case_id.startswith(name + "-")]
        assert [request.tone.value for request in variants] == ["soft", "balanced", "firm"]
        assert all(request.raw_response == fields["raw_response"] for request in variants)
        assert variants[0].model_dump(exclude={"tone"}) == variants[1].model_dump(exclude={"tone"})
        assert variants[0].model_dump(exclude={"tone"}) == variants[2].model_dump(exclude={"tone"})


def test_evaluation_captures_raw_accepted_rejected_and_malformed(tmp_path) -> None:
    accepted = ' {"draft":{"subject":null,"body":"ผมแก้ไปแล้ว 4 รอบครับ ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปที่ชัดเจน"}} '
    rejected = '{"draft":{"subject":"การแก้ไข","body":"ผมแก้ไปแล้ว 5 รอบครับ ผมจะไม่แก้ต่อจนกว่าจะได้ข้อสรุปที่ชัดเจน"}}'
    malformed = '{"draft":'
    candidates = iter([accepted, rejected, malformed] + [malformed] * 19)

    def mock_response(_request):
        content = next(candidates)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    output = tmp_path / "synthetic-results.jsonl"
    settings = Settings(llm_provider="openrouter", llm_model="google/gemini-2.5-flash-lite",
                        openrouter_api_key="offline-test")
    asyncio.run(run_evaluation(settings, output, transport=httpx.MockTransport(mock_response)))

    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 22
    assert all(row["calls"] == 1 for row in rows)
    assert [row["raw_candidates"] for row in rows[:3]] == [[accepted], [rejected], [malformed]]
    assert [row["status"] for row in rows[:3]] == ["accepted", "rejected", "rejected"]
    assert [row["reason"] for row in rows[1:3]] == ["direct_numeric_mismatch", "malformed_json"]

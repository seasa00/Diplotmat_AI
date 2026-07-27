# Current Milestone

## M2 — Experimental `edit_rewrite` structural core

Status: complete.

Changed files:

- `backend/app/models/internal.py`
- `backend/app/core/config.py`
- `backend/app/services/edit_rewrite.py`
- `backend/app/services/generation_service.py`
- `backend/app/services/prompt_builder.py`
- `backend/app/services/llm/mock.py`
- `backend/tests/test_edit_rewrite.py`

Test results: `backend/tests/test_edit_rewrite.py` (10 passed); complete
`backend/tests` suite passed (one existing FastAPI/TestClient deprecation warning).

Provider behavior: edit-rewrite uses one structured `EditPlan` call with retries
disabled; it performs no correction or fallback.

Next milestone: M3 safety validator (meaning-aware deletion eligibility and source-grounded safety checks).

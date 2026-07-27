# Current Milestone

## M3 — Source-grounded `edit_rewrite` safety validation

Status: complete.

Changed files:

- `backend/app/services/edit_rewrite.py`
- `backend/app/services/generation_service.py`
- `backend/tests/test_edit_rewrite.py`
- `docs/CURRENT_MILESTONE.md`

Test results: `backend/tests/test_edit_rewrite.py` (32 passed); complete
`backend/tests` suite passed (one existing FastAPI/TestClient deprecation warning).

Provider behavior: edit-rewrite uses one structured `EditPlan` call with retries
disabled; it performs no correction or fallback. Deterministic validation now
enforces DELETE eligibility, protected values, source-grounded replacements,
must-include/must-not-say, and received-message isolation.

Next milestone: M4 four-case smoke runner.

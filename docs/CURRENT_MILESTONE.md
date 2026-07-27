# Current Milestone

## M4 — Four-case live `edit_rewrite` smoke runner

Status: complete.

Changed files:

- `evaluation/edit_rewrite_smoke.py`
- `backend/tests/test_edit_rewrite_smoke.py`
- `docs/CURRENT_MILESTONE.md`

The runner reuses the four fixed synthetic cases, executes sequentially, records
sanitized measurements and exact OpenRouter usage cost after every case, and
continues after individual failures. It makes no application behavior changes.

Live smoke result: 4/4 valid responses, four provider calls, $0.0008257000
exact OpenRouter spend, and all acceptance-gate safety counters at zero.

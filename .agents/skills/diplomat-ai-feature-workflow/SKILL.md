---
name: diplomat-ai-feature-workflow
description: Implement Diplomat AI features as small, tested vertical slices while preserving intent, facts, boundaries, privacy, and provider-agnostic architecture.
---

# Diplomat AI Feature Workflow

1. Read `AGENTS.md` and inspect the existing implementation before editing.
2. Identify the smallest end-to-end change that satisfies the requested feature.
3. Preserve intent, explicit facts, requested actions, conditions, and boundaries.
4. Keep API routes thin, prompt construction isolated, and LLM access behind `LLMProvider`.
5. Validate all external model output and return safe, consistent application errors.
6. Add or update focused tests for changed behavior.
7. Run the relevant tests and checks, then report changed files, results, and limitations.

Do not modify unrelated files, invent product behavior, expose secrets, log raw messages in production, or claim unmeasured quality improvements.

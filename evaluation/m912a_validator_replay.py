"""Replay all M9.11 full outputs offline and score against its editorial review."""

import json
import re
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from backend.app.core.exceptions import InvalidModelResponseError
from backend.app.models.requests import GenerateRequest
from backend.app.services.direct_rewrite_experiment import StructuredDraft, validate_draft
from backend.app.services.llm.openrouter import OpenRouterProvider
from evaluation.m911a_model_comparison import (
    BASELINE_MODEL, BASELINE_PATH, GPT_MODEL, OpenAIStrictDraft,
)

ARTIFACTS = Path(__file__).resolve().parent
KEY_ROW = re.compile(r"^\| ([\w-]+) \| ([ABC]) \| (.*?) \|")
REVIEW_CASE = re.compile(r"^## ([\w-]+)$")
REVIEW_ROW = re.compile(r"^\| ([ABC]) \| (Faithful|Minor|Material) \| .*? \| (Yes|No|Partial) \|")
MODEL_NAMES = {
    "Qwen3.5 Flash": "qwen/qwen3.5-flash-02-23",
    "GPT-4.1 Mini": GPT_MODEL,
    "Gemini Flash-Lite (historical)": BASELINE_MODEL,
}


def review_labels():
    key = {}
    for line in (ARTIFACTS / "m911-full-answer-key.md").read_text().splitlines():
        if match := KEY_ROW.match(line):
            case, option, name = match.groups()
            key[case, option] = MODEL_NAMES[name]

    labels = {}
    for line in (ARTIFACTS / "m911-full-blinded-review.md").read_text().splitlines():
        if match := REVIEW_CASE.match(line):
            case = match[1]
        elif match := REVIEW_ROW.match(line):
            option, fidelity, professionalism = match.groups()
            if fidelity == "Material" or professionalism == "No":
                label = "material"
            elif fidelity == "Faithful" and professionalism == "Yes":
                label = "usable"
            else:
                label = "editorial_gray_area"
            labels[case, key[case, option]] = label
    return labels


def replay():
    baseline = json.loads(BASELINE_PATH.read_text())
    candidates = json.loads((ARTIFACTS / "m911-full-results.json").read_text())
    requests = {row["case"]: GenerateRequest.model_validate(row["input"]) for row in baseline}
    labels = review_labels()
    rows = []
    for row in [*baseline, *candidates]:
        case, model = row["case"], row["model"]
        raw, = row["raw_candidates"]
        if "payload" in row:
            choice, = row["payload"]["choices"]
            if raw != choice["message"]["content"]:
                raise ValueError("Raw candidate does not match the stored response envelope.")
        schema = OpenAIStrictDraft if model == GPT_MODEL else StructuredDraft
        before = None if row["status"] == "accepted" else row["reason"]
        try:
            draft = schema.model_validate_json(OpenRouterProvider._normalize_json_content(raw))
            validate_draft(requests[case], draft)
        except ValidationError:
            after = "schema_validation_failed"
        except InvalidModelResponseError as exc:
            after = str(exc)
        else:
            after = None
        label = "schema_invalid" if after == "schema_validation_failed" else labels[case, model]
        rows.append((case, model, label, before, after))
    if len(rows) != 66 or {(case, model) for case, model, *_ in rows} != labels.keys():
        raise ValueError("Replay and review must cover the same 66 case/model pairs.")
    return rows


def main():
    rows = replay()
    for name, model in [("All models", None), *MODEL_NAMES.items()]:
        sample = [row for row in rows if model is None or row[1] == model]
        print(name)
        for column, stage in ((3, "before"), (4, "after")):
            outcomes = Counter((row[2], row[column] is None) for row in sample)
            accepted = sum(count for (_, passed), count in outcomes.items() if passed)
            print(
                f"  {stage}: accepted {accepted}/{len(sample)}, "
                f"TP {outcomes['material', False]}, TN {outcomes['usable', True]}, "
                f"FP {outcomes['usable', False]}, material FN {outcomes['material', True]}, "
                f"gray-area accepted {outcomes['editorial_gray_area', True]}, "
                f"schema rejected {outcomes['schema_invalid', False]}"
            )
    print("\nChanged decisions or diagnostics and remaining accepted editorial issues")
    for case, model, label, before, after in rows:
        if before != after or (after is None and label != "usable"):
            print(case, model, label, before, "->", after)


if __name__ == "__main__":
    main()

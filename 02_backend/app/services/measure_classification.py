import json
from pathlib import Path

from app.ai.client import AiClient, ModelTimeoutError, ModelUnavailableError
from app.schemas.classification import RiskCategory
from app.services.clause_classification import (
    BATCH_SIZE,
    InvalidClassificationReply,
    classification_client,
    classify_batch,
)
from app.services.clause_splitting import SplitClause, split_clauses

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "contracts"


def load_samples() -> list[tuple[str, list[SplitClause], dict[str, RiskCategory]]]:
    """Load both contracts and verify their expected labels."""
    fixture = json.loads((CONTRACTS_DIR / "risk-labels.json").read_text(encoding="utf-8"))
    samples = []

    for case in fixture["contracts"]:
        filename = case["file"]
        text = (CONTRACTS_DIR / filename).read_text(encoding="utf-8")
        text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        clauses = split_clauses(text)

        if len(clauses) != case["clause_count"]:
            raise ValueError(f"{filename}: clause count changed; review the answer sheet.")

        by_position = {str(clause.position): clause for clause in clauses}
        expected = {position: case["default_category"] for position in by_position}

        for position, label in case["labels"].items():
            if position not in by_position:
                raise ValueError(f"{filename}: answer sheet names an unknown position.")

            if label["evidence"] not in by_position[position].text:
                raise ValueError(
                    f"{filename}, position {position}: expected quotation "
                    "no longer matches; review the answer sheet."
                )

            expected[position] = label["category"]

        samples.append((filename, clauses, expected))

    return samples


def load_extra_cases() -> list[tuple[str, list[SplitClause], dict[str, RiskCategory]]]:
    """Load supplemental examples as independently labelled clauses."""
    fixture = json.loads((CONTRACTS_DIR / "risk-extra-cases.json").read_text(encoding="utf-8"))
    samples = []
    seen_ids = set()

    for case in fixture["cases"]:
        case_id = case["id"]

        if case_id in seen_ids:
            raise ValueError("Supplemental case IDs must be unique.")
        seen_ids.add(case_id)

        text = case["text"]
        clauses = split_clauses(text)

        if len(clauses) != 1:
            raise ValueError(f"{case_id}: supplemental examples must contain one clause.")

        evidence = case["evidence"]
        category = case["expected_category"]

        if category == "none":
            if evidence is not None:
                raise ValueError(f"{case_id}: none examples must have null evidence.")
        elif not evidence or evidence not in clauses[0].text:
            raise ValueError(f"{case_id}: expected quotation does not match the clause.")

        expected = {str(clauses[0].position): category}
        samples.append((f"extra: {case_id}", clauses, expected))

    if not samples:
        raise ValueError("No supplemental examples were found.")

    return samples


def measure(
    client: AiClient,
    samples: list[tuple[str, list[SplitClause], dict[str, RiskCategory]]],
) -> bool:
    """Compare model classifications with the expected labels."""
    totals = {
        "evaluated": 0,
        "correct": 0,
        "missed": 0,
        "false_labels": 0,
        "wrong_categories": 0,
        "failed_clauses": 0,
    }

    for filename, clauses, expected in samples:
        print(f"\n=== {filename}: {len(clauses)} clauses ===", flush=True)

        for start in range(0, len(clauses), BATCH_SIZE):
            batch = clauses[start : start + BATCH_SIZE]
            first = batch[0].position
            last = batch[-1].position
            print(f"Classifying positions {first}–{last}...", flush=True)

            try:
                results = classify_batch(client, batch)
            except (
                InvalidClassificationReply,
                ModelTimeoutError,
                ModelUnavailableError,
            ) as error:
                totals["failed_clauses"] += len(batch)
                if isinstance(error, InvalidClassificationReply):
                    print(f"Validation detail: {error}", flush=True)
                print(
                    f"Batch failed: {type(error).__name__}. These clauses remain unevaluated.",
                    flush=True,
                )
                continue

            for clause in batch:
                position = str(clause.position)
                wanted = expected[position]
                result = results[position]
                actual = result.category

                totals["evaluated"] += 1

                if actual == wanted:
                    totals["correct"] += 1
                    outcome = "correct"
                elif actual == "none":
                    totals["missed"] += 1
                    outcome = "MISSED RISK"
                elif wanted == "none":
                    totals["false_labels"] += 1
                    outcome = "FALSE LABEL"
                else:
                    totals["wrong_categories"] += 1
                    outcome = "WRONG CATEGORY"

                print(f"  Position {position}: {outcome}; expected={wanted}, actual={actual}")

                if actual != "none":
                    print(f"    Reason: {result.reason}")

    print("\n=== Overall results ===")
    for name, count in totals.items():
        print(f"{name}: {count}")

    if totals["evaluated"]:
        accuracy = totals["correct"] / totals["evaluated"]
        print(f"Accuracy on evaluated clauses: {accuracy:.1%}")
    else:
        print("Accuracy unavailable: no clauses were evaluated.")

    return totals["failed_clauses"] == 0 and totals["correct"] == totals["evaluated"]


def main() -> int:
    # Validate all fixtures before spending any model calls.
    samples = load_samples() + load_extra_cases()

    try:
        client = classification_client()
    except ModelUnavailableError:
        print("Model configuration unavailable. Check your GenAI settings.")
        return 1

    passed = measure(client, samples)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

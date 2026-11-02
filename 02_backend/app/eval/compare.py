"""A run against the previous one (US-07-H, T-90; 03_documents/05 API Contract.md, section 18):
for each of the six scores, the previous value, the new one and whether it improved, stayed the
same or dropped. A dropped score is a regression.

The counts improve when they grow. The average readability grade improves when it comes closer
to the target of grade 8 to 10: two grades inside the target are the same, and 11 to 9.5 is an
improvement. Which run is the previous one, and whether its suite allows a comparison at all, is
decided by the caller (app/eval/runs.py).
"""

from app.eval.readability import TARGET_MAX, TARGET_MIN
from app.schemas.evaluation import Comparison, Metric, RunSummary


def distance(grade: float) -> float:
    """How far a grade sits from the target band 8 to 10: 0 inside it."""
    if TARGET_MIN <= grade <= TARGET_MAX:
        return 0.0
    return round(min(abs(grade - TARGET_MIN), abs(grade - TARGET_MAX)), 1)


def direction(name: str, previous: float | None, current: float | None) -> str:
    """How a score moved from `previous` to `current`: "improved", "dropped" or "unchanged";
    "unavailable" when either is missing."""
    if previous is None or current is None:
        return "unavailable"
    if name == "average_readability":  # closer to the target is better
        previous, current = -distance(previous), -distance(current)
    if current > previous:
        return "improved"
    if current < previous:
        return "dropped"
    return "unchanged"


def compare(current: RunSummary, previous: RunSummary | None) -> Comparison | None:
    """The six scores of `current` against those of `previous`; None without a previous run. A
    score whose section a run lacks (a run that did not complete has no scores) reads None, so
    its direction is "unavailable" and it is never a regression.
    """
    if previous is None:
        return None
    before, after = scores(previous), scores(current)
    metrics = []
    for name in before:
        change = direction(name, before[name], after[name])
        metrics.append(
            Metric(
                name=name,
                previous=before[name],
                current=after[name],
                direction=change,
                regression=change == "dropped",
            )
        )
    return Comparison(previous_run_id=previous.run_id, metrics=metrics)


def scores(run: RunSummary) -> dict[str, float | None]:
    """The six compared scores of a run by name, in the order the page lists them."""
    retrieval, answers, contracts = run.retrieval, run.answers, run.contracts
    return {
        "retrieval_passed": retrieval.passed if retrieval is not None else None,
        "all_sentences_cited": answers.all_sentences_cited if answers is not None else None,
        "within_200_words": answers.within_200_words if answers is not None else None,
        "advice_not_flagged": answers.advice_not_flagged if answers is not None else None,
        "contracts_passed": contracts.passed if contracts is not None else None,
        "average_readability": answers.average_grade if answers is not None else None,
    }

import pytest
from pydantic import ValidationError

from app.schemas.extraction import (
    ConfirmFactsRequest,
    ExtractedFact,
    ExtractionResponse,
    ModelFacts,
)


def fact(index=1, text="A reported fact."):
    return {"fact_id": f"fact-{index}", "text": text}


@pytest.mark.parametrize("size", [1, 500])
def test_fact_text_boundaries(size):
    assert len(ExtractedFact(**fact(text="  " + "x" * size + "  ")).text) == size


@pytest.mark.parametrize("text", ["", "  ", "x" * 501, 123])
def test_invalid_fact_text(text):
    with pytest.raises(ValidationError):
        ExtractedFact(**fact(text=text))


def test_confirmation_count_and_unique_ids():
    ConfirmFactsRequest(facts=[fact(i) for i in range(20)])
    for facts in ([], [fact(i) for i in range(21)], [fact(), fact()]):
        with pytest.raises(ValidationError):
            ConfirmFactsRequest(facts=facts)


@pytest.mark.parametrize(
    "status,facts,questions",
    [
        ("ready_for_review", [], []),
        ("ready_for_review", [fact()], ["What happened?"]),
        ("ready_for_review", [fact(), fact()], []),
        ("needs_detail", [], []),
        ("needs_detail", [fact()], ["What happened?"]),
        ("needs_detail", [], ["Question?"] * 4),
    ],
)
def test_inconsistent_review_state_is_rejected(status, facts, questions):
    with pytest.raises(ValidationError):
        ExtractionResponse(
            query_id="query", status=status, facts=facts, clarifying_questions=questions
        )


def test_twenty_model_facts_and_clarification_response():
    ModelFacts(facts=["A fact"] * 20, clarifying_questions=[])
    ExtractionResponse(
        query_id="query", status="needs_detail", facts=[], clarifying_questions=["What happened?"]
    )
    with pytest.raises(ValidationError):
        ModelFacts(facts=["A fact"] * 21, clarifying_questions=[])

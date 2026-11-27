"""The request and responses of the clause question endpoints (US-07-E, T-127):
POST /documents/{document_id}/clauses/{clause_id}/questions and
GET /documents/{document_id}/questions.

The response keeps the research answer's field names (app/schemas/generation.py,
GenerateResponse), so that the page can reuse the research answer's parts to show it.
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from app.schemas.cannot_answer import CannotAnswer
from app.schemas.generation import AnswerSentence, ValidationReport
from app.schemas.intake import Jurisdiction
from app.schemas.retrieval import RetrievalHit
from app.schemas.statute_status import Timestamp
from app.schemas.feedback import FeedbackResponse

# The story's limits on a question, counted after the spaces around it are removed.
QUESTION_MIN_CHARACTERS = 5
QUESTION_MAX_CHARACTERS = 500


def without_nul(question: str) -> str:
    """Refuse a question that holds a NUL character. Postgres can neither store nor search a
    text with one, so without this check the search would fail with a 500 instead of this 422.
    """
    if "\x00" in question:
        raise ValueError("The question must not contain a NUL character.")
    return question


Question = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=QUESTION_MIN_CHARACTERS,
        max_length=QUESTION_MAX_CHARACTERS,
        strict=True,
    ),
    AfterValidator(without_nul),
]


class ClauseQuestionRequest(BaseModel):
    """The body of the POST: the question and the scope of law to answer it from. An unknown
    scope is the existing 422 unsupported_jurisdiction (app/core/errors.py).
    """

    model_config = ConfigDict(extra="forbid")

    question: Question
    jurisdiction: Jurisdiction


class ClauseQuestionResponse(BaseModel):
    """One stored question and its answer. status is "answered" with at least one sentence, or
    "no_answer" with none, word_count 0 and the cannot-answer object.
    """

    model_config = ConfigDict(extra="forbid")

    my_feedback: FeedbackResponse | None = None
    answer_id: str | None = None
    question_id: str
    document_id: str
    clause_id: str
    question: str
    jurisdiction: Jurisdiction
    status: Literal["answered", "no_answer"]
    sentences: list[AnswerSentence]
    word_count: int
    validation_version: Literal["two_check_v1"]
    # Null only when no source passed the relevance gate, so the model was never asked.
    validation_report: ValidationReport | None
    # "not_flagged" when answered: the advice rules passed each sentence.
    advice_check: Literal["not_flagged"] | None
    cannot_answer: CannotAnswer | None
    available_sources: list[RetrievalHit]
    created_at: Timestamp
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."


class ClauseQuestionsResponse(BaseModel):
    """Every question asked about a document's clauses, newest first."""

    model_config = ConfigDict(extra="forbid")

    questions: list[ClauseQuestionResponse]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."

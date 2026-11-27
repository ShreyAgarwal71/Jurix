"""Answer a question about one clause of a user's document (US-07-E, T-127).

The answer is made the way a research answer is: the same search, the same prompt and the same
checks (app/services/answers.py, checked_answer), with the clause and the question as the
prompt's single fact. Only the lengths differ: the model is asked for 120 words and the answer
is cut at 150.

What a reader must know:
- A question costs no model call when the search finds nothing; otherwise 1 to 14 calls (the
  11/11 probe), so the database connection is released before the model work starts.
- Every question asked is stored, a repeat included, whether answered or not. A model failure
  stores nothing: the endpoint answers with the error instead.
- Nothing the user wrote and nothing the model wrote is logged.
"""

from fastapi import HTTPException
from psycopg.errors import ForeignKeyViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.clause_question import ClauseQuestion
from app.schemas.cannot_answer import clause_cannot_answer
from app.schemas.clause_questions import (
    ClauseQuestionRequest,
    ClauseQuestionResponse,
    ClauseQuestionsResponse,
)
from app.schemas.retrieval import RetrievalHit
from app.services.answers import checked_answer
from app.services.documents import get_document_with_clauses
from app.services.generation import VALIDATION_VERSION, FinishedAnswer, Passage, word_count
from app.services.retrieval import hit_for, search
from app.services.feedback import my_feedback

CLAUSE_TARGET_WORDS = 120  # asked of the model; drafts measured 40 to 129 words (11/11)
CLAUSE_MAX_WORDS = 150  # the story's cap (acceptance criterion 40)
CLAUSE_EXCERPT_CHARACTERS = 6_000  # what the search and the prompt read of a clause: the clause
# splitter's SECTION_TARGET_CHARACTERS
CUT_MARK = " …"

ANSWERED, NO_ANSWER = "answered", "no_answer"


def clause_excerpt(clause_text: str) -> str:
    """The clause whole, or its first CLAUSE_EXCERPT_CHARACTERS characters and a mark that it
    goes on.
    """
    if len(clause_text) <= CLAUSE_EXCERPT_CHARACTERS:
        return clause_text
    return clause_text[:CLAUSE_EXCERPT_CHARACTERS] + CUT_MARK


def clause_fact(clause_text: str, question: str) -> str:
    """The one fact the generation prompt gets (wording A of the 11/11 probe)."""
    return (
        f'A contract clause says: "{clause_excerpt(clause_text)}" '
        f"The reader's question about this clause: {question}"
    )


def search_text(clause_text: str, question: str) -> str:
    """The question first: the embedding reads only the first 512 tokens."""
    return f"{question}\n{clause_excerpt(clause_text)}"


def find_hits(db: Session, text: str, jurisdiction: str) -> list[RetrievalHit]:
    """The search's hits as the results page gets them (services/retrieval.py: search, hit_for).

    Its own function so that the tests can replace the search, which needs the corpus and the
    embedding model.
    """
    refreshed: dict = {}  # each corpus run's refresh time and label, read once
    found = search(db, text, jurisdiction)
    return [hit_for(db, fused, rank, refreshed) for rank, fused in enumerate(found, start=1)]


def ask_clause_question(
    db: Session,
    user_id: str,
    document_id: str,
    clause_id: str,
    request: ClauseQuestionRequest,
) -> ClauseQuestionResponse:
    """Answer and store a question about one clause of the user's document.

    Another user's document, an unknown one and a clause of another document are 404 before any
    search or model call. A model failure is raised as the HTTP error checked_answer makes, and
    nothing is stored.
    """
    # get_document_with_clauses raises 404 document_not_found for a document not the user's.
    _, clauses = get_document_with_clauses(db, user_id, document_id)
    clause = next((clause for clause in clauses if clause.id == clause_id), None)
    if clause is None:
        raise HTTPException(404, detail="clause_not_found")

    # Build the fact now: after the commit below, the clause's row may no longer be loaded.
    fact = clause_fact(clause.text, request.question)
    hits = find_hits(db, search_text(clause.text, request.question), request.jurisdiction.value)

    finished = None
    if hits:
        passages = [Passage.model_validate(hit.model_dump()) for hit in hits]
        # Release the connection while waiting for the model calls.
        db.commit()
        finished = checked_answer([fact], passages, CLAUSE_TARGET_WORDS, CLAUSE_MAX_WORDS)

    row = new_question_row(user_id, document_id, clause_id, request, hits, finished)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        # The document or the clause was deleted while the model worked.
        if isinstance(error.orig, ForeignKeyViolation):
            raise HTTPException(404, detail="document_not_found") from None
        raise
    db.refresh(row)  # created_at is set by the database
    return response_for(row, db)


def new_question_row(
    user_id: str,
    document_id: str,
    clause_id: str,
    request: ClauseQuestionRequest,
    hits: list[RetrievalHit],
    finished: FinishedAnswer | None,
) -> ClauseQuestion:
    """The row to store: answered when a sentence survived the checks, else no_answer. The
    report is None only when no source passed the gate, so the model was never asked.
    """
    sentences = finished.sentences if finished is not None else []
    return ClauseQuestion(
        user_id=user_id,
        document_id=document_id,
        clause_id=clause_id,
        question=request.question,
        jurisdiction=request.jurisdiction.value,
        status=ANSWERED if sentences else NO_ANSWER,
        sentences=[sentence.model_dump() for sentence in sentences],
        word_count=word_count([sentence.text for sentence in sentences]),
        validation_report=finished.report.model_dump() if finished is not None else None,
        available_sources=[hit.model_dump(mode="json") for hit in hits],
    )


def list_clause_questions(db: Session, user_id: str, document_id: str) -> ClauseQuestionsResponse:
    """Every question asked about the user's document, newest first (then by id, so that the
    order is always the same). 404 document_not_found for a document that is not the user's.
    """
    get_document_with_clauses(db, user_id, document_id)
    rows = db.scalars(
        select(ClauseQuestion)
        .where(ClauseQuestion.document_id == document_id)
        .order_by(ClauseQuestion.created_at.desc(), ClauseQuestion.id)
    )
    return ClauseQuestionsResponse(questions=[response_for(row, db) for row in rows])


def response_for(row: ClauseQuestion, db: Session | None = None) -> ClauseQuestionResponse:
    """The response for a stored question. The cannot-answer object is rebuilt from the row on
    every read: no source found means no_relevant_sources, else no_supported_answer.
    """
    answered = row.status == ANSWERED
    return ClauseQuestionResponse(
        answer_id=row.id,
        my_feedback=my_feedback(db, row.user_id, "answer", row.id) if db is not None else None,
        question_id=row.id,
        document_id=row.document_id,
        clause_id=row.clause_id,
        question=row.question,
        jurisdiction=row.jurisdiction,
        status=row.status,
        sentences=row.sentences,
        word_count=row.word_count,
        validation_version=VALIDATION_VERSION,
        validation_report=row.validation_report,
        advice_check="not_flagged" if answered else None,
        cannot_answer=(
            None
            if answered
            else clause_cannot_answer(row.jurisdiction, bool(row.available_sources))
        ),
        available_sources=row.available_sources,
        created_at=row.created_at,
    )

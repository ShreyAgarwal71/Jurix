"""Questions about a clause of a user's document (US-07-E, T-127).

- POST /documents/{document_id}/clauses/{clause_id}/questions answers 201 with the finished,
  stored question in one request; the work is app/services/clause_questions.py.
- GET /documents/{document_id}/questions lists every question of the document, newest first.

Another user's document and an unknown id are the same 404 document_not_found; a clause that is
not the document's is 404 clause_not_found.
"""

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.clause_questions import (
    ClauseQuestionRequest,
    ClauseQuestionResponse,
    ClauseQuestionsResponse,
)
from app.services.clause_questions import ask_clause_question, list_clause_questions

router = APIRouter(prefix="/documents", tags=["documents"])


# user_id comes before db: a request without a token is refused with 401 before a database
# session is opened.
@router.post(
    "/{document_id}/clauses/{clause_id}/questions",
    response_model=ClauseQuestionResponse,
    status_code=201,
)
def post_clause_question(
    document_id: str,
    clause_id: str,
    request: ClauseQuestionRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> ClauseQuestionResponse:
    """Answer a question about one clause and store it."""
    return ask_clause_question(db, user_id, document_id, clause_id, request)


@router.get("/{document_id}/questions", response_model=ClauseQuestionsResponse)
def get_clause_questions(
    document_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> ClauseQuestionsResponse:
    """Every question asked about the document's clauses, newest first."""
    return list_clause_questions(db, user_id, document_id)

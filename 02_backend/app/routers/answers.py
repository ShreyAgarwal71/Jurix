"""GET /answers/{answer_id} (US-06-D, T-86): a stored answer again, exactly as
POST /research/generate returned it, 03_documents/05 API Contract.md section 15.

The answer belongs to the research user who generated it (ResearchUser, as for the research
routes); for anyone else its id is 404 answer_not_found, as an unknown id is.
"""

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.generation import GenerateResponse
from app.services.answers import get_answer

router = APIRouter(prefix="/answers", tags=["research"])


# user_id comes before db: a request without a token is refused with 401 before a database
# session is opened.
@router.get("/{answer_id}", response_model=GenerateResponse)
def read_answer(answer_id: str, user_id: ResearchUser, db: DbSession) -> GenerateResponse:
    """The stored answer with this id, its validation report included; never generated again."""
    return get_answer(db, user_id, answer_id)

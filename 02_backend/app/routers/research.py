"""POST /research/generate (US-05-D): the answer for a retrieval, 03_documents/05 API Contract.md
section 5.

Research endpoints need a signed-in user who accepted the current terms (ResearchUser), as the
intake ones do.
"""

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.generation import GenerateRequest, GenerateResponse
from app.services.answers import generate_answer

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/generate", response_model=GenerateResponse)
def post_generate(
    request: GenerateRequest, user_id: ResearchUser, db: DbSession
) -> GenerateResponse:
    """Generate the answer for a retrieval, or return the one already stored for it."""
    return generate_answer(db, user_id, request)

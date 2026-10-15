# POST /research/retrieve (03_documents/05 API Contract.md, section 4) and GET /research/queries.
#
# A router file of its own, so Noah's routers/research.py (POST /research/generate) is never
# edited for retrieval. Both routes need a signed-in user who accepted the current terms
# (ResearchUser), as the intake and generate routes do.

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.retrieval import ConfirmedQueriesResponse, RetrieveRequest, RetrieveResponse
from app.services.retrieval import confirmed_queries, retrieve

router = APIRouter(prefix="/research", tags=["research"])


# Input: request ({query_id}), user_id, db
# Output: the ranked hits, stored as a snapshot under the returned retrieval_id
# Used in: 01_frontend/src/app/research/results/page.tsx
@router.post("/retrieve", response_model=RetrieveResponse)
def post_retrieve(
    request: RetrieveRequest, user_id: ResearchUser, db: DbSession
) -> RetrieveResponse:
    return retrieve(db, user_id, request)


# Input: user_id, db
# Output: the user's searches whose facts are confirmed, newest first
# Used in: 01_frontend/src/app/research/results/page.tsx (when opened without a query_id)
@router.get("/queries", response_model=ConfirmedQueriesResponse)
def get_confirmed_queries(user_id: ResearchUser, db: DbSession) -> ConfirmedQueriesResponse:
    return confirmed_queries(db, user_id)

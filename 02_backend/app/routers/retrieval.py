from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.retrieval import ConfirmedQueriesResponse, RetrieveRequest, RetrieveResponse
from app.services.retrieval import confirmed_queries, get_retrieval, retrieve

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/retrieve", response_model=RetrieveResponse)
def post_retrieve(
    request: RetrieveRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> RetrieveResponse:
    return retrieve(db, user_id, request)


@router.get("/queries", response_model=ConfirmedQueriesResponse)
def get_confirmed_queries(
    user_id: ResearchUser,
    db: DbSession,
) -> ConfirmedQueriesResponse:
    return confirmed_queries(db, user_id)


@router.get("/retrievals/{retrieval_id}", response_model=RetrieveResponse)
def get_stored_retrieval(
    retrieval_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> RetrieveResponse:
    return get_retrieval(db, user_id, retrieval_id)

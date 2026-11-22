from typing import Annotated

from fastapi import APIRouter, Query

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.past_searches import PastSearchesResponse, RerunResponse
from app.schemas.retrieval import RetrieveRequest, RetrieveResponse
from app.services.past_searches import list_searches, rerun_search
from app.services.retrieval import get_retrieval, retrieve

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/retrieve", response_model=RetrieveResponse)
def post_retrieve(
    request: RetrieveRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> RetrieveResponse:
    return retrieve(db, user_id, request)


@router.get("/queries", response_model=PastSearchesResponse)
def get_confirmed_queries(
    user_id: ResearchUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
) -> PastSearchesResponse:
    return list_searches(db, user_id, limit, cursor)


@router.post("/queries/{query_id}/rerun", response_model=RerunResponse)
def post_rerun(
    query_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> RerunResponse:
    return rerun_search(db, user_id, query_id)


@router.get("/retrievals/{retrieval_id}", response_model=RetrieveResponse)
def get_stored_retrieval(
    retrieval_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> RetrieveResponse:
    return get_retrieval(db, user_id, retrieval_id)

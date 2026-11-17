from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User
from app.schemas.sources import SourceResponse
from app.services.sources import cited_excerpt, get_source

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("/{source_id}", response_model=SourceResponse)
def read_source(
    source_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
    # The stored search, or the stored clause question, whose passage the page shows (T-135);
    # the search wins when both are given. An unknown or another user's id shows no passage.
    retrieval_id: str | None = None,
    question_id: str | None = None,
):
    excerpt = cited_excerpt(db, user.clerk_user_id, source_id, retrieval_id, question_id)
    source = get_source(db, source_id, excerpt)
    if source is None:
        raise HTTPException(404, detail="source_not_found")
    return source

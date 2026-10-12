from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User
from app.schemas.sources import SourceResponse
from app.services.sources import get_source

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("/{source_id}", response_model=SourceResponse)
def read_source(
    source_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
):
    source = get_source(db, source_id)
    if source is None:
        raise HTTPException(404, detail="source_not_found")
    return source

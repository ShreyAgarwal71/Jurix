from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.clause_law_lookup import ClauseLawLookup
from app.models.user import User
from app.schemas.sources import SourceResponse
from app.services.sources import cited_excerpt, get_source, saved_source_hit

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("/{source_id}", response_model=SourceResponse)
def read_source(
    source_id: int,
    user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
    retrieval_id: Annotated[
        str | None,
        Query(min_length=1, max_length=64),
    ] = None,
    question_id: str | None = None,
):
    hit = None
    if (
        retrieval_id is not None
        and "\x00" not in retrieval_id
        and db.get(ClauseLawLookup, retrieval_id) is not None
    ):
        hit = saved_source_hit(
            db,
            user.clerk_user_id,
            retrieval_id,
            str(source_id),
        )

    excerpt = (
        hit.excerpt
        if hit
        else cited_excerpt(db, user.clerk_user_id, source_id, retrieval_id, question_id)
    )
    source = get_source(db, source_id, excerpt)
    if hit is None:
        if source is None:
            raise HTTPException(404, detail="source_not_found")
        return source

    if source is None:
        source = {
            "id": source_id,
            "full_text": "",
            "chunk_count": 0,
            "full_text_available": False,
        }

    source.update(
        source_type="case_law" if hit.source_type == "case" else "statute",
        title=hit.title,
        citation=hit.citation,
        jurisdiction=hit.jurisdiction,
        source_url=hit.source_url,
        date=(hit.decision_date if hit.source_type == "case" else hit.effective_date),
        date_kind=("decision_date" if hit.source_type == "case" else "effective_date"),
        corpus={
            "source_name": hit.source_name,
            "last_refreshed": hit.corpus_refreshed_at,
            "current_through": hit.current_through,
        },
        retrieval_id=retrieval_id,
        cited_passage=hit.excerpt,
        source_excerpt=hit.excerpt,
    )
    return source

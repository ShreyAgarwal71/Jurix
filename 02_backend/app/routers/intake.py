from typing import Literal, cast

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.intake import IntakeRequest, IntakeResponse, Jurisdiction, IssueCategory
from app.services.intake import create_intake

router = APIRouter(tags=["intake"])


@router.post("/intake", response_model=IntakeResponse, status_code=201)
def post_intake(request: IntakeRequest, user_id: ResearchUser, db: DbSession) -> IntakeResponse:
    query = create_intake(db, user_id, request)
    return IntakeResponse(
        query_id=query.id,
        jurisdiction=Jurisdiction(query.jurisdiction),
        issue_category=IssueCategory(query.issue_category),
        description=query.description,
        facts_status=cast(Literal["not_extracted"], query.facts_status),
        created_at=query.created_at,
    )

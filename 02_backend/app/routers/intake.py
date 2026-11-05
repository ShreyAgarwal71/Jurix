from typing import Literal, cast

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.extraction import ConfirmationResponse, ConfirmFactsRequest, ExtractionResponse
from app.schemas.intake import (
    IntakeReadResponse,
    IntakeRequest,
    IntakeResponse,
    IssueCategory,
    Jurisdiction,
)
from app.schemas.urgency import (
    UrgencyDismissalRequest,
    UrgencyDismissalResponse,
)
from app.services.extraction import confirm_facts, extract_intake_facts
from app.services.intake import create_intake, get_intake, update_urgency_dismissal

router = APIRouter(tags=["intake"])


@router.put("/intake/{query_id}/facts", response_model=ConfirmationResponse)
def put_facts(
    query_id: str,
    request: ConfirmFactsRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> ConfirmationResponse:
    return confirm_facts(db, user_id, query_id, request)


@router.post("/intake/{query_id}/extract", response_model=ExtractionResponse)
def extract_intake(
    query_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> ExtractionResponse:
    return extract_intake_facts(db, user_id, query_id)


@router.post("/intake", response_model=IntakeResponse, status_code=201)
def post_intake(
    request: IntakeRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> IntakeResponse:
    query = create_intake(db, user_id, request)

    return IntakeResponse(
        query_id=query.id,
        jurisdiction=Jurisdiction(query.jurisdiction),
        issue_category=IssueCategory(query.issue_category),
        description=query.description,
        facts_status=cast(Literal["not_extracted"], query.facts_status),
        created_at=query.created_at,
    )


@router.patch(
    "/intake/{query_id}/urgency",
    response_model=UrgencyDismissalResponse,
)
def patch_urgency(
    query_id: str,
    request: UrgencyDismissalRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> UrgencyDismissalResponse:
    return update_urgency_dismissal(
        db,
        user_id,
        query_id,
        request.dismissed,
    )


@router.get("/intake/{query_id}", response_model=IntakeReadResponse)
def read_intake(
    query_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> IntakeReadResponse:
    return get_intake(db, user_id, query_id)


@router.post(
    "/intake/{query_id}/broaden",
    response_model=IntakeReadResponse,
    status_code=201,
)
def post_broaden(
    query_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> IntakeReadResponse:
    from app.services.research_navigation import broaden_intake

    return broaden_intake(db, user_id, query_id)

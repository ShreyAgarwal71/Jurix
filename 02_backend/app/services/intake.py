from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.research_query import ResearchQuery
from app.schemas.intake import IntakeReadResponse, IntakeRequest
from app.schemas.urgency import UrgencyDismissalResponse, UrgencyFlag, UrgencyResponse
from app.services.history_controls import lock_history


def create_intake(db: Session, user_id: str, request: IntakeRequest) -> ResearchQuery:
    query = ResearchQuery(
        user_id=user_id,
        jurisdiction=request.jurisdiction.value,
        issue_category=request.issue_category.value,
        description=request.description,
    )
    db.add(query)
    try:
        db.commit()
        db.refresh(query)
    except Exception:
        db.rollback()
        raise
    return query


def update_urgency_dismissal(
    db: Session,
    user_id: str,
    query_id: str,
    dismissed: bool,
) -> UrgencyDismissalResponse:
    lock_history(db, user_id)
    query = db.scalar(
        select(ResearchQuery)
        .where(
            ResearchQuery.id == query_id,
            ResearchQuery.user_id == user_id,
        )
        .with_for_update()
    )

    if query is None:
        raise HTTPException(404, detail="query_not_found")

    query.urgency_dismissed = dismissed

    response = UrgencyDismissalResponse(
        query_id=query.id,
        urgency=UrgencyResponse(
            flags=[UrgencyFlag.model_validate(flag) for flag in (query.urgency_flags or [])],
            dismissed=dismissed,
        ),
    )

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    return response


def get_intake(
    db: Session,
    user_id: str,
    query_id: str,
) -> IntakeReadResponse:
    query = db.scalar(
        select(ResearchQuery).where(
            ResearchQuery.id == query_id,
            ResearchQuery.user_id == user_id,
        )
    )

    if query is None:
        raise HTTPException(404, detail="query_not_found")

    facts = query.confirmed_facts if query.facts_status == "confirmed" else query.extracted_facts

    return IntakeReadResponse.model_validate(
        {
            "query_id": query.id,
            "jurisdiction": query.jurisdiction,
            "issue_category": query.issue_category,
            "description": query.description,
            "facts_status": query.facts_status,
            "facts_revision": query.facts_revision,
            "facts": facts or [],
            "clarifying_questions": query.clarifying_questions or [],
            "broadened_from_query_id": query.broadened_from_query_id,
            "urgency": {
                "flags": query.urgency_flags or [],
                "dismissed": query.urgency_dismissed,
            },
            "created_at": query.created_at,
            "updated_at": query.updated_at,
        }
    )

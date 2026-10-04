from sqlalchemy.orm import Session

from app.models.research_query import ResearchQuery
from app.schemas.intake import IntakeRequest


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

from fastapi import HTTPException
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.matter import Matter
from app.models.research_query import ResearchQuery
from app.models.user import User
from app.schemas.matters import MatterCreate, MatterUpdate


def _get_owned_matter(
    db: Session,
    user: User,
    matter_id: str,
) -> Matter:
    matter = db.scalar(
        select(Matter).where(
            Matter.id == matter_id,
            Matter.user_id == user.id,
        )
    )

    if matter is None:
        raise HTTPException(404, detail="matter_not_found")

    return matter


def create_matter(
    db: Session,
    user: User,
    request: MatterCreate,
) -> Matter:
    if request.research_query_id is not None:
        query = db.scalar(
            select(ResearchQuery).where(
                ResearchQuery.id == request.research_query_id,
                ResearchQuery.user_id == user.clerk_user_id,
            )
        )

        if query is None:
            raise HTTPException(404, detail="research_query_not_found")

    matter = Matter(
        user_id=user.id,
        name=request.name,
        description=request.description,
        jurisdiction=(
            request.jurisdiction.value
            if request.jurisdiction is not None
            else None
        ),
        status=request.status,
        tags=list(dict.fromkeys(request.tags)),
        research_query_id=request.research_query_id,
    )

    db.add(matter)
    try:
        db.commit()
        db.refresh(matter)
    except Exception:
        db.rollback()
        raise

    return matter


def list_matters(
    db: Session,
    user: User,
) -> list[Matter]:
    statement = (
        select(Matter)
        .where(Matter.user_id == user.id)
        .order_by(
            case((Matter.status == "open", 0), else_=1),
            Matter.updated_at.desc(),
            Matter.id,
        )
    )

    return list(db.scalars(statement).all())


def get_matter(
    db: Session,
    user: User,
    matter_id: str,
) -> Matter:
    return _get_owned_matter(db, user, matter_id)


def update_matter(
    db: Session,
    user: User,
    matter_id: str,
    request: MatterUpdate,
) -> Matter:
    matter = _get_owned_matter(db, user, matter_id)
    changes = request.model_dump(exclude_unset=True)

    if not changes:
        return matter

    if changes.get("jurisdiction") is not None:
        changes["jurisdiction"] = request.jurisdiction.value

    if "tags" in changes:
        changes["tags"] = list(dict.fromkeys(changes["tags"]))

    try:
        for field, value in changes.items():
            setattr(matter, field, value)

        db.commit()
        db.refresh(matter)
    except Exception:
        db.rollback()
        raise

    return matter
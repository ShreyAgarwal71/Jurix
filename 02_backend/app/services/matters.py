from fastapi import HTTPException
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.matter import Matter
from app.models.research_query import ResearchQuery
from app.models.user import User
from app.schemas.matters import MatterCreate, MatterUpdate
from app.services.history_controls import lock_history

SCOPE_LABELS = {"US-IN": "Indiana + federal law", "US-FED": "Federal law only"}
MATTER_NAME_CHARACTERS = 120


def _name_from_query(query: ResearchQuery) -> str:
    if not query.confirmed_facts:
        raise HTTPException(409, detail="facts_not_confirmed")

    scope = SCOPE_LABELS.get(query.jurisdiction, query.jurisdiction)
    first_fact = query.confirmed_facts[0]["text"]
    name = f"{scope} · {query.issue_category} · {first_fact}"
    return name[:MATTER_NAME_CHARACTERS].rstrip()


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
    name = request.name
    jurisdiction = request.jurisdiction.value if request.jurisdiction is not None else None

    if request.research_query_id is not None:
        query = db.scalar(
            select(ResearchQuery).where(
                ResearchQuery.id == request.research_query_id,
                ResearchQuery.user_id == user.clerk_user_id,
            )
        )

        if query is None:
            raise HTTPException(404, detail="research_query_not_found")

        name = name or _name_from_query(query)
        jurisdiction = jurisdiction or query.jurisdiction

    matter = Matter(
        user_id=user.id,
        name=name,
        description=request.description,
        jurisdiction=jurisdiction,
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
    lock_history(db, user.clerk_user_id)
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

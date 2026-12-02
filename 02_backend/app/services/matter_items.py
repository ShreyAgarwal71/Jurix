"""Save resource references without modifying the original resources."""

from urllib.parse import urlencode
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.answer import Answer
from app.models.case_law_chunk import CaseLawChunk
from app.models.documents import Document
from app.models.matter import Matter
from app.models.matter_item import MatterItem
from app.models.statute_chunk import StatuteChunk
from app.models.user import User
from app.schemas.matter_items import MatterItemCreate, MatterItemResponse


def _get_owned_matter(db: Session, user: User, matter_id: str) -> Matter:
    matter = db.scalar(select(Matter).where(Matter.id == matter_id, Matter.user_id == user.id))
    if matter is None:
        raise HTTPException(404, detail="matter_not_found")
    return matter


def _resolve_item(
    db: Session, user: User, item_type: str, item_id: str, *, lock: bool = False
) -> dict:
    if item_type == "answer":
        answer = db.scalar(
            select(Answer).where(Answer.id == item_id, Answer.user_id == user.clerk_user_id)
        )
        if answer is None:
            raise HTTPException(404, detail="matter_item_source_not_found")
        return {
            "item_id": answer.id,
            # Answers currently have no title column; use a stable display label.
            "title": "Research answer",
            "citation": None,
            "href": "/research/answer?" + urlencode({"retrieval_id": answer.retrieval_id}),
        }

    if item_type in {"case", "statute"}:
        # Source ids are positive PostgreSQL bigint values. Canonicalize their string
        # representation so '01' and '1' cannot create two saved references.
        if not item_id.isascii() or not item_id.isdecimal():
            raise HTTPException(422, detail="invalid_source_id")
        source_id = int(item_id)
        if not 0 < source_id <= 9223372036854775807:
            raise HTTPException(422, detail="invalid_source_id")
        model = CaseLawChunk if item_type == "case" else StatuteChunk
        source = db.get(model, source_id)
        if source is None:
            raise HTTPException(404, detail="matter_item_source_not_found")
        return {
            "item_id": str(source.id),
            "title": source.title,
            "citation": source.citation,
            "href": f"/sources/{source.id}",
        }

    if item_type == "document":
        # Documents belong to the Clerk user id, as in app/services/documents.py.
        statement = select(Document.id, Document.title).where(
            Document.id == item_id, Document.user_id == user.clerk_user_id
        )
        document = db.execute(statement.with_for_update() if lock else statement).first()
        if document is None:
            raise HTTPException(404, detail="matter_item_source_not_found")
        return {
            "item_id": document.id,
            "title": document.title,
            "citation": None,
            "href": f"/documents/{document.id}",
        }
    raise HTTPException(422, detail="invalid_matter_item_type")


def _response(item: MatterItem, resolved: dict) -> MatterItemResponse:
    return MatterItemResponse(
        id=item.id,
        matter_id=item.matter_id,
        item_type=item.item_type,
        added_at=item.added_at,
        **resolved,
    )


def add_matter_item(
    db: Session, user: User, matter_id: str, request: MatterItemCreate
) -> MatterItemResponse:
    _get_owned_matter(db, user, matter_id)
    resolved = _resolve_item(db, user, request.item_type, request.item_id, lock=True)
    resource_id = resolved["item_id"]
    try:
        db.execute(
            insert(MatterItem)
            .values(
                id=str(uuid4()),
                matter_id=matter_id,
                item_type=request.item_type,
                item_id=resource_id,
            )
            .on_conflict_do_nothing(
                index_elements=[MatterItem.matter_id, MatterItem.item_type, MatterItem.item_id]
            )
        )
        item = db.scalars(
            select(MatterItem).where(
                MatterItem.matter_id == matter_id,
                MatterItem.item_type == request.item_type,
                MatterItem.item_id == resource_id,
            )
        ).one()
        response = _response(item, resolved)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return response


def list_matter_items(db: Session, user: User, matter_id: str) -> list[MatterItemResponse]:
    _get_owned_matter(db, user, matter_id)
    items = db.scalars(
        select(MatterItem)
        .where(MatterItem.matter_id == matter_id)
        .order_by(MatterItem.added_at.desc(), MatterItem.id)
    ).all()
    return [
        _response(item, _resolve_item(db, user, item.item_type, item.item_id)) for item in items
    ]


def remove_matter_item(db: Session, user: User, matter_id: str, association_id: str) -> None:
    _get_owned_matter(db, user, matter_id)
    try:
        removed = db.scalar(
            delete(MatterItem)
            .where(MatterItem.id == association_id, MatterItem.matter_id == matter_id)
            .returning(MatterItem.id)
        )
        if removed is None:
            raise HTTPException(404, detail="matter_item_not_found")
        db.commit()
    except Exception:
        db.rollback()
        raise

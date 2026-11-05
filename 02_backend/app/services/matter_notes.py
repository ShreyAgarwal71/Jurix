from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.matter_note import MatterNote
from app.models.user import User
from app.schemas.matter_notes import MatterNoteWrite
from app.services.matters import get_matter


def _get_note(
    db: Session,
    matter_id: str,
    note_id: str,
) -> MatterNote:
    note = db.scalar(
        select(MatterNote).where(
            MatterNote.id == note_id,
            MatterNote.matter_id == matter_id,
        )
    )

    if note is None:
        raise HTTPException(
            404,
            detail="matter_note_not_found",
        )

    return note


def _save(
    db: Session,
    note: MatterNote,
) -> MatterNote:
    try:
        db.commit()
        db.refresh(note)
    except Exception:
        db.rollback()
        raise

    return note


def list_notes(
    db: Session,
    user: User,
    matter_id: str,
) -> list[MatterNote]:
    # Returns 404 if the matter is missing or belongs to another user.
    get_matter(db, user, matter_id)

    statement = (
        select(MatterNote)
        .where(MatterNote.matter_id == matter_id)
        .order_by(
            MatterNote.created_at.desc(),
            MatterNote.id,
        )
    )

    return list(db.scalars(statement))


def create_note(
    db: Session,
    user: User,
    matter_id: str,
    request: MatterNoteWrite,
) -> MatterNote:
    get_matter(db, user, matter_id)

    # One time for both columns, read from the database clock that also stamps edits: a new
    # note is not "edited". Left to the two column defaults, clock_timestamp() is evaluated once
    # per column and the values can differ by a microsecond.
    now = db.scalar(select(func.clock_timestamp()))
    note = MatterNote(
        matter_id=matter_id,
        body=request.body,
        created_at=now,
        updated_at=now,
    )

    db.add(note)
    return _save(db, note)


def update_note(
    db: Session,
    user: User,
    matter_id: str,
    note_id: str,
    request: MatterNoteWrite,
) -> MatterNote:
    get_matter(db, user, matter_id)

    # Scope the note lookup to this matter as well.
    note = _get_note(db, matter_id, note_id)
    note.body = request.body

    return _save(db, note)


def delete_note(
    db: Session,
    user: User,
    matter_id: str,
    note_id: str,
) -> None:
    get_matter(db, user, matter_id)
    note = _get_note(db, matter_id, note_id)

    try:
        db.delete(note)
        db.commit()
    except Exception:
        db.rollback()
        raise

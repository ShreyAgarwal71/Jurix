"""T-149 history preview and atomic deletion; SQL guards serialize concurrent saves/jobs."""

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

DISCLAIMER = "Research, not legal advice."


def lock_history(db: Session, user_id: str) -> None:
    db.execute(text("SELECT app.lock_history_owner(:owner)"), {"owner": user_id})


def candidates(db: Session, user_id: str, recorded_only: bool = False) -> list:
    lock_history(db, user_id)
    recorded = " AND history_recorded" if recorded_only else ""
    return list(
        db.execute(
            text(
                "SELECT id, app.history_is_saved(:owner, id) AS saved "
                f"FROM app.research_queries WHERE user_id = :owner{recorded} ORDER BY id"
            ),
            {"owner": user_id},
        )
    )


def deletion_preview(db: Session, user_id: str) -> dict:
    # Count only what Past searches lists; an unrecorded request goes when the next one starts.
    rows = candidates(db, user_id, recorded_only=True)
    return {
        "deleted_count": sum(not row.saved for row in rows),
        "kept_saved_count": sum(row.saved for row in rows),
        "disclaimer": DISCLAIMER,
    }


def erase(db: Session, user_id: str, query_ids: list[str]) -> int:
    return (
        db.scalar(
            text("SELECT app.erase_history_queries(:owner, CAST(:ids AS text[]))"),
            {"owner": user_id, "ids": query_ids},
        )
        or 0
    )


def clear_history(db: Session, user_id: str) -> dict:
    try:
        rows = candidates(db, user_id, recorded_only=True)
        count = erase(db, user_id, [row.id for row in rows if not row.saved])
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "deleted_count": count,
        "kept_saved_count": sum(row.saved for row in rows),
        "disclaimer": DISCLAIMER,
    }


def delete_query(db: Session, user_id: str, query_id: str) -> None:
    try:
        rows = candidates(db, user_id)
        if not any(row.id == query_id for row in rows):
            raise HTTPException(404, detail="research_query_not_found")
        erase(db, user_id, [query_id])
        db.commit()
    except Exception:
        db.rollback()
        raise

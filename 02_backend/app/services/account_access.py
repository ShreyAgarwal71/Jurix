"""The durable fence is checked even for authenticated users without current terms."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account_deletion import AccountDeletion

LOCK_SEED = 143


def deletion_status(db: Session, subject: str) -> str | None:
    return db.scalar(select(AccountDeletion.status).where(AccountDeletion.clerk_user_id == subject))


def require_active_account(db: Session, subject: str) -> None:
    status = deletion_status(db, subject)
    if status == "completed":
        raise HTTPException(401, detail="authentication_required")
    if status is not None:
        raise HTTPException(503, detail="account_deletion_pending")

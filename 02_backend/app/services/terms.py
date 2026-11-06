from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.terms import TermsAcceptance, TermsVersion
from app.models.user import User


def current_terms(db: Session) -> TermsVersion:
    terms = db.scalar(select(TermsVersion).where(TermsVersion.is_current.is_(True)))
    if terms is None:
        raise HTTPException(503, detail="terms_unavailable")
    return terms


def has_current_acceptance(db: Session, user_id: int, version: str) -> bool:
    return (
        db.scalar(
            select(TermsAcceptance.id).where(
                TermsAcceptance.user_id == user_id,
                TermsAcceptance.terms_version == version,
            )
        )
        is not None
    )


def accepted_current_terms(db: Session, clerk_user_id: str, terms: TermsVersion) -> bool:
    """Whether the account behind this Clerk identity has accepted `terms`.

    False when the identity has no account yet: a new account gets its row when it accepts
    the terms. GET /terms/status and POST /auth/sync both answer with this.
    """
    user_id = db.scalar(select(User.id).where(User.clerk_user_id == clerk_user_id))
    return user_id is not None and has_current_acceptance(db, user_id, terms.version)

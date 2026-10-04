from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.terms import TermsAcceptance, TermsVersion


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

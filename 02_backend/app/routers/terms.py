from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.core.auth import get_verified_identity
from app.core.db import DbSession
from app.models.terms import TermsAcceptance
from app.models.user import User
from app.schemas.terms import AcceptTermsRequest
from app.services.terms import accepted_current_terms, current_terms
from app.services.account_access import require_active_account


router = APIRouter(prefix="/terms", tags=["terms"])
Identity = Annotated[dict, Depends(get_verified_identity)]


@router.get("/current")
def get_terms(db: DbSession):
    terms = current_terms(db)
    return {
        "version": terms.version,
        "content": terms.content,
        "disclaimer": "Research, not legal advice.",
    }


@router.get("/status")
def get_status(identity: Identity, db: DbSession):
    require_active_account(db, identity["sub"])
    terms = current_terms(db)
    return {
        "version": terms.version,
        "accepted": accepted_current_terms(db, identity["sub"], terms),
        "disclaimer": "Research, not legal advice.",
    }


@router.post("/accept")
def accept_terms(request: AcceptTermsRequest, identity: Identity, db: DbSession):
    require_active_account(db, identity["sub"])
    terms = current_terms(db)
    if request.version != terms.version:
        raise HTTPException(409, detail="terms_version_changed")

    user = db.scalar(select(User).where(User.clerk_user_id == identity["sub"]))
    try:
        if user is None:
            email = identity.get("email")
            if not isinstance(email, str) or not email:
                raise HTTPException(400, detail="email_claim_required")
            # app.users keeps one row per address; a Clerk account deleted and created again
            # with the same address arrives with a new Clerk id. Say so instead of crashing on
            # the unique index, which stays as the backstop.
            if db.scalar(select(User.id).where(User.email == email)) is not None:
                raise HTTPException(409, detail="email_already_registered")
            user = User(clerk_user_id=identity["sub"], email=email, role="user")
            db.add(user)
            db.flush()
        acceptance = db.scalar(
            select(TermsAcceptance).where(
                TermsAcceptance.user_id == user.id,
                TermsAcceptance.terms_version == terms.version,
            )
        )
        if acceptance is None:
            acceptance = TermsAcceptance(user_id=user.id, terms_version=terms.version)
            db.add(acceptance)
        db.commit()
        db.refresh(acceptance)
    except Exception:
        db.rollback()
        raise
    return {
        "version": terms.version,
        "accepted": True,
        "accepted_at": acceptance.accepted_at,
        "disclaimer": "Research, not legal advice.",
    }

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.auth import get_current_user, get_verified_identity, require_admin
from app.core.db import DbSession
from app.models.user import User
from app.services.terms import accepted_current_terms, current_terms
from app.services.account_access import require_active_account


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
def get_me(user: Annotated[User, Depends(get_current_user)]):
    return {
        "id": user.id,
        "clerk_user_id": user.clerk_user_id,
        "email": user.email,
        "role": user.role,
    }


@router.post("/sync")
def sync_social_sign_in(identity: Annotated[dict, Depends(get_verified_identity)], db: DbSession):
    """The frontend's social sign-in callback (sso-callback/page.tsx) calls this once Clerk has
    signed the user in, then opens "/" when terms_accepted is true and "/terms" when it is false.
    Nothing is created here: a new account gets its row when it accepts the terms at /terms/accept.
    """
    require_active_account(db, identity["sub"])
    terms = current_terms(db)
    return {"terms_accepted": accepted_current_terms(db, identity["sub"], terms)}


@router.get("/admin/users")
def get_all_users(
    admin: Annotated[User, Depends(require_admin)],
    db: DbSession,
):
    return db.scalars(select(User)).all()

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select

from app.core.config import settings
from app.core.db import DbSession
from app.models.user import User
from app.services.account_access import require_active_account
from app.services.terms import current_terms, has_current_acceptance

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def get_verified_identity(token: Annotated[str, Depends(oauth2_scheme)]) -> dict:
    """Verify Clerk identity without creating a local account."""
    if not settings.clerk_jwt_key:
        raise HTTPException(503, detail="authentication_unavailable")
    try:
        identity = jwt.decode(
            token,
            settings.clerk_jwt_key,
            algorithms=["RS256"],
            leeway=10,
            options={"require": ["sub", "exp", "nbf"]},
        )
        if not isinstance(identity.get("sub"), str) or not identity["sub"]:
            raise HTTPException(401, detail="authentication_required")
    except InvalidTokenError:
        raise HTTPException(401, detail="authentication_required") from None
    return identity


def get_current_user(
    identity: Annotated[dict, Depends(get_verified_identity)], db: DbSession
) -> User:
    require_active_account(db, identity["sub"])
    user = db.scalar(select(User).where(User.clerk_user_id == identity["sub"]))
    terms = current_terms(db)
    if user is None or not has_current_acceptance(db, user.id, terms.version):
        raise HTTPException(403, detail="terms_acceptance_required")
    return user


def require_research_user(user: Annotated[User, Depends(get_current_user)]) -> str:
    return user.clerk_user_id


def require_admin(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="admin_required",
        )

    return user


ResearchUser = Annotated[str, Depends(require_research_user)]

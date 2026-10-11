from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.auth import get_current_user, require_admin
from app.core.db import DbSession
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
def get_me(user: Annotated[User, Depends(get_current_user)]):
    return {
        "id": user.id,
        "clerk_user_id": user.clerk_user_id,
        "email": user.email,
        "role": user.role,
    }


@router.get("/admin/users")
def get_all_users(
    admin: Annotated[User, Depends(require_admin)],
    db: DbSession,
):
    return db.scalars(select(User)).all()

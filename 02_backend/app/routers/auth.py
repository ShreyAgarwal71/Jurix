from fastapi import APIRouter, Depends
from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
def get_me(
    user: User = Depends(get_current_user),
):
    return {
        "id": user.id,
        "clerk_user_id": user.clerk_user_id,
        "email": user.email,
    }
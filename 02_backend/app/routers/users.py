# GET and PATCH /users/me: the signed-in user's settings (US-04-A, T-75).

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User
from app.schemas.users import UserSettings, UserSettingsUpdate

router = APIRouter(prefix="/users", tags=["users"])

CurrentUser = Annotated[User, Depends(get_current_user)]


# Input: user
# Output: the user's email, display name, default jurisdiction, theme and walkthrough flag
# Used in: 01_frontend/src/app/settings/page.tsx
@router.get("/me", response_model=UserSettings)
def get_my_settings(user: CurrentUser) -> UserSettings:
    return UserSettings.model_validate(user)


# Input: request (only the fields to change), user, db
# Output: the saved settings
# Used in: 01_frontend/src/app/settings/page.tsx
@router.patch("/me", response_model=UserSettings)
def patch_my_settings(
    request: UserSettingsUpdate, user: CurrentUser, db: DbSession
) -> UserSettings:
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    return UserSettings.model_validate(user)

# GET and PATCH /users/me: the signed-in user's settings (US-04-A, T-75).

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.db import DbSession
from app.models.user import User
from app.schemas.users import UserSettings, UserSettingsUpdate

router = APIRouter(prefix="/users", tags=["users"])

CurrentUser = Annotated[User, Depends(get_current_user)]


# Input: user
# Output: the user's settings, with the walkthrough never seen for a WALKTHROUGH_TEST_EMAILS account
# Used in: get_my_settings and patch_my_settings
def _settings(user: User) -> UserSettings:
    stored = UserSettings.model_validate(user)
    test_emails = {
        email.strip().lower()
        for email in settings.walkthrough_test_emails.split(",")
        if email.strip()
    }
    if user.email.lower() in test_emails:
        return stored.model_copy(update={"walkthrough_seen": False})
    return stored


# Input: user
# Output: the user's email, display name, default jurisdiction, theme and walkthrough flag
# Used in: 01_frontend/src/app/settings/page.tsx
@router.get("/me", response_model=UserSettings)
def get_my_settings(user: CurrentUser) -> UserSettings:
    return _settings(user)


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
    return _settings(user)

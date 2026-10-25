from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User
from app.schemas.matters import MatterCreate, MatterResponse, MatterUpdate
from app.services import matters as matter_service

router = APIRouter(prefix="/matters", tags=["matters"])
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("", response_model=MatterResponse, status_code=201)
def post_matter(request: MatterCreate, user: CurrentUser, db: DbSession) -> MatterResponse:
    matter = matter_service.create_matter(db, user, request)
    return MatterResponse.model_validate(matter)


@router.get("", response_model=list[MatterResponse])
def get_matters(
    user: CurrentUser,
    db: DbSession,
) -> list[MatterResponse]:
    matters = matter_service.list_matters(db, user)
    return [MatterResponse.model_validate(matter) for matter in matters]


@router.get("/{matter_id}", response_model=MatterResponse)
def get_matter(
    matter_id: str,
    user: CurrentUser,
    db: DbSession,
) -> MatterResponse:
    matter = matter_service.get_matter(db, user, matter_id)
    return MatterResponse.model_validate(matter)


@router.patch("/{matter_id}", response_model=MatterResponse)
def patch_matter(
    matter_id: str,
    request: MatterUpdate,
    user: CurrentUser,
    db: DbSession,
) -> MatterResponse:
    matter = matter_service.update_matter(db, user, matter_id, request)
    return MatterResponse.model_validate(matter)

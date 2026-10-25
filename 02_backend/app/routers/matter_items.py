from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User
from app.schemas.matter_items import MatterItemCreate, MatterItemResponse
from app.services import matter_items as item_service

router = APIRouter(prefix="/matters/{matter_id}/items", tags=["matter items"])
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("", response_model=MatterItemResponse)
def post_item(
    matter_id: str, request: MatterItemCreate, user: CurrentUser, db: DbSession
) -> MatterItemResponse:
    # Return 200 for both a new reference and an already-saved reference.
    return item_service.add_matter_item(db, user, matter_id, request)


@router.get("", response_model=list[MatterItemResponse])
def get_items(matter_id: str, user: CurrentUser, db: DbSession) -> list[MatterItemResponse]:
    return item_service.list_matter_items(db, user, matter_id)


@router.delete("/{association_id}", status_code=204)
def delete_item(matter_id: str, association_id: str, user: CurrentUser, db: DbSession) -> Response:
    item_service.remove_matter_item(db, user, matter_id, association_id)
    return Response(status_code=204)

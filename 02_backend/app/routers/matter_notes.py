from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.core.auth import get_current_user
from app.core.db import DbSession
from app.models.user import User
from app.schemas.matter_notes import (
    MatterNoteResponse,
    MatterNoteWrite,
)
from app.services import matter_notes as note_service


router = APIRouter(
    prefix="/matters/{matter_id}/notes",
    tags=["matter notes"],
)

CurrentUser = Annotated[
    User,
    Depends(get_current_user),
]


@router.post(
    "",
    response_model=MatterNoteResponse,
    status_code=201,
)
def post_note(
    matter_id: str,
    request: MatterNoteWrite,
    user: CurrentUser,
    db: DbSession,
):
    return note_service.create_note(
        db,
        user,
        matter_id,
        request,
    )


@router.get(
    "",
    response_model=list[MatterNoteResponse],
)
def get_notes(
    matter_id: str,
    user: CurrentUser,
    db: DbSession,
):
    return note_service.list_notes(
        db,
        user,
        matter_id,
    )


@router.patch(
    "/{note_id}",
    response_model=MatterNoteResponse,
)
def patch_note(
    matter_id: str,
    note_id: str,
    request: MatterNoteWrite,
    user: CurrentUser,
    db: DbSession,
):
    return note_service.update_note(
        db,
        user,
        matter_id,
        note_id,
        request,
    )


@router.delete(
    "/{note_id}",
    status_code=204,
)
def delete_note(
    matter_id: str,
    note_id: str,
    user: CurrentUser,
    db: DbSession,
) -> Response:
    note_service.delete_note(
        db,
        user,
        matter_id,
        note_id,
    )

    return Response(status_code=204)
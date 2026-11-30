from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import ResearchUser, require_admin
from app.core.db import DbSession
from app.models.user import User
from app.schemas.feedback import FeedbackRequest, FeedbackResponse
from app.services.feedback import admin_feedback, admin_target, save_feedback

router = APIRouter(tags=["feedback"])


@router.post("/feedback", response_model=FeedbackResponse)
def post_feedback(
    request: FeedbackRequest,
    user_id: ResearchUser,
    db: DbSession,
):
    return save_feedback(db, user_id, request)


@router.get("/admin/feedback")
def get_feedback(
    admin: Annotated[User, Depends(require_admin)],
    db: DbSession,
):
    return admin_feedback(db)


@router.get("/admin/feedback/{feedback_id}/target")
def get_feedback_target(
    feedback_id: str,
    admin: Annotated[User, Depends(require_admin)],
    db: DbSession,
):
    return admin_target(db, feedback_id)

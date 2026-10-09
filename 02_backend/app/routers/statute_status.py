"""GET /admin/statute-status: what the statute corpus holds, for the page of the same path.

The /admin/* pages of the Sprint 1 plan (Rachel's T-20 and Noah's T-33) each get a router file
of their own, so that their owners never edit the same file.

The guard is on the router, so every route added to it needs an admin: require_admin
(app/core/auth.py, PR #8) raises 403 for anyone else, sent as request_failed until
app/core/errors.py knows admin_required. It runs after the usual 401 and the terms check, and
before the route's own dependencies.
"""

from fastapi import APIRouter, Depends

from app.core.auth import require_admin
from app.core.db import DbSession
from app.schemas.statute_status import StatuteStatusResponse
from app.services.statute_status import statute_status

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/statute-status", response_model=StatuteStatusResponse)
def get_statute_status(db: DbSession) -> StatuteStatusResponse:
    """What the statute corpus holds, counted from the database when asked."""
    return statute_status(db)

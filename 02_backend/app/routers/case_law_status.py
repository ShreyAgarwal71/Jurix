# GET /admin/case-law-status: what the case-law corpus holds, for the page of the same path.
#
# Each /admin page has its own router file (see routers/statute_status.py), so Noah and I never
# edit the same file. The guard is on the router, so every route added here needs an admin:
# require_admin (core/auth.py) answers 401 without a valid sign-in, 403 without the current
# terms or the admin role, all before the route opens its own database session.

from fastapi import APIRouter, Depends

from app.core.auth import require_admin
from app.core.db import DbSession
from app.schemas.case_law_status import CaseLawStatusResponse
from app.services.case_law_status import case_law_status

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# Input: db (one session per request)
# Output: the case-law status, counted from the database now
# Used in: 01_frontend/src/app/admin/case-law-status/page.tsx
@router.get("/case-law-status", response_model=CaseLawStatusResponse)
def get_case_law_status(db: DbSession) -> CaseLawStatusResponse:
    return case_law_status(db)

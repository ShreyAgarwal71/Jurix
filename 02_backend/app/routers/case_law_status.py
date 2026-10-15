# GET /admin/case-law-status: what the case-law corpus holds, for the page of the same path,
# plus the page's two tools: the ingestion check and the test query.
#
# Each /admin page has its own router file (see routers/statute_status.py), so Noah and I never
# edit the same file. The guard is on the router, so every route added here needs an admin:
# require_admin (core/auth.py) answers 401 without a valid sign-in, 403 without the current
# terms or the admin role, all before the route opens its own database session.

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import require_admin
from app.core.db import DbSession
from app.ingestion.case_law.check import check_all, check_sample_id, sample_list
from app.schemas.case_law_status import (
    CaseLawSearchResponse,
    CaseLawStatusResponse,
    IngestionCheckAllResponse,
    IngestionCheckResult,
    IngestionCheckSamplesResponse,
)
from app.services.case_law_status import case_law_status, search_case_law

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# Input: db (one session per request)
# Output: the case-law status, counted from the database now
# Used in: 01_frontend/src/app/admin/case-law-status/page.tsx
@router.get("/case-law-status", response_model=CaseLawStatusResponse)
def get_case_law_status(db: DbSession) -> CaseLawStatusResponse:
    return case_law_status(db)


# The test query (acceptance criterion 5): a keyword search on law.case_law_chunks only.
# Input: q (1 to 500 characters), db
# Output: up to 5 opinions with their citations
# Used in: 01_frontend/src/app/admin/case-law-status/page.tsx
@router.get("/case-law-status/search", response_model=CaseLawSearchResponse)
def get_case_law_search(
    q: Annotated[str, Query(min_length=1, max_length=500)], db: DbSession
) -> CaseLawSearchResponse:
    return search_case_law(db, q.strip())


# The ingestion check's samples (acceptance criterion 2), for the page's dropdown.
# Used in: 01_frontend/src/app/admin/case-law-status/page.tsx
@router.get("/case-law-status/check-samples", response_model=IngestionCheckSamplesResponse)
def get_check_samples() -> IngestionCheckSamplesResponse:
    return IngestionCheckSamplesResponse(samples=sample_list())


# Runs one sample through parsing and chunking. GET because it saves nothing: the check reads
# the stored samples and changes no data, however often it's called.
# Input: sample_id (from check-samples)
# Output: skipped with its reason, or the chunks a run would save; 404 for an unknown sample
# Used in: 01_frontend/src/app/admin/case-law-status/page.tsx
@router.get("/case-law-status/check", response_model=IngestionCheckResult)
def get_check(
    sample_id: Annotated[str, Query(min_length=1, max_length=64)] = "valid-livingston",
) -> IngestionCheckResult:
    result = check_sample_id(sample_id)
    if result is None:
        raise HTTPException(404, detail="sample_not_found")
    return result


# Runs every sample in order, like a run that meets bad documents and carries on. GET because
# it saves nothing.
# Used in: 01_frontend/src/app/admin/case-law-status/page.tsx
@router.get("/case-law-status/check-all", response_model=IngestionCheckAllResponse)
def get_check_all() -> IngestionCheckAllResponse:
    return check_all()

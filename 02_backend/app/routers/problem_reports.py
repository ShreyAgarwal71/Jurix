from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.core.auth import ResearchUser, require_admin
from app.core.db import DbSession
from app.models.user import User
from app.schemas.problem_reports import (
    AdminReportsResponse,
    MyReportsResponse,
    ProblemReportRequest,
    ReportCreated,
    ReportDetail,
    ResolveProblemReport,
)
from app.services.problem_reports import create_report, list_reports, resolve_report

router = APIRouter(tags=["problem reports"])

Admin = Annotated[User, Depends(require_admin)]
Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(min_length=1, max_length=64)]


@router.post("/problem-reports", response_model=ReportCreated, status_code=201)
def post_report(request: ProblemReportRequest, user_id: ResearchUser, db: DbSession):
    return create_report(db, user_id, request)


@router.get("/problem-reports/mine", response_model=MyReportsResponse)
def get_my_reports(user_id: ResearchUser, db: DbSession, limit: Limit = 20, cursor: Cursor = None):
    return list_reports(db, user_id=user_id, limit=limit, cursor=cursor)


@router.get("/admin/problem-reports", response_model=AdminReportsResponse)
def get_reports(
    admin: Admin,
    db: DbSession,
    status: Literal["open", "resolved", "all"] = "open",
    limit: Limit = 20,
    cursor: Cursor = None,
):
    return list_reports(db, user_id=None, limit=limit, cursor=cursor, status=status)


@router.patch("/admin/problem-reports/{report_id}", response_model=ReportDetail)
def patch_report(report_id: str, request: ResolveProblemReport, admin: Admin, db: DbSession):
    return resolve_report(db, report_id)

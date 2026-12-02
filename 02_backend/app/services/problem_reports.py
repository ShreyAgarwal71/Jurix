from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.problem_report import ProblemReport
from app.schemas.problem_reports import (
    AdminReportsResponse,
    MyReportsResponse,
    ProblemReportRequest,
    ReportCreated,
    ReportDetail,
    ReportSummary,
)


def summary(row: ProblemReport, *, detail=False):
    fields = {
        "report_id": row.id,
        "reference": f"R-{row.reference_number}",
        "status": row.status,
        "received_at": row.received_at,
        "description": row.description,
        "resolved_at": row.resolved_at,
    }
    if detail:
        return ReportDetail(
            **fields,
            page_address=row.page_address,
            occurred_at=row.occurred_at,
            browser=row.browser,
            last_failure=row.last_failure,
        )
    return ReportSummary(**fields)


def create_report(db: Session, user_id: str, request: ProblemReportRequest) -> ReportCreated:
    fields = request.model_dump(exclude={"last_failure"})
    row = ProblemReport(
        user_id=user_id,
        **fields,
        last_failure=request.last_failure.model_dump(mode="json") if request.last_failure else None,
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
        return ReportCreated(
            report_id=row.id,
            reference=f"R-{row.reference_number}",
            status=row.status,
            received_at=row.received_at,
        )
    except Exception:
        db.rollback()
        raise


def list_reports(db: Session, *, user_id: str | None, limit=20, cursor=None, status="all"):
    conditions = []

    if user_id is not None:
        conditions.append(ProblemReport.user_id == user_id)

    if cursor is not None:
        anchor = db.scalar(select(ProblemReport).where(*conditions, ProblemReport.id == cursor))
        if anchor is None:
            raise HTTPException(422, detail="invalid_cursor")

        conditions.append(
            or_(
                ProblemReport.received_at < anchor.received_at,
                and_(ProblemReport.received_at == anchor.received_at, ProblemReport.id > anchor.id),
            )
        )

    if status != "all":
        conditions.append(ProblemReport.status == status)

    rows = list(
        db.scalars(
            select(ProblemReport)
            .where(*conditions)
            .order_by(
                ProblemReport.received_at.desc(),
                ProblemReport.id,
            )
            .limit(limit + 1)
        )
    )
    page = rows[:limit]
    fields = {
        "reports": [summary(row, detail=user_id is None) for row in page],
        "next_cursor": page[-1].id if len(rows) > limit else None,
    }
    return AdminReportsResponse(**fields) if user_id is None else MyReportsResponse(**fields)


def resolve_report(db: Session, report_id: str) -> ReportDetail:
    try:
        row = db.scalar(
            select(ProblemReport)
            .where(ProblemReport.id == report_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise HTTPException(404, detail="problem_report_not_found")

        if row.status == "open":
            row.status = "resolved"
            row.resolved_at = func.clock_timestamp()
            db.flush()

        result = summary(row, detail=True)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise

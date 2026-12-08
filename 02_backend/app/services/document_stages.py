from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.clause import Clause
from app.models.clause_explanation import ClauseExplanation
from app.models.clause_risk import ClauseClassification, ClauseRisk
from app.models.documents import Document
from app.models.operation import Operation
from app.schemas.document_stage import DocumentStage
from app.schemas.operations import JobError
from app.services.jobs import ACTIVE_STATUSES


def document_stages(db: Session, user_id: str, document_ids: list[str]) -> dict[str, DocumentStage]:
    """Load owned documents' saved counts and jobs in two batch queries, then pick each stage.

    The second query returns the newest job of each kind (explanation and labelling) for every
    document, so up to two jobs per document. `job_for_stage` then chooses the one the stage
    describes, so a later job of one kind cannot hide a failure of the other kind.
    """
    if not document_ids:
        return {}
    counts = (
        db.execute(
            select(
                Document.id,
                func.count(Clause.id.distinct()).label("clause_count"),
                func.count(ClauseExplanation.clause_id.distinct()).label("explained_count"),
                func.count(ClauseClassification.clause_id.distinct()).label("labelled_count"),
                func.count(ClauseRisk.clause_id.distinct()).label("flagged_count"),
            )
            .outerjoin(Clause, Clause.document_id == Document.id)
            .outerjoin(ClauseExplanation, ClauseExplanation.clause_id == Clause.id)
            .outerjoin(ClauseClassification, ClauseClassification.clause_id == Clause.id)
            .outerjoin(ClauseRisk, ClauseRisk.clause_id == Clause.id)
            .where(Document.user_id == user_id, Document.id.in_(document_ids))
            .group_by(Document.id)
        )
        .mappings()
        .all()
    )
    owned_ids = [row["id"] for row in counts]
    if not owned_ids:
        return {}
    ranked = (
        select(
            Operation.id,
            func.row_number()
            .over(
                partition_by=(Operation.resource_id, Operation.operation),
                order_by=(
                    Operation.status.in_(["queued", "running"]).desc(),
                    Operation.created_at.desc(),
                    Operation.id.asc(),
                ),
            )
            .label("priority"),
        )
        .where(
            Operation.user_id == user_id,
            Operation.resource_id.in_(owned_ids),
            Operation.operation.in_(["explain_document", "classify_document"]),
        )
        .subquery()
    )
    jobs = db.scalars(
        select(Operation).join(ranked, ranked.c.id == Operation.id).where(ranked.c.priority == 1)
    )
    by_document: dict[str, list[Operation]] = {}
    for job in jobs:
        by_document.setdefault(job.resource_id, []).append(job)
    return {
        row["id"]: stage_from_job(
            job_for_stage(by_document.get(row["id"], [])),
            **{
                name: row[name]
                for name in ("clause_count", "explained_count", "labelled_count", "flagged_count")
            },
        )
        for row in counts
    }


def job_for_stage(jobs: list[Operation]) -> Operation | None:
    """Choose which of a document's newest jobs (at most one per kind) the stage describes.

    An active job wins, since its progress is what the user waits for. Otherwise a failed job
    wins, so the card keeps "Failed: <reason>" and "Try again" until that kind of job is run
    again, even when a job of the other kind finished later. Otherwise the newest job wins.
    Among equals the newer job wins, and on equal times the smaller id, as in the query.
    """
    # Sorting by id first makes max() keep the smaller id when two jobs have the same time.
    by_id = sorted(jobs, key=lambda job: job.id)
    active = [job for job in by_id if job.status in ACTIVE_STATUSES]
    failed = [job for job in by_id if job.status == "failed"]
    candidates = active or failed or by_id
    return max(candidates, key=lambda job: job.created_at, default=None)


def stage_from_job(
    job: Operation | None,
    *,
    clause_count: int,
    explained_count: int,
    labelled_count: int,
    flagged_count: int,
) -> DocumentStage:
    """Describe the selected job using persisted counts, never its cached progress."""
    stage = DocumentStage(
        name="ready",
        job_id=job.id if job else None,
        completed=None,
        total=None,
        clause_count=clause_count,
        explained_count=explained_count,
        labelled_count=labelled_count,
        flagged_count=flagged_count,
    )
    if job is None:
        return stage
    if job.operation not in ("explain_document", "classify_document"):
        raise ValueError("A document stage requires an explanation or classification job.")
    if job.status == "failed":
        stage.name = "failed"
        stage.error = JobError.model_validate(job.error)
        stage.retry_action = "explain" if job.operation == "explain_document" else "classify"
    elif job.status in ("queued", "running"):
        explaining = job.operation == "explain_document"
        stage.name = "explaining" if explaining else "labelling"
        stage.completed = explained_count if explaining else labelled_count
        stage.total = clause_count
    return stage

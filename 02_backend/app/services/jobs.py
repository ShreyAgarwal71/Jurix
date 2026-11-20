"""Model jobs (T-100; 03_documents/05 API Contract.md, section 17): one row of app.operations
per job, the work run after the response, and the envelope GET /operations/{job_id} returns.

How a job runs: the endpoint that starts one (T-72's clause explanations first) calls start_job,
which stores a queued row, or returns the job already queued or running for the same user,
operation and resource. It then hands run_job to FastAPI's background tasks
(background.add_task(run_job, job.id, work)), which claims the job (claim_job: queued becomes
running in one UPDATE, so only one worker runs it), does the work and marks the job completed
with the work's result, or failed with a safe error. The page polls the row through
GET /operations/{job_id}.

What a reader must know:
- Every change of a job is committed at once, so that a poller sees it.
- A failed job's message is ERROR_MESSAGES' (app/core/errors.py) or a JobFailure's, never an
  exception's own text: a provider's words must not reach a user.
- A job's model calls may wait as long as their turn takes: its work builds its client with
  wait_ceiling=None (app/ai/purdue_genai.py). A request's calls give up after
  MAX_WAIT_SECONDS (app/ai/pacing.py).
- A job lives in the process that runs it. When the server restarts, its jobs are gone, so the
  app's startup (app/main.py) marks every queued or running job failed with job_interrupted
  (fail_interrupted_jobs), and no job stays "running" forever.
"""

import logging
from collections.abc import Callable
from typing import Any, Literal, cast

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.ai.pacing import PACER
from app.core.db import SessionLocal
from app.core.errors import ERROR_MESSAGES, ERROR_RETRYABLE
from app.models.clause import Clause
from app.models.clause_law_lookup import ClauseLawLookup
from app.models.operation import Operation
from app.schemas.operations import JobError, JobProgress, JobResponse
from app.services.account_access import deletion_status

log = logging.getLogger(__name__)

# The statuses of a job that has not ended: one_active_job allows one such row per user,
# operation and resource.
ACTIVE_STATUSES = ("queued", "running")

# The contract's timeout code for each operation; an evaluation has none of its own, so its
# timeout is model_unavailable.
TIMEOUT_CODES = {
    "extract_facts": "extraction_timeout",
    "generate_answer": "generation_timeout",
    "explain_document": "explanation_timeout",
    "classify_document": "classification_timeout",
}


class JobFailure(Exception):
    """What a job's work raises to fail the job with a known code, such as stale_retrieval.
    Without a message, the job's message is the code's in ERROR_MESSAGES. retryable is always
    given: the contract decides it per code.
    """

    def __init__(self, code: str, message: str | None = None, *, retryable: bool) -> None:
        super().__init__(code)
        self.code = code
        self.message = ERROR_MESSAGES[code] if message is None else message
        self.retryable = ERROR_RETRYABLE.get(code, retryable)


def start_job(
    db: Session,
    user_id: str,
    operation: str,
    resource_id: str,
    total: int | None = None,
    unit: str | None = None,
    completed: int = 0,
    input_data: dict | None = None,
) -> Operation:
    """Store a new queued job and return it, or return the job already queued or running for
    this user, operation and resource (the contract's "repeat starts return the same job").
    Progress is stored only with a total: `completed` of `total` in `unit`.
    """
    job = Operation(
        user_id=user_id,
        operation=operation,
        resource_id=resource_id,
        status="queued",
        completed=None if total is None else completed,
        total=total,
        unit=None if total is None else unit,
        input_data={} if input_data is None else dict(input_data),
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        # one_active_job refused the row: the same work is already queued or running (a second
        # click, or a second tab). That job is the answer.
        db.rollback()
        active = active_job(db, user_id, operation, resource_id)
        if active is None:
            # A check of the table refused the row (a wrong operation, unit or count), or the
            # active job ended in between: this start failed.
            raise
        return active
    return job


def active_job(db: Session, user_id: str, operation: str, resource_id: str) -> Operation | None:
    """The job queued or running for this user, operation and resource, if there is one."""
    return db.scalar(
        select(Operation).where(
            Operation.user_id == user_id,
            Operation.operation == operation,
            Operation.resource_id == resource_id,
            Operation.status.in_(ACTIVE_STATUSES),
        )
    )


def latest_job(db: Session, user_id: str, operation: str, resource_id: str) -> Operation | None:
    """The job queued or running for this user, operation and resource, else the one that ended
    last, else None. Ordered by updated_at, which every change of a job moves: jobs started inside
    one transaction (a test's) share their created_at, and an ended job's last change can be later
    than a new job's start, so the active one is put first.
    """
    return db.scalar(
        select(Operation)
        .where(
            Operation.user_id == user_id,
            Operation.operation == operation,
            Operation.resource_id == resource_id,
        )
        .order_by(Operation.status.in_(ACTIVE_STATUSES).desc(), Operation.updated_at.desc())
        .limit(1)
    )


def get_job(db: Session, user_id: str, job_id: str) -> Operation:
    """This user's job with this id. Another user's id gets the same 404 job_not_found as an
    unknown one, so a 404 never tells whether an id exists.
    """
    job = db.scalar(select(Operation).where(Operation.id == job_id, Operation.user_id == user_id))
    if job is None:
        raise HTTPException(404, detail="job_not_found")
    return job


def claim_job(db: Session, job_id: str) -> Operation | None:
    """Mark the queued job running and return it; None when it is not queued any more (another
    worker claimed it first, or it already ended). One UPDATE, so two workers cannot both win."""
    result = db.execute(
        update(Operation)
        .where(Operation.id == job_id, Operation.status == "queued")
        .values(status="running")
    )
    claimed = cast(CursorResult[Any], result).rowcount
    db.commit()
    return db.get(Operation, job_id) if claimed else None


def mark_progress(db: Session, job: Operation, completed: int) -> None:
    """`completed` of the job's total are done; only for a job started with a total."""
    job.completed = completed
    db.commit()


def mark_completed(db: Session, job: Operation, result: dict) -> None:
    """The job's work is done; `result` names what it made, such as
    {"kind": "document", "document_id": "..."}.
    """
    job.status = "completed"
    job.result = result
    db.commit()


def mark_failed(
    db: Session, job: Operation, code: str, retryable: bool, message: str | None = None
) -> None:
    """The job ended without a result; the envelope shows `error` as the failure. Without a
    message, the code's own in ERROR_MESSAGES.
    """
    job.status = "failed"
    job.result = None
    error = JobError(
        code=code,
        message=ERROR_MESSAGES[code] if message is None else message,
        retryable=ERROR_RETRYABLE.get(code, retryable),
    )
    job.error = error.model_dump()
    if job.operation == "classify_document":
        # Also close an in-flight lookup when startup detects an interrupted
        # worker, or when a failure happens outside the search itself.
        clause_ids = select(Clause.id).where(Clause.document_id == job.resource_id)
        db.execute(
            update(ClauseLawLookup)
            .where(
                ClauseLawLookup.clause_id.in_(clause_ids),
                ClauseLawLookup.jurisdiction == job.input_data.get("jurisdiction"),
                ClauseLawLookup.status == "running",
            )
            .values(status="failed", error=error.model_dump())
        )
    db.commit()


def envelope(job: Operation) -> JobResponse:
    """The contract's job envelope for a stored job."""
    progress = None
    if job.total is not None:
        progress = JobProgress(
            completed=job.completed if job.completed is not None else 0,
            total=job.total,
            unit=cast(Literal["clauses", "cases"], job.unit),
        )
    return JobResponse(
        job_id=job.id,
        operation=cast(
            Literal[
                "extract_facts",
                "generate_answer",
                "explain_document",
                "classify_document",
                "evaluation",
            ],
            job.operation,
        ),
        resource_id=job.resource_id,
        status=cast(Literal["queued", "running", "completed", "failed"], job.status),
        # The shared pace's estimate, recomputed on every poll: a queued job's first call and a
        # running job's next one both wait for it. 0 once the job has ended.
        wait_seconds=PACER.wait_seconds() if job.status in ACTIVE_STATUSES else 0,
        progress=progress,
        result=job.result,
        error=JobError.model_validate(job.error) if job.error is not None else None,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def run_job(job_id: str, work: Callable[[Session, Operation], dict]) -> None:
    """Claim the job (claim_job), run its work with a session of its own and store how the job
    ended: completed with the dict the work returns, or failed with a safe error. A job that is
    not queued any more is left alone. The endpoint that starts the job has FastAPI run this
    after its response: background.add_task(run_job, job.id, work).
    """
    # SessionLocal is looked up here, when the job runs, so a test can hand the job its session.
    with SessionLocal() as db:
        queued = db.get(Operation, job_id)
        if queued is None or deletion_status(db, queued.user_id) is not None:
            return

        owner_subject = queued.user_id

        try:
            job = claim_job(db, job_id)
        except Exception:
            db.rollback()
            if deletion_status(db, owner_subject) is not None:
                return
            raise

        if job is None:
            return  # another worker runs it, or it has ended: its work must not run twice

        try:
            result = work(db, job)
            mark_completed(db, job, result)
        except Exception as error:
            # The rollback comes first: after a failed flush the session refuses every
            # statement until it is rolled back. Then the job is read again.
            db.rollback()

            # Deletion may have committed while the model call was in flight.
            # Never recreate a job, refresh a deleted row, or publish a late result.
            if deletion_status(db, owner_subject) is not None or db.get(Operation, job_id) is None:
                return

            db.refresh(job)
            if isinstance(error, JobFailure):
                mark_failed(db, job, error.code, error.retryable, error.message)
            elif isinstance(error, ModelTimeoutError):
                code = TIMEOUT_CODES.get(job.operation, "model_unavailable")
                mark_failed(db, job, code, retryable=True)
            elif isinstance(error, ModelUnavailableError):  # ModelRateLimitedError is one too
                mark_failed(db, job, "model_unavailable", retryable=True)
            else:
                log.exception("Job %s (%s) failed unexpectedly", job.id, job.operation)
                mark_failed(db, job, "internal_error", retryable=False)


def fail_interrupted_jobs(db: Session) -> int:
    """Mark every queued or running job failed with job_interrupted and return how many.

    The app calls it once as it starts (app/main.py): no job can be running then, because the
    process that ran it is gone, and without this its page would poll it forever.
    """
    jobs = list(db.scalars(select(Operation).where(Operation.status.in_(ACTIVE_STATUSES))))
    count = 0

    for job in jobs:
        if deletion_status(db, job.user_id) is not None:
            continue  # Recovery owns these jobs; do not reopen a fenced account.

        mark_failed(db, job, "job_interrupted", retryable=True)
        count += 1

    return count

import json
import logging
from typing import Literal, cast

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.clause import Clause as StoredClause
from app.models.clause_risk import ClauseClassification, ClauseRisk
from app.models.documents import Document
from app.models.operation import Operation
from app.schemas.classification import ClassificationProgress, ModelRiskLabel, RiskResponse
from app.schemas.operations import JobError
from app.services.clause_classification import (
    BATCH_SIZE,
    InvalidClassificationReply,
    classification_client,
    classify_batch,
    validate_batch,
)
from app.services.clause_law import (
    lookup_and_store_clause_law,
    pending_law_clause_ids,
    set_clause_law_state,
)
from app.services.clause_splitting import SplitClause
from app.services.documents import get_document_with_clauses
from app.services.jobs import ACTIVE_STATUSES, JobFailure, mark_progress, start_job

CLASSIFICATION_VERSION = "sprint3_risk_v1"
log = logging.getLogger(__name__)


def pending_clauses(
    db: Session,
    document_id: str,
) -> list[StoredClause]:
    """Return the next batch without classification completion records."""
    completed = select(ClauseClassification.clause_id)

    return list(
        db.scalars(
            select(StoredClause)
            .where(
                StoredClause.document_id == document_id,
                StoredClause.id.not_in(completed),
            )
            .order_by(StoredClause.position)
            .limit(BATCH_SIZE)
        )
    )


def prepare_batch(clauses: list[StoredClause]) -> list[SplitClause]:
    """Adapt stored clauses to the input used by our tested classifier."""
    if not 1 <= len(clauses) <= BATCH_SIZE:
        raise ValueError("A batch must contain between 1 and 10 clauses.")

    if len({clause.document_id for clause in clauses}) != 1:
        raise ValueError("All clauses must belong to the same document.")

    if any(not clause.id for clause in clauses):
        raise ValueError("Clauses must have stored IDs.")

    if len({clause.id for clause in clauses}) != len(clauses):
        raise ValueError("Clause IDs must be unique.")

    if len({clause.position for clause in clauses}) != len(clauses):
        raise ValueError("Clause positions must be unique.")

    return [
        SplitClause(
            position=clause.position,
            heading=clause.heading,
            text=clause.text,
            start_char=clause.start_char,
            end_char=clause.end_char,
        )
        for clause in sorted(clauses, key=lambda item: item.position)
    ]


def store_batch(
    db: Session,
    document_id: str,
    clauses: list[StoredClause],
    results: dict[str, ModelRiskLabel],
    job_id: str | None,
) -> int:
    """Stage accepted results; the caller commits them with job progress."""
    # Check our inputs before querying or writing.
    prepare_batch(clauses)

    if any(clause.document_id != document_id for clause in clauses):
        raise ValueError("Batch does not belong to the requested document.")

    clause_ids = [clause.id for clause in clauses]

    # Lock only during storage, after the model has answered.
    stored = list(
        db.scalars(
            select(StoredClause)
            .where(
                StoredClause.document_id == document_id,
                StoredClause.id.in_(clause_ids),
            )
            .order_by(StoredClause.position)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )

    if len(stored) != len(clauses):
        raise ValueError("A batch clause is no longer available.")

    # Recheck against current database text before saving anything.
    checked = validate_batch(
        json.dumps({position: label.model_dump() for position, label in results.items()}),
        prepare_batch(stored),
    )

    completed = set(
        db.scalars(
            select(ClauseClassification.clause_id).where(
                ClauseClassification.clause_id.in_(clause_ids)
            )
        )
    )
    unfinished = [clause for clause in stored if clause.id not in completed]

    for clause in unfinished:
        db.add(
            ClauseClassification(
                clause_id=clause.id,
                classification_version=CLASSIFICATION_VERSION,
                job_id=job_id,
            )
        )

    # Completion rows must exist before their dependent risk rows.
    db.flush()

    for clause in unfinished:
        label = checked[str(clause.position)]

        if label.category == "none":
            continue

        db.add(
            ClauseRisk(
                clause_id=clause.id,
                category=label.category,
                reason=label.reason,
                quote=label.quote,
                word_count=len(label.reason.split()),
            )
        )

    db.flush()
    return len(unfinished)


def classified_count(db: Session, document_id: str) -> int:
    """Count completed classifications, including none results."""
    return (
        db.scalar(
            select(func.count())
            .select_from(ClauseClassification)
            .join(
                StoredClause,
                StoredClause.id == ClauseClassification.clause_id,
            )
            .where(StoredClause.document_id == document_id)
        )
        or 0
    )


def classify_work(db: Session, job: Operation) -> dict:
    """Classify unfinished batches and persist progress after each batch."""
    document_id = job.resource_id
    jurisdiction = job.input_data.get("jurisdiction")
    if jurisdiction not in ("US-IN", "US-FED"):
        raise ValueError("Unsupported jurisdiction.")
    scope = cast(Literal["US-IN", "US-FED"], jurisdiction)
    client = None

    while True:
        batch = pending_clauses(db, document_id)
        completed = classified_count(db, document_id)

        # Commit this read transaction before waiting for the model.
        # The project's sessions retain loaded objects after commit.
        mark_progress(db, job, completed=completed)

        if not batch:
            break

        prompt_batch = prepare_batch(batch)

        if client is None:
            client = classification_client()
        try:
            results = classify_batch(client, prompt_batch)
        except InvalidClassificationReply:
            raise JobFailure(
                "classification_invalid_output",
                retryable=True,
            ) from None

        store_batch(
            db,
            document_id,
            batch,
            results,
            job_id=job.id,
        )

        # store_batch only flushes. This commit saves its rows and the
        # updated progress together.
        mark_progress(
            db,
            job,
            completed=classified_count(db, document_id),
        )

    clause_ids = pending_law_clause_ids(db, document_id, scope)
    db.commit()

    for clause_id in clause_ids:
        set_clause_law_state(db, clause_id, scope, "running")
        db.commit()
        try:
            lookup_and_store_clause_law(db, clause_id, scope)
        except Exception:
            db.rollback()
            log.exception("Law lookup failed for clause %s in scope %s", clause_id, scope)
            failure = JobFailure("clause_law_lookup_failed", retryable=True)
            set_clause_law_state(
                db,
                clause_id,
                scope,
                "failed",
                JobError(code=failure.code, message=failure.message, retryable=failure.retryable),
            )
            db.commit()
            raise failure from None

        mark_progress(
            db,
            job,
            completed=classified_count(db, document_id),
        )

    return {"kind": "document", "document_id": document_id}


def lock_owned_document(
    db: Session,
    user_id: str,
    document_id: str,
) -> None:
    """Serialize job-start decisions for one owned document."""
    document = db.scalar(
        select(Document)
        .where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
        .with_for_update()
    )
    if document is None:
        raise HTTPException(404, detail="document_not_found")


def newest_classification_job(db: Session, user_id: str, document_id: str) -> Operation | None:
    """The document's classification job that is queued or running, else the one made last.

    Its jurisdiction is the scope the document's law is shown in (classification_progress), so
    a document read and a new start must agree on which job that is.
    """
    return db.scalar(
        select(Operation)
        .where(
            Operation.user_id == user_id,
            Operation.resource_id == document_id,
            Operation.operation == "classify_document",
        )
        .order_by(
            Operation.status.in_(ACTIVE_STATUSES).desc(),
            Operation.created_at.desc(),
            Operation.id.asc(),
        )
        .limit(1)
    )


def record_finished_scope(
    db: Session, user_id: str, document_id: str, jurisdiction: str, total: int
) -> None:
    """Store a completed classify_document job for a scope that needs no more work.

    A document shows the scope and the state of its newest job (newest_classification_job).
    Without this row the page could not go back to a scope that is already finished, nor leave
    the "failed" state of a job that was stopped after its work was stored (contract section
    21: "identify the selected scope in the response"). No model call or search is made for it.
    """
    db.add(
        Operation(
            user_id=user_id,
            operation="classify_document",
            resource_id=document_id,
            status="completed",
            completed=total,
            total=total,
            unit="clauses",
            input_data={"jurisdiction": jurisdiction},
            result={"kind": "document", "document_id": document_id},
        )
    )


def start_classification(
    db: Session,
    user_id: str,
    document_id: str,
    jurisdiction: str,
) -> tuple[Operation, bool] | None:
    """Return an active job, start unfinished work, or report completion."""
    if jurisdiction not in {"US-IN", "US-FED"}:
        raise HTTPException(422, detail="unsupported_jurisdiction")

    lock_owned_document(db, user_id, document_id)

    _, clauses = get_document_with_clauses(db, user_id, document_id)

    active = db.scalar(
        select(Operation).where(
            Operation.user_id == user_id,
            Operation.resource_id == document_id,
            Operation.operation.in_(["explain_document", "classify_document"]),
            Operation.status.in_(ACTIVE_STATUSES),
        )
    )

    if active is not None:
        if active.operation != "classify_document":
            raise HTTPException(409, detail="document_busy")

        if active.input_data.get("jurisdiction") != jurisdiction:
            raise HTTPException(
                409,
                detail="classification_scope_conflict",
            )

        db.commit()
        return active, False

    completed = classified_count(db, document_id)

    scope = cast(Literal["US-IN", "US-FED"], jurisdiction)
    pending_law = pending_law_clause_ids(db, document_id, scope)

    if completed == len(clauses) and not pending_law:
        # Nothing is left to do in this scope. Unless the document's newest job already says so
        # (a completed job in this scope), record it; a repeat then stores nothing.
        shown = newest_classification_job(db, user_id, document_id)
        if shown is not None and (
            shown.status != "completed" or shown.input_data.get("jurisdiction") != jurisdiction
        ):
            record_finished_scope(db, user_id, document_id, jurisdiction, total=len(clauses))
        db.commit()
        return None

    job = start_job(
        db,
        user_id,
        "classify_document",
        document_id,
        total=len(clauses),
        unit="clauses",
        completed=completed,
        input_data={"jurisdiction": jurisdiction},
    )
    return job, True


def risks_by_clause(
    db: Session,
    document_id: str,
) -> dict[str, RiskResponse]:
    """Load saved risk labels for this document in one query."""
    rows = db.scalars(
        select(ClauseRisk)
        .join(StoredClause, StoredClause.id == ClauseRisk.clause_id)
        .where(StoredClause.document_id == document_id)
    )
    return {row.clause_id: RiskResponse.model_validate(row) for row in rows}


def classification_progress(
    db: Session,
    user_id: str,
    document_id: str,
    total: int,
    flagged: int,
) -> ClassificationProgress:
    """Read progress without starting or repeating any work."""
    job = newest_classification_job(db, user_id, document_id)

    jurisdiction = job.input_data.get("jurisdiction") if job else None
    law_completed = 0
    if jurisdiction in ("US-IN", "US-FED"):
        scope = cast(Literal["US-IN", "US-FED"], jurisdiction)
        pending = pending_law_clause_ids(db, document_id, scope)
        law_completed = flagged - len(pending)

    return ClassificationProgress(
        status=cast(
            Literal[
                "not_started",
                "queued",
                "running",
                "completed",
                "failed",
            ],
            job.status if job else "not_started",
        ),
        job_id=job.id if job else None,
        labelled=classified_count(db, document_id),
        flagged=flagged,
        total=total,
        jurisdiction=jurisdiction,
        law_completed=law_completed,
        law_total=flagged,
    )

"""Clause explanations (US-03-E, T-72; 03_documents/05 API Contract.md, sections 11 and 17): the
job that explains a stored document's clauses in plain language, how it starts, and what the
document's detail shows of it.

How it runs: POST /documents/{document_id}/explain (app/routers/explanations.py) calls
start_explanations, which starts a job (app/services/jobs.py) for the clauses that have no
explanation yet. run_job then runs explain_work, which asks the model through T-71's
explain_batch (app/services/clause_explanation.py) and stores each accepted explanation as one
row of app.clause_explanations. GET /documents/{document_id} shows the rows on their clauses and
the newest job as the document's explanation_progress.

What a reader must know:
- One model call explains up to BATCH_SIZE clauses, keyed by their positions through Shrey's
  adapter (prepare_explanation_batch). An explanation is accepted only with at most MAX_WORDS
  words and no flag of the advice rules (app/services/advice_check.py); nothing is cut to fit. A
  clause the reply left out, or explained too long or as advice, is asked once more alone, with a
  note that names the rule. A clause that fails twice is its batch's failure.
- Each batch's accepted explanations are stored, with the job's progress, before the next model
  call. A batch with a failure still stores its accepted ones, then stops the job with the
  failure's code: explanation_check_failed when an explanation was flagged as advice, else
  explanation_invalid_output. A batch whose reply cannot be read twice, or whose call times out
  or finds the service down (run_job's explanation_timeout and model_unavailable), stores
  nothing; the batches before it stay stored. "Continue explaining" starts a new job for the
  missing clauses.
- The order is stateless: the missing clauses go by position, except that a missing clause below
  the highest explained one was tried before and failed, so it goes last. A clause the model
  always fails (it runs at temperature 0) never holds back the others.
- The job commits its progress before its first model call: the progress is true from the start
  (a new job counts the clauses explained before it), and no database connection is held while
  a call waits for the shared pace (app/ai/pacing.py), which a job waits for as long as it takes.
"""

import dataclasses
from typing import Any, Literal, cast
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ai.client import AiClient
from app.models.clause import Clause as StoredClause
from app.models.clause_explanation import ClauseExplanation
from app.models.operation import Operation
from app.schemas.explanations import ExplanationProgress, ExplanationResponse
from app.services.advice_check import check_text
from app.services.classifications import lock_owned_document
from app.services.clause_explanation import (
    BATCH_SIZE,
    MAX_WORDS,
    batches,
    explain_batch,
    explanation_client,
)
from app.services.clause_explanation_adapter import prepare_explanation_batch
from app.services.documents import get_document_with_clauses
from app.services.generation import MalformedReplyError, word_count
from app.services.jobs import JobFailure, active_job, latest_job, mark_progress, start_job

# --- The job's work -------------------------------------------------------------------------------

NOTES = {  # the model never sees its earlier reply, so a note names the rule, not the slip
    "missing": "Important: the reply must include an explanation of the clause above.",
    "too_long": f"Important: the explanation must have at most {MAX_WORDS} words.",
    "flagged": (
        "Important: describe only what the clause says, in the third person; "
        "tell nobody what to do."
    ),
}


def job_client() -> AiClient:
    """The explanation client with no wait ceiling: a job waits its turn, however long."""
    return dataclasses.replace(cast(Any, explanation_client()), wait_ceiling=None)


def problem_with(text: str | None) -> str | None:
    """Why an explanation is not accepted: None when it is, else "missing", "too_long" or
    "flagged" (the advice rules of app/services/advice_check.py)."""
    if text is None:
        return "missing"
    if word_count([text]) > MAX_WORDS:
        return "too_long"
    if check_text(text):
        return "flagged"
    return None


def explain_clause_batch(
    client: AiClient, batch: list[StoredClause]
) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """One model call for up to BATCH_SIZE stored clauses, then one more explain_batch call (at
    most two model calls) alone for each clause whose explanation was left out, too long or
    flagged. Returns the accepted explanations by clause id and the failures as (clause id,
    problem). A batch reply unreadable twice raises MalformedReplyError, and the client's own
    errors pass through: in both cases the batch stores nothing.
    """
    prompt_clauses, clause_ids = prepare_explanation_batch(batch)
    replies = explain_batch(client, prompt_clauses)
    accepted, failures = {}, []
    for prompt_clause in prompt_clauses:
        clause_id = clause_ids[prompt_clause.number]
        text = replies.get(prompt_clause.number)
        problem = problem_with(text)
        if problem is not None:
            try:
                retry = explain_batch(client, [prompt_clause], note=NOTES[problem])
            except MalformedReplyError:
                retry = {}  # unreadable twice: the clause is still missing
            text = retry.get(prompt_clause.number)
            problem = problem_with(text)
        if problem is None:
            accepted[clause_id] = text
        else:
            failures.append((clause_id, problem))
    return accepted, failures


def explain_work(db: Session, job: Operation) -> dict:
    """The job's work (jobs.run_job): explain the clauses of the job's document that have no
    explanation yet, BATCH_SIZE per model call, storing each batch's accepted explanations before
    the next call. A batch with a failure stores its accepted ones and ends the job with the
    failure; the next job skips the explained clauses and tries the failed one last.
    """
    document_id = job.resource_id
    missing = unexplained_clauses(db, document_id)  # by position
    last_explained = highest_explained_position(db, document_id)  # 0 when none
    # A missing clause below the highest explained one was tried before and failed: it goes last.
    missing.sort(key=lambda clause: (clause.position < last_explained, clause.position))
    # Commits: the progress is true from the start, and the session holds no connection while
    # the pace waits (SessionLocal has expire_on_commit=False, so the clauses stay loaded).
    mark_progress(db, job, completed=stored_count(db, document_id))
    client = job_client()
    # ``batches`` currently carries a duplicate Clause type in its annotation; the stored
    # clauses are structurally the same objects, so avoid the invariant list mismatch here.
    for batch in batches(cast(list[Any], missing), BATCH_SIZE):
        try:
            accepted, failures = explain_clause_batch(client, cast(list[StoredClause], batch))
        except MalformedReplyError:
            raise JobFailure("explanation_invalid_output", retryable=True) from None
        store_explanations(db, document_id, accepted, job)
        if failures:
            flagged = any(problem == "flagged" for _, problem in failures)
            code = "explanation_check_failed" if flagged else "explanation_invalid_output"
            raise JobFailure(code, retryable=not flagged)
    return {"kind": "document", "document_id": document_id}


# --- The stored explanations ----------------------------------------------------------------------


def unexplained_clauses(db: Session, document_id: str) -> list[StoredClause]:
    """The document's clauses that have no stored explanation, by position."""
    explained = select(ClauseExplanation.clause_id).where(
        ClauseExplanation.document_id == document_id
    )
    return list(
        db.scalars(
            select(StoredClause)
            .where(StoredClause.document_id == document_id, StoredClause.id.not_in(explained))
            .order_by(StoredClause.position)
        )
    )


def highest_explained_position(db: Session, document_id: str) -> int:
    """The position of the document's last clause that has an explanation; 0 when none has."""
    highest = db.scalar(
        select(func.max(StoredClause.position))
        .join(ClauseExplanation, ClauseExplanation.clause_id == StoredClause.id)
        .where(StoredClause.document_id == document_id)
    )
    return highest or 0  # positions start at 1, so only "none" is falsy


def stored_count(db: Session, document_id: str) -> int:
    """How many of the document's clauses have a stored explanation."""
    return (
        db.scalar(
            select(func.count())
            .select_from(ClauseExplanation)
            .where(ClauseExplanation.document_id == document_id)
        )
        or 0
    )


def store_explanations(
    db: Session, document_id: str, accepted: dict[str, str], job: Operation
) -> None:
    """Store a batch's accepted explanations (by clause id) and the job's new progress in one
    commit. A clause that has an explanation already keeps it (ON CONFLICT DO NOTHING).
    """
    if not accepted:
        return
    rows = [
        {
            "id": str(uuid4()),
            "clause_id": clause_id,
            "document_id": document_id,
            "text": text,
            "word_count": word_count([text]),
            "advice_check": "not_flagged",  # problem_with found no flag
            "job_id": job.id,
        }
        for clause_id, text in accepted.items()
    ]
    db.execute(
        insert(ClauseExplanation).values(rows).on_conflict_do_nothing(index_elements=["clause_id"])
    )
    mark_progress(db, job, completed=stored_count(db, document_id))  # commits the rows too


# --- Starting a job, and the document's detail ----------------------------------------------------


def start_explanations(
    db: Session, user_id: str, document_id: str
) -> tuple[Operation, bool] | None:
    """Start explaining the user's document. None when every clause has an explanation (no job,
    no model call); else the job and whether it is new: the job already queued or running for
    the document, or a new queued one whose progress counts the clauses explained before.
    """

    lock_owned_document(db, user_id, document_id)

    if active_job(db, user_id, "classify_document", document_id) is not None:
        raise HTTPException(409, detail="document_busy")

    # 404 document_not_found for another user's document or an unknown id, before any job.
    _, clauses = get_document_with_clauses(db, user_id, document_id)
    explained = stored_count(db, document_id)
    if explained == len(clauses):
        db.commit()
        return None

    active = active_job(db, user_id, "explain_document", document_id)
    if active is not None:
        db.commit()
        return active, False
    # Of two starts at the same moment, start_job gives the second the first one's job, which
    # the endpoint then hands to run_job a second time: run_job's claim runs it only once.
    job = start_job(
        db,
        user_id,
        "explain_document",
        document_id,
        total=len(clauses),
        unit="clauses",
        completed=explained,
    )
    return job, True


def explanations_by_clause(db: Session, document_id: str) -> dict[str, ExplanationResponse]:
    """The document's stored explanations, by clause id."""
    rows = db.scalars(select(ClauseExplanation).where(ClauseExplanation.document_id == document_id))
    return {row.clause_id: ExplanationResponse.model_validate(row) for row in rows}


def explanation_progress(
    db: Session, user_id: str, document_id: str, total: int, explained: int
) -> ExplanationProgress:
    """The document's explanation_progress: `explained` of `total` clauses, with the status and
    id of the user's job queued or running for the document, else of the newest ended one, else
    not_started and no id.
    """
    job = latest_job(db, user_id, "explain_document", document_id)
    return ExplanationProgress(
        status=(
            cast(Literal["not_started", "queued", "running", "completed", "failed"], job.status)
            if job
            else "not_started"
        ),
        explained=explained,
        total=total,
        job_id=job.id if job else None,
    )

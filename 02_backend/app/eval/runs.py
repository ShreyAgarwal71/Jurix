"""The stored evaluation runs as GET /admin/evaluation and GET /admin/evaluation/{run_id} return
them (US-07-H, T-90; 03_documents/05 API Contract.md, sections 7 and 18): the list newest first,
a page at a time, and one run's detail with its comparison against the previous run.

What a reader must know:
- The list pages by a cursor, the id of the last run of the page before, as GET /documents does
  (list_documents in app/services/documents.py): the order is created_at, newest first, then the
  id, and a cursor that names no run is the contract's 422 invalid_cursor.
- The list loads neither a run's evidence nor its report (both deferred): only the summary.
- Each run's freshness compares its commit with the one the API started on (app/eval/git_info.py).
- A run is compared with the newest completed run before it, in the list's order. When that run
  used another suite_version, nothing is compared: the comparison is null and comparison_reason
  is "suite_changed", the contract's text.
"""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session, defer

from app.core.config import REPO_ROOT
from app.eval import git_info
from app.eval.compare import compare
from app.eval.git_info import GitState
from app.models.evaluation_run import EvaluationRun
from app.schemas.evaluation import RunDetail, RunSummary

# A summary needs neither of these, which can be large.
SUMMARY_ONLY = (defer(EvaluationRun.detail), defer(EvaluationRun.report_markdown))
NEWEST_FIRST = (EvaluationRun.created_at.desc(), EvaluationRun.id.asc())


def after(created_at: datetime, run_id: str) -> ColumnElement[bool]:
    """The runs that come after the run (created_at, run_id) in the list's order: older ones,
    and ones as old with a later id."""
    return or_(
        EvaluationRun.created_at < created_at,
        and_(EvaluationRun.created_at == created_at, EvaluationRun.id > run_id),
    )


def list_runs(
    db: Session, limit: int, cursor: str | None
) -> tuple[list[EvaluationRun], str | None]:
    """At most `limit` runs, newest first, after the run `cursor` names (from the start without
    one), and the cursor of the next page: None when there is no more."""
    statement = select(EvaluationRun).options(*SUMMARY_ONLY)
    if cursor is not None:
        anchor = db.execute(
            select(EvaluationRun.created_at, EvaluationRun.id).where(EvaluationRun.id == cursor)
        ).first()
        if anchor is None:
            raise HTTPException(422, detail="invalid_cursor")
        statement = statement.where(after(anchor.created_at, anchor.id))
    # One more than the page, to know whether another page follows.
    rows = list(db.scalars(statement.order_by(*NEWEST_FIRST).limit(limit + 1)))
    page = rows[:limit]
    return page, page[-1].id if len(rows) > limit else None


def get_run(db: Session, run_id: str) -> EvaluationRun:
    """The run with this id, or 404 evaluation_not_found."""
    run = db.get(EvaluationRun, run_id)
    if run is None:
        raise HTTPException(404, detail="evaluation_not_found")
    return run


def previous_completed(db: Session, run: EvaluationRun) -> EvaluationRun | None:
    """The newest completed run before `run` in the list's order, or None."""
    return db.scalar(
        select(EvaluationRun)
        .options(*SUMMARY_ONLY)
        .where(EvaluationRun.status == "completed", after(run.created_at, run.id))
        .order_by(*NEWEST_FIRST)
        .limit(1)
    )


def summary_of(run: EvaluationRun, current: GitState) -> RunSummary:
    """The run's summary: its scores, null until it has completed, and how its commit relates to
    the API's own, `current`."""
    scores = run.summary or {}
    return RunSummary(
        run_id=run.id,
        status=run.status,
        created_at=run.created_at,
        completed_at=run.completed_at,
        git_commit=run.git_commit,
        working_tree_dirty=run.working_tree_dirty,
        suite_version=run.suite_version,
        retrieval=scores.get("retrieval"),
        answers=scores.get("answers"),
        contracts=scores.get("contracts"),
        freshness=git_info.freshness(run.git_commit, run.working_tree_dirty, current, REPO_ROOT),
    )


def detail_of(db: Session, run: EvaluationRun, current: GitState) -> RunDetail:
    """The run's detail: its summary, the evidence of every case (none until it has completed),
    its report, its error, and its comparison with the newest completed run before it unless that
    run used another suite."""
    summary = summary_of(run, current)
    evidence = run.detail or {}
    previous = previous_completed(db, run)
    if previous is not None and previous.suite_version != run.suite_version:
        comparison, reason = None, "suite_changed"
    else:
        previous_summary = None if previous is None else summary_of(previous, current)
        comparison, reason = compare(summary, previous_summary), None
    return RunDetail(
        run=summary,
        retrieval_cases=evidence.get("retrieval_cases", []),
        answer_cases=evidence.get("answer_cases", []),
        contract_cases=evidence.get("contract_cases", []),
        comparison=comparison,
        comparison_reason=reason,
        report_markdown=run.report_markdown,
        error=run.error,
    )

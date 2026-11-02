"""GET /admin/evaluation and GET /admin/evaluation/{run_id} (US-07-H, T-90; 03_documents/05 API
Contract.md, section 18): the stored evaluation runs, for the admin page of the same path. The
runs are made by the command `python -m app.eval` (app/eval/__main__.py); nothing here starts one
or reads a file.

Admin-only, like the other /admin routers: require_admin answers 401 without a valid sign-in and
403 without the current terms or the admin role, before the route asks for a database session.

The commit the API runs is read once, when this module is imported (CURRENT), and every run's
freshness is measured against it: the API names the commit it started on, so it is restarted
after a pull (README, "Evaluation").
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.auth import require_admin
from app.core.config import REPO_ROOT
from app.core.db import DbSession
from app.eval import git_info
from app.eval.runs import detail_of, get_run, list_runs, summary_of
from app.schemas.evaluation import RunDetail, RunList

router = APIRouter(
    prefix="/admin/evaluation", tags=["admin"], dependencies=[Depends(require_admin)]
)

# The API's own commit and tree, read at startup. The handlers read this name when they run, so
# a test can replace it.
CURRENT = git_info.describe(REPO_ROOT)


# Output: a page of runs, newest first, the next page's cursor and the API's commit
# Used in: 01_frontend/src/app/admin/evaluation/page.tsx and the "Last evaluation" line of
# 01_frontend/src/app/admin/retrieval-benchmark/page.tsx
@router.get("", response_model=RunList)
def list_evaluation_runs(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    # No length limits: a cursor that names no run must reach the lookup, which answers the
    # contract's 422 invalid_cursor rather than a validation error.
    cursor: str | None = None,
) -> RunList:
    runs, next_cursor = list_runs(db, limit, cursor)
    return RunList(
        runs=[summary_of(run, CURRENT) for run in runs],
        next_cursor=next_cursor,
        current_commit=CURRENT.commit,
    )


# Output: one run with the evidence of every case, its comparison and its stored report
# Used in: 01_frontend/src/app/admin/evaluation/page.tsx ("Open")
@router.get("/{run_id}", response_model=RunDetail)
def read_evaluation_run(run_id: str, db: DbSession) -> RunDetail:
    return detail_of(db, get_run(db, run_id), CURRENT)

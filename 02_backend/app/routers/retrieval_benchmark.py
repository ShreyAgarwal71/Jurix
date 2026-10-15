# GET /admin/retrieval-benchmark and GET /admin/retrieval-benchmark/run: the retrieval
# benchmark (US-04-D, T-27), for the admin page of the same path.
#
# Admin-only, like the other /admin routers: require_admin answers 401 without a valid sign-in
# and 403 without the current terms or the admin role.

from fastapi import APIRouter, Depends

from app.core.auth import require_admin
from app.core.db import DbSession
from app.retrieval.benchmark import load_questions, run_benchmark
from app.schemas.retrieval_benchmark import BenchmarkQuestions, BenchmarkReport

router = APIRouter(
    prefix="/admin/retrieval-benchmark", tags=["admin"], dependencies=[Depends(require_admin)]
)


# Output: the 10 questions and their expected sources, without running anything
# Used in: 01_frontend/src/app/admin/retrieval-benchmark/page.tsx
@router.get("", response_model=BenchmarkQuestions)
def get_benchmark_questions() -> BenchmarkQuestions:
    return BenchmarkQuestions(questions=load_questions())


# Runs the 10 questions through retrieval now and reports the result. GET because it saves
# nothing: search() only reads, and the report is returned, not stored.
# Input: db
# Output: one result per question, the pass count, and how long it took
# Used in: 01_frontend/src/app/admin/retrieval-benchmark/page.tsx ("Run benchmark")
@router.get("/run", response_model=BenchmarkReport)
def get_run_benchmark(db: DbSession) -> BenchmarkReport:
    return run_benchmark(db)

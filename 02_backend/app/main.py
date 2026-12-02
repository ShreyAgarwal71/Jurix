import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.types import ExceptionHandler

from app.core.advice_middleware import AdviceLanguageMiddleware
from app.core.db import SessionLocal
from app.core.document_limits import DocumentRequestLimitMiddleware
from app.core.errors import UnhandledErrorMiddleware, http_error_handler, validation_error_handler
from app.routers import (
    answers,
    auth,
    case_law_status,
    classifications,
    clause_questions,
    documents,
    evaluation,
    explanations,
    feedback,
    glossary,
    health,
    intake,
    legal_aid,
    matter_items,
    matter_notes,
    matters,
    operations,
    problem_reports,
    research,
    retrieval,
    retrieval_benchmark,
    sources,
    statute_status,
    terms,
    users,
)
from app.services.jobs import fail_interrupted_jobs

log = logging.getLogger(__name__)

# Tests turn this off (tests/conftest.py): their TestClient must not change the dev database's
# jobs outside the test's transaction, or fail a job the running dev server owns.
FAIL_INTERRUPTED_JOBS = True


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """At startup, mark failed the jobs a previous run of the server left queued or running
    (app/services/jobs.py, fail_interrupted_jobs): their work died with that process.
    """
    if FAIL_INTERRUPTED_JOBS:
        try:
            with SessionLocal() as db:
                count = fail_interrupted_jobs(db)
            if count:
                log.warning("Marked %d interrupted jobs failed", count)
        except SQLAlchemyError:
            # The database is down or not migrated yet: start anyway; /health says which.
            log.warning("Interrupted jobs were not checked: the database is unavailable")
    yield


app = FastAPI(title="Jurix API", lifespan=lifespan)
app.add_exception_handler(
    RequestValidationError,
    cast(ExceptionHandler, validation_error_handler),
)
app.add_exception_handler(
    HTTPException,
    cast(ExceptionHandler, http_error_handler),
)

# Added before CORSMiddleware on purpose: Starlette makes the middleware added last the
# outermost, and the 500 envelope must be sent from inside the CORS layer to reach a page.
# Any middleware that must run inside both goes above this line.
app.add_middleware(DocumentRequestLimitMiddleware)
app.add_middleware(AdviceLanguageMiddleware)
app.add_middleware(UnhandledErrorMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(intake.router)
app.include_router(research.router)
app.include_router(answers.router)
app.include_router(operations.router)
app.include_router(retrieval.router)
app.include_router(statute_status.router)
app.include_router(terms.router)
app.include_router(sources.router)
app.include_router(case_law_status.router)
app.include_router(retrieval_benchmark.router)
app.include_router(matters.router)
app.include_router(matter_items.router)
app.include_router(documents.router)
app.include_router(explanations.router)
app.include_router(clause_questions.router)
app.include_router(users.router)
app.include_router(matter_notes.router)
app.include_router(evaluation.router)
app.include_router(legal_aid.router)
app.include_router(classifications.router)
app.include_router(glossary.router)
app.include_router(feedback.router)
app.include_router(problem_reports.router)

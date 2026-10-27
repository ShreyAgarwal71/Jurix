from typing import cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from starlette.types import ExceptionHandler

from app.core.advice_middleware import AdviceLanguageMiddleware
from app.core.document_limits import DocumentRequestLimitMiddleware
from app.core.errors import UnhandledErrorMiddleware, http_error_handler, validation_error_handler
from app.routers import (
    answers,
    auth,
    case_law_status,
    documents,
    health,
    intake,
    matter_items,
    matters,
    research,
    retrieval,
    retrieval_benchmark,
    sources,
    statute_status,
    terms,
    users,
)

app = FastAPI(title="Jurix API")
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
app.include_router(retrieval.router)
app.include_router(statute_status.router)
app.include_router(terms.router)
app.include_router(sources.router)
app.include_router(case_law_status.router)
app.include_router(retrieval_benchmark.router)
app.include_router(matters.router)
app.include_router(matter_items.router)
app.include_router(documents.router)
app.include_router(users.router)

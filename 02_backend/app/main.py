from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from app.core.errors import http_error_handler, validation_error_handler
from app.routers import auth, health, intake, statute_status, terms, sources, case_law_status

app = FastAPI(title="Jurix API")
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(HTTPException, http_error_handler)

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
app.include_router(statute_status.router)
app.include_router(terms.router)
app.include_router(sources.router)
app.include_router(case_law_status.router)

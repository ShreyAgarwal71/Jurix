from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from app.core.errors import http_error_handler, validation_error_handler
from app.routers import health, intake

app = FastAPI(title="Jurix API")
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(HTTPException, http_error_handler)

app.include_router(health.router)
app.include_router(intake.router)

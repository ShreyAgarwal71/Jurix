from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


def error_response(
    status: int, code: str, message: str, details: list | None = None, headers: dict | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "retryable": False,
                "details": details or [],
            },
            "request_id": str(uuid4()),
            "disclaimer": "Research, not legal advice.",
        },
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Do not return Pydantic's input values: descriptions may contain private information.
    details = [
        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
        for error in exc.errors()
    ]
    unsupported = any(
        error["loc"] == ("body", "jurisdiction") and error["type"] == "enum"
        for error in exc.errors()
    )
    return error_response(
        422,
        "unsupported_jurisdiction" if unsupported else "validation_error",
        "Choose a supported jurisdiction." if unsupported else "Check the submitted fields.",
        details,
    )


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 401:
        return error_response(
            401,
            "authentication_required",
            "Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return error_response(
        exc.status_code,
        "request_failed",
        "The request could not be completed.",
        headers=exc.headers,
    )

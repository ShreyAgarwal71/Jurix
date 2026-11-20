"""Code-specific retry decisions and mapped HTTP errors, without a database."""

import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.errors import ERROR_MESSAGES, ERROR_RETRYABLE, error_response, http_error_handler


def test_every_catalogue_entry_has_a_boolean_retry_decision():
    assert ERROR_MESSAGES.keys() == ERROR_RETRYABLE.keys()
    assert all(isinstance(value, bool) for value in ERROR_RETRYABLE.values())
    assert all(message.strip() for message in ERROR_MESSAGES.values())
    assert all(
        ERROR_MESSAGES[code].endswith("Try again.")
        for code, retryable in ERROR_RETRYABLE.items()
        if retryable
    )


@pytest.mark.parametrize(
    "code",
    [
        "research_query_not_found",
        "source_not_found",
        "invalid_content_length",
        "invalid_matter_item_type",
        "unsupported_jurisdiction",
    ],
)
def test_mapped_errors_keep_their_code_and_message(code):
    app = FastAPI()
    app.add_exception_handler(HTTPException, http_error_handler)

    @app.get("/failure")
    def failure():
        raise HTTPException(404, detail=code)

    with TestClient(app) as client:
        response = client.get("/failure")
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["message"] == ERROR_MESSAGES[code]
    assert body["error"]["retryable"] is False
    assert body["request_id"]


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (503, "invalid_matter_item_type", False),
        (400, "model_unavailable", True),
        (500, "internal_error", False),
        (502, "unknown_future_code", True),
        (400, "unknown_future_code", False),
    ],
)
def test_code_decision_overrides_status_with_unknown_code_fallback(status, code, expected):
    response = error_response(status, code, "Fixture failure.")
    assert json.loads(response.body)["error"]["retryable"] is expected


@pytest.mark.parametrize(
    ("code", "caller_flag", "expected"),
    [
        ("model_unavailable", False, True),
        ("explanation_check_failed", True, False),
        ("internal_error", True, False),
    ],
)
def test_background_job_errors_use_the_catalogue(code, caller_flag, expected):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.services.jobs import JobFailure, mark_failed

    failure = JobFailure(code, retryable=caller_flag)
    assert failure.retryable is expected
    job = SimpleNamespace(
        operation="generate_answer", status="running", result={"partial": True}, error=None
    )
    db = Mock()
    mark_failed(db, job, code, retryable=caller_flag)
    assert job.status == "failed"
    assert job.result is None
    assert job.error["retryable"] is expected
    assert job.error["message"] == ERROR_MESSAGES[code]
    db.commit.assert_called_once()


@pytest.mark.parametrize(
    ("missing_extension", "expected_code", "retryable"),
    [
        (False, "database_unavailable", True),
        (True, "database_setup_required", False),
    ],
)
def test_health_failures_have_stable_codes(missing_extension, expected_code, retryable):
    from unittest.mock import Mock

    from sqlalchemy.exc import SQLAlchemyError

    from app.core.db import get_db
    from app.routers.health import router

    db = Mock()
    if missing_extension:
        db.execute.return_value.scalar.return_value = None
    else:
        db.execute.side_effect = SQLAlchemyError("PRIVATE_DIAGNOSTIC")
    app = FastAPI()
    app.add_exception_handler(HTTPException, http_error_handler)
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == expected_code
    assert response.json()["error"]["retryable"] is retryable
    assert "PRIVATE_DIAGNOSTIC" not in response.text


def test_validation_handler_uses_catalogue_for_literal_jurisdiction():
    from typing import Literal

    from fastapi.exceptions import RequestValidationError
    from pydantic import BaseModel

    from app.core.errors import validation_error_handler

    class Payload(BaseModel):
        jurisdiction: Literal["US-IN", "US-FED"]

    app = FastAPI()
    app.add_exception_handler(RequestValidationError, validation_error_handler)

    @app.post("/sample")
    def sample(payload: Payload):
        return {"saved": True}

    with TestClient(app) as client:
        response = client.post("/sample", json={"jurisdiction": "US-CA"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_jurisdiction"
    assert response.json()["error"]["message"] == ERROR_MESSAGES["unsupported_jurisdiction"]


def test_unknown_error_uses_catalogue_without_leaking_detail():
    app = FastAPI()
    app.add_exception_handler(HTTPException, http_error_handler)

    @app.get("/failure")
    def failure():
        raise HTTPException(400, detail="PRIVATE_UNKNOWN_DETAIL")

    with TestClient(app) as client:
        response = client.get("/failure")
    assert response.json()["error"]["message"] == ERROR_MESSAGES["request_failed"]
    assert "PRIVATE_UNKNOWN_DETAIL" not in response.text

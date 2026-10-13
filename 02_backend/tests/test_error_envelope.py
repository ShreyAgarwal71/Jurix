"""An exception no handler expected must reach the browser as the contract's envelope, with the
CORS headers a page needs to read it (app/core/errors.py, UnhandledErrorMiddleware).
"""

from fastapi.testclient import TestClient

from app.core.db import get_db
from app.main import app


def broken_db():
    raise RuntimeError("the database is gone")  # stands in for any exception no handler expects


def test_an_unhandled_error_is_the_500_envelope_with_the_cors_header(caplog):
    app.dependency_overrides[get_db] = broken_db
    try:
        with TestClient(app) as client:
            response = client.get("/terms/current", headers={"Origin": "http://localhost:3000"})
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["retryable"] is False
    assert body["error"]["details"] == []
    assert body["disclaimer"] == "Research, not legal advice."
    assert "the database is gone" not in response.text  # never the exception's text
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "Unhandled error on GET /terms/current" in caplog.text  # the traceback went to the log


def test_an_expected_error_still_gets_its_own_code():
    with TestClient(app) as client:
        response = client.get("/auth/me", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"

"""T-158: problem report validation, ownership, reference numbers and admin resolution."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models import ProblemReport, User

CONTEXT = {
    "page_address": "/documents/example",
    "occurred_at": "2026-11-10T18:00:00Z",
    "browser": "Test browser",
    "last_failure": {
        "code": "classification_timeout",
        "request_id": "req-example",
        "occurred_at": "2026-11-10T17:59:00Z",
    },
    "description": "Risk labels did not finish loading.",
}


@pytest.fixture
def state():
    previous = app.dependency_overrides.copy()

    with engine.connect() as connection:
        transaction = connection.begin()

        try:
            with Session(
                bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
            ) as db:
                owner = User(
                    clerk_user_id="report-" + uuid4().hex,
                    email=uuid4().hex + "@example.test",
                )
                other = User(
                    clerk_user_id="report-other-" + uuid4().hex,
                    email=uuid4().hex + "@example.test",
                )
                admin = User(
                    clerk_user_id="report-admin-" + uuid4().hex,
                    email=uuid4().hex + "@example.test",
                    role="admin",
                )

                db.add_all([owner, other, admin])
                db.commit()

                actor = [owner]
                app.dependency_overrides[get_current_user] = lambda: actor[0]
                app.dependency_overrides[get_db] = lambda: db

                try:
                    with TestClient(app) as client:
                        yield db, client, actor, owner, other, admin
                finally:
                    app.dependency_overrides.clear()
                    app.dependency_overrides.update(previous)
        finally:
            transaction.rollback()


def create(client, **changes):
    result = client.post("/problem-reports", json=CONTEXT | changes)
    assert result.status_code == 201, result.text
    return result.json()


def test_create_keeps_context_and_uses_server_time_and_private_ownership(state):
    db, client, actor, owner, other, admin = state

    created = create(
        client,
        description="  A description with extra surrounding spaces.  ",
    )

    assert created["status"] == "open"
    assert created["reference"].startswith("R-") and created["reference"][2:].isdigit()
    assert created["report_id"] != created["reference"]

    row = db.get(ProblemReport, created["report_id"])
    assert row.user_id == owner.clerk_user_id
    assert row.page_address == CONTEXT["page_address"]
    assert row.browser == CONTEXT["browser"]
    assert row.last_failure == CONTEXT["last_failure"]
    assert row.description == "A description with extra surrounding spaces."
    assert row.received_at > datetime(2026, 11, 10, tzinfo=UTC)

    actor[0] = other
    second = create(client, last_failure=None)
    assert second["reference"] != created["reference"]

    mine = client.get("/problem-reports/mine").json()
    assert [item["report_id"] for item in mine["reports"]] == [second["report_id"]]

    assert (
        client.get(
            "/problem-reports/mine",
            params={"cursor": created["report_id"]},
        ).status_code
        == 422
    )

    actor[0] = admin
    detail = client.get("/admin/problem-reports", params={"status": "all"}).json()

    stored = next(item for item in detail["reports"] if item["report_id"] == created["report_id"])
    assert stored["last_failure"] == CONTEXT["last_failure"]
    assert "user_id" not in stored and "email" not in stored


@pytest.mark.parametrize(
    "length,expected",
    [(9, 422), (10, 201), (2000, 201), (2001, 422)],
)
def test_description_limits_count_code_points_after_trimming(state, length, expected):
    _, client, *_ = state

    response = client.post(
        "/problem-reports",
        json=CONTEXT | {"description": "  " + "🏠" * length + "  "},
    )

    assert response.status_code == expected


@pytest.mark.parametrize(
    "address",
    [
        "https://user:secret@example.test/path",
        "//example.test/path",
        "/path?token=secret",
        "/path#private",
        "/path\\secret",
        "/path\nsecret",
    ],
)
def test_refuses_origins_queries_fragments_and_control_characters(state, address):
    _, client, *_ = state

    assert (
        client.post(
            "/problem-reports",
            json=CONTEXT | {"page_address": address},
        ).status_code
        == 422
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"occurred_at": "2026-11-10T18:00:00"},
        {
            "last_failure": {
                "code": None,
                "request_id": None,
                "occurred_at": "2026-11-10T17:59:00",
            }
        },
        {"last_failure": {"code": "x", "request_id": None}},
        {"browser": "x" * 501},
        {"page_address": "/" + "x" * 2048},
        {"description": "Enough text with a NUL\x00"},
        {"user_id": "spoofed"},
        {"reference": "R-1"},
        {"status": "resolved"},
    ],
)
def test_invalid_or_spoofed_context_is_rejected(state, changes):
    _, client, *_ = state

    assert client.post("/problem-reports", json=CONTEXT | changes).status_code == 422


def test_mine_pagination_is_newest_first_and_never_exposes_another_user(state):
    _, client, actor, owner, other, _ = state

    own = [create(client)["report_id"] for _ in range(5)]

    actor[0] = other
    foreign = create(client)["report_id"]
    actor[0] = owner

    ids, cursor = [], None

    while True:
        params = {"limit": 2}

        if cursor:
            params["cursor"] = cursor

        response = client.get("/problem-reports/mine", params=params)
        assert response.status_code == 200

        page = response.json()
        ids.extend(item["report_id"] for item in page["reports"])
        cursor = page["next_cursor"]

        if cursor is None:
            break

    assert ids == own[::-1]
    assert foreign not in ids
    assert client.get("/problem-reports/mine", params={"limit": 0}).status_code == 422
    assert client.get("/problem-reports/mine", params={"limit": 101}).status_code == 422


def test_admin_resolves_idempotently_and_reporter_sees_the_saved_status(state):
    _, client, actor, owner, _, admin = state

    created = create(client)
    endpoint = f"/admin/problem-reports/{created['report_id']}"

    refused = client.patch(endpoint, json={"status": "resolved"})
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "admin_required"
    assert client.get("/admin/problem-reports").status_code == 403

    assert client.patch(
        f"/problem-reports/{created['report_id']}",
        json={"status": "resolved"},
    ).status_code in (404, 405)

    actor[0] = admin

    for body in [
        {"status": "open"},
        {"status": "resolved", "description": "Changed text"},
    ]:
        assert client.patch(endpoint, json=body).status_code == 422

    first = client.patch(endpoint, json={"status": "resolved"})
    assert first.status_code == 200 and first.json()["resolved_at"]

    again = client.patch(endpoint, json={"status": "resolved"})
    assert again.json()["resolved_at"] == first.json()["resolved_at"]

    opened = client.get("/admin/problem-reports").json()["reports"]
    assert created["report_id"] not in {row["report_id"] for row in opened}

    resolved = client.get(
        "/admin/problem-reports",
        params={"status": "resolved"},
    ).json()["reports"]
    assert created["report_id"] in {row["report_id"] for row in resolved}

    assert (
        client.patch(
            "/admin/problem-reports/missing",
            json={"status": "resolved"},
        ).status_code
        == 404
    )

    actor[0] = owner
    mine = client.get("/problem-reports/mine").json()["reports"][0]
    assert mine["status"] == "resolved"
    assert mine["resolved_at"] == first.json()["resolved_at"]
    assert mine["description"] == CONTEXT["description"]


def test_account_cleanup_removes_only_its_own_reports(state):
    from app.services.account_deletion import remove_local_rows

    db, client, actor, owner, other, _ = state

    first = create(client)["report_id"]
    actor[0] = other
    second = create(client)["report_id"]

    remove_local_rows(db, owner.clerk_user_id)
    db.commit()

    assert db.get(ProblemReport, first) is None
    assert db.get(ProblemReport, second) is not None


def test_authentication_is_required():
    with TestClient(app) as client:
        assert client.post("/problem-reports", json=CONTEXT).status_code == 401
        assert client.get("/problem-reports/mine").status_code == 401
        assert client.get("/admin/problem-reports").status_code == 401


def test_nullable_failure_fields_are_kept_without_inventing_context(state):
    db, client, *_ = state

    context = {
        "code": None,
        "request_id": None,
        "occurred_at": CONTEXT["occurred_at"],
    }

    created = create(client, last_failure=context)

    assert db.get(ProblemReport, created["report_id"]).last_failure == context


def test_private_write_fence_blocks_late_reports_after_account_deletion_starts(state):
    from sqlalchemy import func

    from app.models import AccountDeletion

    db, client, _, owner, *_ = state

    db.add(
        AccountDeletion(
            clerk_user_id=owner.clerk_user_id,
            status="completed",
        )
    )
    db.commit()

    # Authentication is stubbed by this fixture; the database must still fence the write.
    response = client.post("/problem-reports", json=CONTEXT)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "account_deletion_pending"

    assert (
        db.scalar(
            select(func.count())
            .select_from(ProblemReport)
            .where(ProblemReport.user_id == owner.clerk_user_id)
        )
        == 0
    )

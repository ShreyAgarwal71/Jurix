from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.answer import Answer
from app.models.operation import Operation
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval

OWNER = "research-navigation-owner"
T0 = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session
        finally:
            transaction.rollback()


@pytest.fixture
def client(db):
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_research_user] = lambda: OWNER

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def make_query(db, **changes):
    values = {
        "user_id": OWNER,
        "jurisdiction": "US-FED",
        "issue_category": "housing",
        "description": "I received an eviction notice and my landlord kept my deposit.",
        "facts_status": "confirmed",
        "facts_revision": 3,
        "extracted_facts": [
            {"fact_id": "original-fact", "text": "The landlord kept $900."}
        ],
        "confirmed_facts": [
            {"fact_id": "original-fact", "text": "The landlord kept $800."}
        ],
        "urgency_flags": [
            {
                "kind": "eviction_notice",
                "evidence": "eviction notice",
                "detected_by": "phrase_fallback",
            }
        ],
        "urgency_dismissed": True,
        "clarifying_questions": [],
    }

    query = ResearchQuery(**(values | changes))
    db.add(query)
    db.flush()
    return query


def make_retrieval(db, query, **changes):
    row = Retrieval(
        **(
            {
                "query_id": query.id,
                "user_id": query.user_id,
                "facts_revision": query.facts_revision,
                "status": "no_relevant_results",
                "jurisdiction": query.jurisdiction,
                "issue_category": query.issue_category,
                "search_text": query.description,
                "hits": [],
                "created_at": T0,
            }
            | changes
        )
    )

    db.add(row)
    db.flush()
    return row


def test_broaden_copies_confirmed_facts_resets_urgency_and_preserves_original(client, db):
    original = make_query(db)
    make_retrieval(db, original)
    original_facts = deepcopy(original.confirmed_facts)

    response = client.post(f"/intake/{original.id}/broaden")

    assert response.status_code == 201, response.text
    body = response.json()

    assert body["query_id"] != original.id
    assert body["jurisdiction"] == "US-IN"
    assert body["description"] == original.description
    assert body["issue_category"] == original.issue_category
    assert body["broadened_from_query_id"] == original.id
    assert body["facts_status"] == "confirmed"
    assert body["facts_revision"] == 1

    assert [fact["text"] for fact in body["facts"]] == [
        fact["text"] for fact in original_facts
    ]
    assert {fact["fact_id"] for fact in body["facts"]}.isdisjoint(
        fact["fact_id"] for fact in original_facts
    )

    assert body["urgency"] == {
        "flags": original.urgency_flags,
        "dismissed": False,
    }
    assert db.get(ResearchQuery, body["query_id"]).extracted_facts == body["facts"]

    assert original.jurisdiction == "US-FED"
    assert original.confirmed_facts == original_facts
    assert original.facts_revision == 3
    assert original.urgency_dismissed is True

    assert (
        db.scalar(
            select(func.count())
            .select_from(Retrieval)
            .where(Retrieval.user_id == OWNER)
        )
        == 1
    )

    assert client.get(f"/intake/{body['query_id']}").json() == body


@pytest.mark.parametrize(
    "invalid",
    ["indiana", "unconfirmed", "no-retrieval", "latest-found", "stale"],
)
def test_broaden_requires_current_empty_federal_search(client, db, invalid):
    query = make_query(db)

    if invalid != "no-retrieval":
        latest = make_retrieval(db, query)

    if invalid == "indiana":
        query.jurisdiction = "US-IN"

    if invalid == "unconfirmed":
        query.facts_status = "ready_for_review"

    if invalid == "latest-found":
        make_retrieval(
            db,
            query,
            status="results_found",
            created_at=T0 + timedelta(seconds=1),
        )

    if invalid == "stale":
        latest.facts_revision = 1

    db.flush()

    response = client.post(f"/intake/{query.id}/broaden")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cannot_broaden_request"

    assert (
        db.scalar(
            select(func.count())
            .select_from(ResearchQuery)
            .where(ResearchQuery.user_id == OWNER)
        )
        == 1
    )


def test_owned_readback_and_broaden_do_not_disclose_another_users_query(client, db):
    query = make_query(db, user_id="another-owner")
    make_retrieval(db, query)

    for method, suffix in [("get", ""), ("post", "/broaden")]:
        response = getattr(client, method)(f"/intake/{query.id}{suffix}")
        missing = getattr(client, method)(f"/intake/missing{suffix}")

        assert response.status_code == missing.status_code == 404
        assert response.json()["error"] == missing.json()["error"]


def test_readback_preserves_saved_review_questions(client, db):
    query = make_query(
        db,
        facts_status="needs_detail",
        confirmed_facts=None,
        extracted_facts=[],
        clarifying_questions=["When did this happen?"],
    )

    body = client.get(f"/intake/{query.id}").json()

    assert body["facts"] == []
    assert body["clarifying_questions"] == ["When did this happen?"]
    assert body["updated_at"].endswith("Z")


@pytest.mark.parametrize(
    "outcome",
    [
        "not_requested",
        "no_sources",
        "no_support",
        "answered",
        "queued",
        "running",
        "failed",
    ],
)
def test_query_picker_reports_latest_outcome_honestly(client, db, outcome):
    query = make_query(db)

    if outcome != "not_requested":
        snapshot = make_retrieval(
            db,
            query,
            status=(
                "no_relevant_results"
                if outcome == "no_sources"
                else "results_found"
            ),
        )

    if outcome in {"no_support", "answered"}:
        db.add(
            Answer(
                user_id=OWNER,
                query_id=query.id,
                retrieval_id=snapshot.id,
                facts_revision=3,
                status=(
                    "insufficient_support"
                    if outcome == "no_support"
                    else "answered"
                ),
                sentences=[],
                word_count=0,
                created_at=T0 + timedelta(seconds=1),
            )
        )

    if outcome in {"queued", "running", "failed"}:
        db.add(
            Operation(
                user_id=OWNER,
                operation="generate_answer",
                resource_id=snapshot.id,
                status=outcome,
                created_at=T0 + timedelta(seconds=2),
            )
        )

    db.flush()

    response = client.get("/research/queries")
    assert response.status_code == 200

    body = response.json()["queries"][0]

    expected = (
        "no_answer"
        if outcome in {"no_sources", "no_support"}
        else "pending"
        if outcome in {"queued", "running"}
        else outcome
    )

    assert body["answer_status"] == expected

    if outcome in {"no_sources", "no_support"}:
        assert body["cannot_answer"]["code"] == (
            "no_relevant_sources"
            if outcome == "no_sources"
            else "no_supported_answer"
        )
    else:
        assert body["cannot_answer"] is None


def test_stored_retrieval_read_is_owned_and_creates_no_new_search(client, db):
    query = make_query(db)
    snapshot = make_retrieval(db, query)

    response = client.get(f"/research/retrievals/{snapshot.id}")

    assert response.status_code == 200
    assert response.json()["cannot_answer"]["suggested_jurisdiction"] == "US-IN"

    assert (
        db.scalar(
            select(func.count())
            .select_from(Retrieval)
            .where(Retrieval.user_id == OWNER)
        )
        == 1
    )

    app.dependency_overrides[require_research_user] = lambda: "another-owner"

    assert client.get(f"/research/retrievals/{snapshot.id}").status_code == 404
"""T-96 outcomes without external model or embedding downloads."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.client import (
    ModelTimeoutError,
    ModelUnavailableError,
)
from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.answer import Answer
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.schemas.cannot_answer import NO_SUPPORT_MESSAGE
from app.schemas.retrieval import (
    NO_RELEVANT_RESULTS_MESSAGE,
    RetrievalHit,
)
from app.services import answers, retrieval
from app.services.generation import NOT_SUPPORTED
from tests.test_generation import (
    GOOD_CLAIMS,
    GOOD_REPLY,
    GOOD_VERDICTS,
    FakeAiClient,
)

OWNER = "test-cannot-answer-owner"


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


def add_query(db, jurisdiction="US-IN"):
    query = ResearchQuery(
        user_id=OWNER,
        jurisdiction=jurisdiction,
        issue_category="housing",
        description=("My landlord kept my security deposit after I moved out."),
        facts_status="confirmed",
        facts_revision=1,
        confirmed_facts=[
            {
                "fact_id": "fact-1",
                "text": "The landlord kept my deposit.",
            }
        ],
    )

    db.add(query)
    db.flush()
    return query


def add_snapshot(db):
    query = add_query(db)

    fixture_path = Path(__file__).parent / "fixtures/retrieval_security_deposit.json"
    fixture = json.loads(fixture_path.read_text())

    hits = [
        RetrievalHit.model_validate(hit).model_dump(mode="json")
        for hit in fixture["retrieval"]["hits"]
    ]

    snapshot = Retrieval(
        query_id=query.id,
        user_id=OWNER,
        facts_revision=1,
        status="results_found",
        jurisdiction="US-IN",
        issue_category="housing",
        search_text=query.description,
        hits=hits,
    )

    db.add(snapshot)
    db.flush()
    return snapshot


@pytest.mark.parametrize(
    "jurisdiction,message,actions,suggestion",
    [
        (
            "US-FED",
            "Jurix cannot answer this from federal law alone",
            ["broaden_scope", "edit_details"],
            "US-IN",
        ),
        (
            "US-IN",
            "Jurix found no relevant law for this description",
            ["edit_details"],
            None,
        ),
    ],
)
def test_empty_retrieval_has_explicit_scope_appropriate_outcome(
    client,
    db,
    monkeypatch,
    jurisdiction,
    message,
    actions,
    suggestion,
):
    query = add_query(db, jurisdiction)

    monkeypatch.setattr(
        retrieval,
        "search",
        lambda *args: [],
    )

    response = client.post(
        "/research/retrieve",
        json={"query_id": query.id},
    )

    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "no_relevant_results"
    assert body["hits"] == []
    assert body["message"] == NO_RELEVANT_RESULTS_MESSAGE

    assert body["cannot_answer"] == {
        "code": "no_relevant_sources",
        "reason": ("No source in the selected scope passed the relevance gate."),
        "message": message,
        "actions": actions,
        "suggested_jurisdiction": suggestion,
    }

    assert (
        db.get(
            Retrieval,
            body["retrieval_id"],
        ).hits
        == []
    )

    # A suggestion must not change the original request.
    assert query.jurisdiction == jurisdiction


def test_successful_retrieval_has_null_cannot_answer(
    client,
    db,
    monkeypatch,
):
    query = add_query(db)
    snapshot = add_snapshot(db)
    hit = RetrievalHit.model_validate(snapshot.hits[0])

    monkeypatch.setattr(
        retrieval,
        "search",
        lambda *args: [object()],
    )
    monkeypatch.setattr(
        retrieval,
        "hit_for",
        lambda *args: hit,
    )

    response = client.post(
        "/research/retrieve",
        json={"query_id": query.id},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "results_found"
    assert response.json()["message"] is None
    assert response.json()["cannot_answer"] is None


@pytest.mark.parametrize("with_citation", [False, True])
def test_rejected_answer_lists_saved_sources_and_reopens_unchanged(
    client,
    db,
    monkeypatch,
    with_citation,
):
    snapshot = add_snapshot(db)
    original_hits = list(snapshot.hits)

    draft = {
        "sentences": [
            {
                "sentence": "Deposits are regulated.",
                "source_ids": ([original_hits[0]["source_id"]] if with_citation else []),
            }
        ]
    }

    fake = FakeAiClient(
        [json.dumps(draft)],
        verdicts=([NOT_SUPPORTED] if with_citation else []),
    )

    monkeypatch.setattr(
        answers,
        "generation_client",
        lambda: fake,
    )

    response = client.post(
        "/research/generate",
        json={"retrieval_id": snapshot.id},
    )

    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "insufficient_support"
    assert body["sentences"] == []
    assert body["word_count"] == 0
    assert body["message"] == NO_SUPPORT_MESSAGE

    assert body["cannot_answer"] == {
        "code": "no_supported_answer",
        "reason": ("Sources were found, but no sentence passed the answer checks."),
        "message": NO_SUPPORT_MESSAGE,
        "actions": ["edit_details"],
        "suggested_jurisdiction": None,
    }

    assert body["available_sources"] == original_hits
    assert body["validation_report"]["kept_sentence_count"] == 0
    assert body["validation_report"]["removed_sentence_count"] == 1

    repeated = client.post(
        "/research/generate",
        json={"retrieval_id": snapshot.id},
    )

    assert repeated.json() == body
    assert len(fake.prompts) == 1
    assert bool(fake.judged) is with_citation

    assert (
        db.get(
            Answer,
            body["answer_id"],
        ).available_sources
        == original_hits
    )

    # Reopening must use the answer's saved evidence.
    snapshot.hits = []
    db.flush()

    reopened = client.get(
        f"/answers/{body['answer_id']}",
    )
    assert reopened.json() == body

    app.dependency_overrides[require_research_user] = lambda: "another-owner"
    assert (
        client.get(
            f"/answers/{body['answer_id']}",
        ).status_code
        == 404
    )


def test_answered_response_has_no_cannot_answer(
    client,
    db,
    monkeypatch,
):
    snapshot = add_snapshot(db)

    fake = FakeAiClient(
        [GOOD_REPLY, *GOOD_CLAIMS],
        verdicts=GOOD_VERDICTS,
    )
    monkeypatch.setattr(
        answers,
        "generation_client",
        lambda: fake,
    )

    response = client.post(
        "/research/generate",
        json={"retrieval_id": snapshot.id},
    )

    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "answered"
    assert body["sentences"]
    assert body["cannot_answer"] is None
    # Since T-134 an answered answer returns the stored hits its sentences cite (until then it
    # returned none), so the answer page can show each cited passage.
    cited = {c["source_id"] for sentence in body["sentences"] for c in sentence["citations"]}
    assert [hit["source_id"] for hit in body["available_sources"]] == [
        hit["source_id"] for hit in snapshot.hits if hit["source_id"] in cited
    ]


@pytest.mark.parametrize(
    "failure,status,code",
    [
        (
            ModelUnavailableError("offline"),
            503,
            "model_unavailable",
        ),
        (
            ModelTimeoutError("timeout"),
            504,
            "generation_timeout",
        ),
    ],
)
def test_provider_errors_are_not_legal_insufficiency(
    client,
    db,
    monkeypatch,
    failure,
    status,
    code,
):
    snapshot = add_snapshot(db)

    monkeypatch.setattr(
        answers,
        "generation_client",
        lambda: FakeAiClient([failure]),
    )

    response = client.post(
        "/research/generate",
        json={"retrieval_id": snapshot.id},
    )

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "cannot_answer" not in response.json()

    assert db.scalar(select(func.count()).select_from(Answer).where(Answer.user_id == OWNER)) == 0

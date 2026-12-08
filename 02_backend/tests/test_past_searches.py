"""T-146 checks using PostgreSQL, with only corpus search replaced by fixed hits."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models import Answer, Matter, MatterItem, Operation, ResearchQuery, Retrieval, User
from app.schemas.retrieval import RetrievalHit, RetrieveResponse
from app.services import past_searches, retrieval

OWNER = "past-search-owner"
T0 = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                yield session
        finally:
            transaction.rollback()


@pytest.fixture
def client(db):
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_research_user] = lambda: OWNER
    try:
        with TestClient(app) as value:
            yield value
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def query(db, **changes):
    row = ResearchQuery(
        **(
            {
                "id": str(uuid4()),
                "user_id": OWNER,
                "jurisdiction": "US-IN",
                "issue_category": "housing",
                "description": "My landlord retained my deposit.\nI moved out.",
                "facts_status": "confirmed",
                "facts_revision": 2,
                "confirmed_facts": [{"fact_id": "f1", "text": "The deposit was retained."}],
                "created_at": T0,
            }
            | changes
        )
    )
    db.add(row)
    db.flush()
    return row


def hit(source, rank=1, excerpt="Original passage"):
    return RetrievalHit(
        rank=rank,
        source_id=source,
        source_type="statute",
        title=source,
        citation=source,
        jurisdiction="US-IN",
        source_name="Fixture",
        source_url="https://example.test/law",
        excerpt=excerpt,
        court=None,
        decision_date=None,
        code_title="1",
        section="1",
        effective_date=None,
        corpus_refreshed_at=None,
        score=1.0,
    )


def snapshot(db, row, hits=None, **changes):
    hits = hits or []
    value = Retrieval(
        **(
            {
                "query_id": row.id,
                "user_id": row.user_id,
                "facts_revision": row.facts_revision,
                "status": "results_found" if hits else "no_relevant_results",
                "jurisdiction": row.jurisdiction,
                "issue_category": row.issue_category,
                "search_text": row.description,
                "hits": [value.model_dump(mode="json") for value in hits],
                "created_at": T0,
            }
            | changes
        )
    )
    db.add(value)
    db.flush()
    return value


def fixed_search(monkeypatch, hits):
    monkeypatch.setattr(retrieval, "search", lambda *args: hits)
    monkeypatch.setattr(
        retrieval, "hit_for", lambda db, value, rank, cache: value.model_copy(update={"rank": rank})
    )


def test_empty_history(client):
    body = client.get("/research/queries").json()
    assert body == {"queries": [], "next_cursor": None, "disclaimer": "Research, not legal advice."}


def test_pagination_ties_unconfirmed_rows_and_ownership(client, db):
    query(db, id="b", facts_status="not_extracted", confirmed_facts=None)
    query(db, id="a")
    query(db, id="new", created_at=T0 + timedelta(seconds=1))
    query(db, id="foreign", user_id="other")

    first = client.get("/research/queries?limit=2").json()
    assert [item["query_id"] for item in first["queries"]] == ["new", "a"]

    second = client.get(
        "/research/queries", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()
    assert [item["query_id"] for item in second["queries"]] == ["b"]
    assert second["next_cursor"] is None

    item = second["queries"][0]
    assert item["description_first_line"] == "My landlord retained my deposit."
    assert item["outcome"] == "not_finished"
    assert item["open_target"] == {"kind": "intake", "resource_id": "b"}
    assert item["created_at"].endswith("Z")

    for cursor in ("foreign", "missing", ""):
        response = client.get("/research/queries", params={"cursor": cursor})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_cursor"


@pytest.mark.parametrize("limit", [0, 101, -1, "bad"])
def test_bad_limits(client, limit):
    assert client.get("/research/queries", params={"limit": limit}).status_code == 422


@pytest.mark.parametrize(
    "state,outcome",
    [
        ("none", "not_finished"),
        ("empty", "no_answer"),
        ("answered", "answered"),
        ("insufficient_support", "no_answer"),
        ("queued", "not_finished"),
        ("running", "not_finished"),
        ("failed", "not_finished"),
        ("stale", "not_finished"),
    ],
)
def test_outcome_and_open_target(client, db, state, outcome):
    row = query(db)
    saved = snapshot(db, row, [] if state == "empty" else [hit("a")]) if state != "none" else None

    if state in {"answered", "insufficient_support"}:
        db.add(
            Answer(
                user_id=OWNER,
                query_id=row.id,
                retrieval_id=saved.id,
                facts_revision=2,
                status=state,
                sentences=[],
                word_count=0,
                created_at=T0 + timedelta(seconds=1),
            )
        )
    elif state in {"queued", "running", "failed"}:
        db.add(
            Operation(
                user_id=OWNER,
                operation="generate_answer",
                resource_id=saved.id,
                status=state,
                created_at=T0 + timedelta(seconds=2),
            )
        )
    elif state == "stale":
        saved.facts_revision = 1

    db.flush()
    item = client.get("/research/queries").json()["queries"][0]
    assert item["outcome"] == outcome

    expected = (
        "answer"
        if state in {"answered", "insufficient_support"}
        else ("intake" if state == "none" else "results")
    )
    assert item["open_target"]["kind"] == expected
    assert "answer_status" in item and "latest_retrieval_id" in item and "cannot_answer" in item


def test_saved_matters_include_origins_and_saved_answers_without_duplicates(client, db):
    row = query(db)
    owner = User(clerk_user_id=OWNER, email="past-search-owner@example.test")
    other = User(clerk_user_id="other", email="past-search-other@example.test")
    db.add_all([owner, other])
    db.flush()

    saved = snapshot(db, row, [hit("a")])
    answer = Answer(
        user_id=OWNER,
        query_id=row.id,
        retrieval_id=saved.id,
        facts_revision=2,
        status="answered",
        sentences=[],
        word_count=0,
    )
    db.add(answer)
    db.flush()

    origin = Matter(user_id=owner.id, name="Origin", research_query_id=row.id)
    linked = Matter(user_id=owner.id, name="Saved answer")
    foreign = Matter(user_id=other.id, name="Not yours", research_query_id=row.id)
    db.add_all([origin, linked, foreign])
    db.flush()

    for matter in (origin, linked):
        db.add(MatterItem(matter_id=matter.id, item_type="answer", item_id=answer.id))
    db.flush()

    items = client.get("/research/queries").json()["queries"][0]["saved_in_matters"]
    assert [item["name"] for item in items] == ["Origin", "Saved answer"]


def test_rerun_preserves_old_snapshot_and_answer_and_compares_passages(client, db, monkeypatch):
    row = query(db)
    old = snapshot(db, row, [hit("a", 1), hit("b", 2), hit("c", 3)])
    answer = Answer(
        user_id=OWNER,
        query_id=row.id,
        retrieval_id=old.id,
        facts_revision=2,
        status="answered",
        sentences=[],
        word_count=0,
    )
    db.add(answer)
    db.flush()

    fixed_search(monkeypatch, [hit("b", 1, "Changed passage"), hit("a", 2), hit("d", 3)])
    result = client.post(f"/research/queries/{row.id}/rerun")
    assert result.status_code == 200, result.text

    body = result.json()
    assert body["original_retrieval"]["retrieval_id"] == old.id
    assert body["new_retrieval"]["retrieval_id"] != old.id
    assert body["new_retrieval"]["facts_revision"] == 2
    assert body["comparison"]["unchanged"] is False
    assert {(c["source_id"], c["kind"]) for c in body["comparison"]["changes"]} == {
        ("a", "moved"),
        ("b", "moved"),
        ("b", "changed"),
        ("c", "disappeared"),
        ("d", "appeared"),
    }

    assert db.get(Answer, answer.id).retrieval_id == old.id
    assert db.get(Retrieval, old.id).hits[0]["source_id"] == "a"
    assert (
        db.scalar(
            select(func.count())
            .select_from(Answer)
            .where(
                Answer.user_id == OWNER,
                Answer.query_id == row.id,
            )
        )
        == 1
    )

    assert (
        db.scalar(
            select(func.count())
            .select_from(Retrieval)
            .where(
                Retrieval.user_id == OWNER,
                Retrieval.query_id == row.id,
            )
        )
        == 2
    )


@pytest.mark.parametrize("original", [False, True])
def test_empty_rerun_and_missing_baseline(client, db, monkeypatch, original):
    row = query(db)
    if original:
        snapshot(db, row)

    fixed_search(monkeypatch, [])
    body = client.post(f"/research/queries/{row.id}/rerun").json()

    assert body["new_retrieval"]["status"] == "no_relevant_results"
    assert body["new_retrieval"]["cannot_answer"] is not None
    assert body["comparison"] == {"unchanged": original, "changes": []}


def test_rerun_uses_latest_original_and_current_facts(client, db, monkeypatch):
    row = query(db)
    snapshot(db, row, [hit("a")], facts_revision=1)
    latest = snapshot(db, row, [hit("b")], created_at=T0 + timedelta(seconds=1))

    observed = []
    monkeypatch.setattr(
        retrieval, "search", lambda db, text, jurisdiction: observed.append(text) or []
    )
    body = client.post(f"/research/queries/{row.id}/rerun").json()

    assert body["original_retrieval"]["retrieval_id"] == latest.id
    assert "The deposit was retained." in observed[0]


def test_db_second_rerun_still_compares_with_the_first_search(client, db, monkeypatch):
    row = query(db)
    first = snapshot(db, row, [hit("a")])
    fixed_search(monkeypatch, [hit("b")])

    rerun = client.post(f"/research/queries/{row.id}/rerun").json()
    second = client.post(f"/research/queries/{row.id}/rerun").json()

    assert rerun["original_retrieval"]["retrieval_id"] == first.id
    assert second["original_retrieval"]["retrieval_id"] == first.id
    assert second["original_retrieval"]["retrieval_id"] != rerun["new_retrieval"]["retrieval_id"]


def test_db_rerun_after_facts_confirmed_again_compares_with_the_new_facts(client, db, monkeypatch):
    row = query(db, facts_revision=3)
    snapshot(db, row, [hit("a")], facts_revision=2)
    current = snapshot(db, row, [hit("b")], facts_revision=3, created_at=T0 + timedelta(seconds=1))
    snapshot(db, row, [hit("c")], facts_revision=3, created_at=T0 + timedelta(seconds=2))
    fixed_search(monkeypatch, [hit("b")])

    body = client.post(f"/research/queries/{row.id}/rerun").json()

    assert body["original_retrieval"]["retrieval_id"] == current.id


def answer_for(db, saved, **changes):
    value = Answer(
        **(
            {
                "user_id": OWNER,
                "query_id": saved.query_id,
                "retrieval_id": saved.id,
                "facts_revision": saved.facts_revision,
                "status": "answered",
                "sentences": [],
                "word_count": 0,
                "created_at": T0 + timedelta(seconds=1),
            }
            | changes
        )
    )
    db.add(value)
    db.flush()
    return value


def test_db_answered_request_keeps_its_answer_after_a_new_search(client, db):
    row = query(db)
    answer = answer_for(db, snapshot(db, row, [hit("a")]))
    snapshot(db, row, [hit("b")], created_at=T0 + timedelta(seconds=2))

    item = client.get("/research/queries").json()["queries"][0]

    assert item["outcome"] == "answered"
    assert item["open_target"] == {"kind": "answer", "resource_id": answer.id}


def test_db_answer_for_old_facts_is_not_kept_after_facts_confirmed_again(client, db):
    row = query(db, facts_revision=3)
    answer_for(db, snapshot(db, row, [hit("a")], facts_revision=2))
    newest = snapshot(db, row, [hit("b")], facts_revision=3, created_at=T0 + timedelta(seconds=2))

    item = client.get("/research/queries").json()["queries"][0]

    assert item["outcome"] == "not_finished"
    assert item["open_target"] == {"kind": "results", "resource_id": newest.id}


def test_db_latest_search_with_its_own_answer_is_unchanged(client, db):
    row = query(db)
    answer_for(db, snapshot(db, row, [hit("a")]))
    latest = snapshot(db, row, [hit("b")], created_at=T0 + timedelta(seconds=2))
    own = answer_for(
        db, latest, status="insufficient_support", created_at=T0 + timedelta(seconds=3)
    )

    item = client.get("/research/queries").json()["queries"][0]

    assert item["outcome"] == "no_answer"
    assert item["open_target"] == {"kind": "answer", "resource_id": own.id}


def test_rerun_requires_owned_confirmed_facts(client, db):
    unconfirmed = query(db, facts_status="not_extracted", confirmed_facts=None)
    foreign = query(db, user_id="other")

    assert client.post(f"/research/queries/{unconfirmed.id}/rerun").status_code == 409

    for value in (foreign.id, "missing"):
        response = client.post(f"/research/queries/{value}/rerun")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "query_not_found"

    assert (
        db.scalar(
            select(func.count())
            .select_from(Retrieval)
            .where(
                Retrieval.query_id.in_(
                    [
                        unconfirmed.id,
                        foreign.id,
                    ]
                )
            )
        )
        == 0
    )


def test_comparison_ignores_score_but_not_exact_passage_text():
    old = RetrieveResponse(
        retrieval_id="r1",
        query_id="q",
        facts_revision=1,
        status="results_found",
        jurisdiction="US-IN",
        issue_category="housing",
        hits=[hit("a")],
    )
    new = old.model_copy(deep=True)
    new.hits[0].score = 0.5
    assert past_searches.compare_retrievals(old, new).unchanged

    new.hits[0].excerpt += " "
    assert [value.kind for value in past_searches.compare_retrievals(old, new).changes] == [
        "changed"
    ]

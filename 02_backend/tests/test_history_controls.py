"""T-151: history deletion, saved searches, pause/resume, and ownership.

Uses migrated PostgreSQL. Each test rolls back its own rows; no model or Clerk calls.
"""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import get_verified_identity
from app.core.db import engine, get_db
from app.main import app
from app.models import (
    Answer,
    Matter,
    MatterItem,
    ResearchQuery,
    Retrieval,
    TermsAcceptance,
    TermsVersion,
    User,
)

PAYLOAD = {
    "jurisdiction": "US-IN",
    "issue_category": "housing",
    "description": "My landlord retained my deposit after I moved out.",
}


@pytest.fixture
def state():
    previous = app.dependency_overrides.copy()
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            ) as db:
                subject = "history-test-" + uuid4().hex
                owner = User(clerk_user_id=subject, email=subject + "@example.test")
                other = User(
                    clerk_user_id=subject + "-other",
                    email=subject + "-other@example.test",
                )
                db.add_all([owner, other])
                db.flush()
                version = db.scalar(
                    select(TermsVersion.version).where(TermsVersion.is_current.is_(True))
                )
                assert version is not None, "Run alembic upgrade head before pytest."
                db.add(TermsAcceptance(user_id=owner.id, terms_version=version))
                db.commit()
                app.dependency_overrides[get_db] = lambda: db
                app.dependency_overrides[get_verified_identity] = lambda: {"sub": subject}
                with TestClient(app) as client:
                    yield db, client, owner, other
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)
            transaction.rollback()


def make_query(db, user):
    row = ResearchQuery(
        user_id=user.clerk_user_id,
        **PAYLOAD,
        facts_status="confirmed",
        facts_revision=1,
        confirmed_facts=[{"fact_id": "f1", "text": "The deposit was retained."}],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def make_answer(db, query):
    retrieval = Retrieval(
        user_id=query.user_id,
        query_id=query.id,
        facts_revision=1,
        status="results_found",
        jurisdiction=query.jurisdiction,
        issue_category=query.issue_category,
        search_text=query.description,
        hits=[],
    )
    db.add(retrieval)
    db.flush()
    answer = Answer(
        user_id=query.user_id,
        query_id=query.id,
        retrieval_id=retrieval.id,
        facts_revision=1,
        status="answered",
        sentences=[{"sentence_id": "s1", "text": "The deposit was retained.", "citations": []}],
        word_count=4,
    )
    db.add(answer)
    db.commit()
    return retrieval, answer


def exists(db, model, key):
    # Query the database, avoiding ORM objects cached before SQL-function deletion.
    return db.scalar(select(func.count()).select_from(model).where(model.id == key)) > 0


def listed_ids(client):
    response = client.get("/research/queries")
    assert response.status_code == 200, response.text
    return [row["query_id"] for row in response.json()["queries"]]


def set_paused(client, paused):
    response = client.patch("/users/me", json={"history_paused": paused})
    assert response.status_code == 200, response.text
    assert response.json()["history_paused"] is paused


def start_request(client):
    response = client.post("/intake", json=PAYLOAD)
    assert response.status_code == 201, response.text
    return response.json()["query_id"]


def test_delete_removes_request_facts_retrieval_answer_and_saved_references(state):
    db, client, owner, other = state
    query = make_query(db, owner)
    retrieval, answer = make_answer(db, query)
    foreign = make_query(db, other)
    _, foreign_answer = make_answer(db, foreign)
    matter = Matter(user_id=owner.id, name="Keep this matter", research_query_id=query.id)
    db.add(matter)
    db.flush()
    item = MatterItem(matter_id=matter.id, item_type="answer", item_id=answer.id)
    db.add(item)
    db.commit()
    assert query.id in listed_ids(client)
    assert client.get(f"/answers/{answer.id}").status_code == 200

    response = client.delete(f"/research/queries/{query.id}")
    assert response.status_code == 204 and response.content == b""
    for model, key in [
        (ResearchQuery, query.id),
        (Retrieval, retrieval.id),
        (Answer, answer.id),
        (MatterItem, item.id),
    ]:
        assert not exists(db, model, key)
    assert query.id not in listed_ids(client)
    assert client.get(f"/intake/{query.id}").status_code == 404
    assert client.get(f"/research/retrievals/{retrieval.id}").status_code == 404
    assert client.get(f"/answers/{answer.id}").status_code == 404
    db.refresh(matter)
    assert matter.research_query_id is None
    assert exists(db, ResearchQuery, foreign.id)
    assert exists(db, Answer, foreign_answer.id)


def test_clear_preserves_matter_origins_and_saved_answer_requests(state):
    db, client, owner, other = state
    origin = make_query(db, owner)
    saved_answer_query = make_query(db, owner)
    unsaved = make_query(db, owner)
    foreign = make_query(db, other)
    _, saved_answer = make_answer(db, saved_answer_query)
    _, unsaved_answer = make_answer(db, unsaved)
    db.add(Matter(user_id=owner.id, name="Origin matter", research_query_id=origin.id))
    matter = Matter(user_id=owner.id, name="Answer matter")
    db.add(matter)
    db.flush()
    db.add(MatterItem(matter_id=matter.id, item_type="answer", item_id=saved_answer.id))
    db.commit()

    response = client.delete("/research/queries")
    assert response.status_code == 200
    assert response.json()["deleted_count"] == 1
    assert response.json()["kept_saved_count"] == 2
    assert set(listed_ids(client)) == {origin.id, saved_answer_query.id}
    assert not exists(db, ResearchQuery, unsaved.id)
    assert not exists(db, Answer, unsaved_answer.id)
    assert exists(db, Answer, saved_answer.id)
    assert exists(db, ResearchQuery, foreign.id)
    rows = client.get("/research/queries").json()["queries"]
    assert all(row["saved_in_matters"] for row in rows)


def test_clear_rechecks_saves_after_preview_and_covers_every_page(state):
    db, client, owner, _ = state
    for _ in range(23):
        make_query(db, owner)
    assert len(listed_ids(client)) == 20
    preview = client.get("/research/queries/deletion-preview")
    assert preview.status_code == 200
    assert preview.json()["deleted_count"] == 23
    saved = db.scalar(select(ResearchQuery).where(ResearchQuery.user_id == owner.clerk_user_id))
    db.add(Matter(user_id=owner.id, name="Saved after preview", research_query_id=saved.id))
    db.commit()

    response = client.delete("/research/queries")
    assert response.status_code == 200
    assert response.json()["deleted_count"] == 22
    assert response.json()["kept_saved_count"] == 1
    assert listed_ids(client) == [saved.id]
    assert client.delete("/research/queries").json()["deleted_count"] == 0


def test_paused_request_is_hidden_and_deleted_with_dependents_on_next_start(state):
    db, client, owner, _ = state
    recorded = make_query(db, owner)
    set_paused(client, True)
    temporary_id = start_request(client)
    temporary = db.get(ResearchQuery, temporary_id)
    db.refresh(temporary)
    assert temporary.history_recorded is False
    retrieval, answer = make_answer(db, temporary)
    for _ in range(2):
        assert listed_ids(client) == [recorded.id]
        assert client.get(f"/intake/{temporary_id}").status_code == 200
    assert exists(db, ResearchQuery, temporary_id)

    next_id = start_request(client)
    assert client.get(f"/intake/{temporary_id}").status_code == 404
    assert client.get(f"/answers/{answer.id}").status_code == 404
    assert not exists(db, Retrieval, retrieval.id)
    assert not exists(db, Answer, answer.id)
    assert exists(db, ResearchQuery, recorded.id)
    assert exists(db, ResearchQuery, next_id)
    assert listed_ids(client) == [recorded.id]


def test_resuming_records_new_requests_and_cleans_previous_temporary_work(state):
    db, client, _, _ = state
    set_paused(client, True)
    temporary_id = start_request(client)
    set_paused(client, False)
    assert exists(db, ResearchQuery, temporary_id)
    assert listed_ids(client) == []

    recorded_id = start_request(client)
    assert not exists(db, ResearchQuery, temporary_id)
    recorded = db.get(ResearchQuery, recorded_id)
    db.refresh(recorded)
    assert recorded.history_recorded is True
    assert listed_ids(client) == [recorded_id]


@pytest.mark.parametrize("via_answer", [False, True], ids=["matter-origin", "saved-answer"])
def test_saving_a_paused_request_promotes_it_and_preserves_it(state, via_answer):
    db, client, owner, _ = state
    set_paused(client, True)
    temporary = make_query(db, owner)
    if via_answer:
        _, answer = make_answer(db, temporary)
        created = client.post("/matters", json={"name": "Saved work"})
        assert created.status_code == 201, created.text
        matter_id = created.json()["id"]
        saved = client.post(
            f"/matters/{matter_id}/items",
            json={"item_type": "answer", "item_id": answer.id},
        )
        assert saved.status_code == 200, saved.text
    else:
        saved = client.post(
            "/matters", json={"name": "Saved work", "research_query_id": temporary.id}
        )
        assert saved.status_code == 201, saved.text
    db.refresh(temporary)
    assert temporary.history_recorded is True
    start_request(client)
    assert exists(db, ResearchQuery, temporary.id)
    assert temporary.id in listed_ids(client)


def test_another_users_request_is_404_and_cannot_be_deleted(state):
    db, client, _, other = state
    foreign = make_query(db, other)
    _, answer = make_answer(db, foreign)
    for query_id in [foreign.id, "missing-query"]:
        response = client.delete(f"/research/queries/{query_id}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "research_query_not_found"
    assert client.get(f"/intake/{foreign.id}").status_code == 404
    assert client.get(f"/answers/{answer.id}").status_code == 404
    assert foreign.id not in listed_ids(client)
    assert exists(db, ResearchQuery, foreign.id)
    assert exists(db, Answer, answer.id)


def test_db_clear_counts_and_deletes_only_listed_requests(state):
    db, client, owner, _ = state
    recorded = make_query(db, owner)
    unrecorded = make_query(db, owner)
    unrecorded.history_recorded = False
    db.commit()
    assert listed_ids(client) == [recorded.id]

    preview = client.get("/research/queries/deletion-preview")
    assert preview.status_code == 200
    assert preview.json()["deleted_count"] == 1

    response = client.delete("/research/queries")
    assert response.status_code == 200
    assert response.json()["deleted_count"] == 1
    assert not exists(db, ResearchQuery, recorded.id)
    assert exists(db, ResearchQuery, unrecorded.id)

    assert client.delete(f"/research/queries/{unrecorded.id}").status_code == 204
    assert not exists(db, ResearchQuery, unrecorded.id)

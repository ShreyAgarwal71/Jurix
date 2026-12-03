"""T-155: feedback API checks against migrated PostgreSQL; no external AI or Clerk calls."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models import (
    Answer,
    Clause,
    ClauseExplanation,
    ClauseQuestion,
    Document,
    Feedback,
    ResearchQuery,
    User,
)


@pytest.fixture
def state():
    old = app.dependency_overrides.copy()
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            ) as db:
                owner = User(
                    clerk_user_id="feedback-" + uuid4().hex,
                    email=uuid4().hex + "@example.test",
                    role="admin",
                )
                other = User(
                    clerk_user_id="other-" + uuid4().hex,
                    email=uuid4().hex + "@example.test",
                )

                # Isolate admin totals within this rolled-back transaction.
                db.execute(delete(Feedback))
                db.add_all([owner, other])
                db.flush()

                query = ResearchQuery(
                    user_id=owner.clerk_user_id,
                    jurisdiction="US-IN",
                    issue_category="housing",
                    description="My landlord retained the entire deposit.",
                )
                db.add(query)
                db.flush()

                answer = Answer(
                    user_id=owner.clerk_user_id,
                    query_id=query.id,
                    retrieval_id=uuid4().hex,
                    facts_revision=1,
                    status="answered",
                    sentences=[
                        {
                            "sentence_id": "s1",
                            "text": "Deposit rules apply.",
                            "citations": [],
                        }
                    ],
                    word_count=3,
                )
                doc = Document(
                    user_id=owner.clerk_user_id,
                    title="My lease",
                    kind="paste",
                    format="text",
                    text="A lease clause.",
                    character_count=15,
                    status="ready",
                )
                db.add_all([answer, doc])
                db.flush()

                clause = Clause(
                    document_id=doc.id,
                    position=1,
                    heading=None,
                    text=doc.text,
                    start_char=0,
                    end_char=15,
                )
                db.add(clause)
                db.flush()

                explanation = ClauseExplanation(
                    document_id=doc.id,
                    clause_id=clause.id,
                    text="A clear explanation.",
                    word_count=3,
                    advice_check="not_flagged",
                )
                question = ClauseQuestion(
                    user_id=owner.clerk_user_id,
                    document_id=doc.id,
                    clause_id=clause.id,
                    question="What does this mean?",
                    jurisdiction="US-IN",
                    status="answered",
                    sentences=answer.sentences,
                    word_count=3,
                )
                db.add_all([explanation, question])
                db.commit()

                app.dependency_overrides[get_db] = lambda: db
                app.dependency_overrides[get_current_user] = lambda: owner
                try:
                    with TestClient(app) as client:
                        yield db, client, owner, other, answer, doc, explanation, question
                finally:
                    app.dependency_overrides.clear()
                    app.dependency_overrides.update(old)
        finally:
            tx.rollback()


def payload(row, kind="answer", **changes):
    return {"target_type": kind, "target_id": row.id, "rating": "up", **changes}


def test_upsert_and_own_reload_preserve_answer_content(state):
    db, client, owner, _, answer, *_ = state
    original = answer.sentences.copy()

    first = client.post("/feedback", json=payload(answer))
    assert first.status_code == 200

    second = client.post(
        "/feedback",
        json=payload(
            answer,
            rating="down",
            reason="hard_to_understand",
            comment="  Explain more.  ",
        ),
    )
    assert second.status_code == 200
    assert second.json()["feedback_id"] == first.json()["feedback_id"]
    assert second.json()["comment"] == "Explain more."
    assert (
        db.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.user_id == owner.clerk_user_id)
        )
        == 1
    )

    read = client.get(f"/answers/{answer.id}")
    assert read.status_code == 200
    assert read.json()["my_feedback"]["rating"] == "down"

    db.refresh(answer)
    assert answer.sentences == original

    third = client.post(
        "/feedback",
        json=payload(answer, reason="other", comment="ignored"),
    )
    assert third.json()["reason"] is None
    assert third.json()["comment"] is None


def test_invalid_and_foreign_targets_and_admin_refusal(state):
    _, client, _, other, answer, *_ = state

    assert (
        client.post(
            "/feedback",
            json=payload(answer, rating="down"),
        ).status_code
        == 422
    )

    assert (
        client.post(
            "/feedback",
            json=payload(
                answer,
                rating="down",
                reason="other",
                comment="🏠" * 501,
            ),
        ).status_code
        == 422
    )

    assert (
        client.post(
            "/feedback",
            json=payload(
                answer,
                rating="down",
                reason="other",
                comment="🏠" * 500,
            ),
        ).status_code
        == 200
    )

    assert (
        client.post(
            "/feedback",
            json=payload(
                answer,
                rating="down",
                reason="other",
                comment="bad\x00",
            ),
        ).status_code
        == 422
    )

    app.dependency_overrides[get_current_user] = lambda: other
    assert client.post("/feedback", json=payload(answer)).status_code == 404
    assert client.get("/admin/feedback").status_code == 403


def test_explanation_and_clause_answer_read_and_admin_live_metadata(state):
    db, client, _, _, _answer, doc, explanation, question = state

    assert (
        client.post(
            "/feedback",
            json=payload(
                explanation,
                "explanation",
                rating="down",
                reason="other",
            ),
        ).status_code
        == 200
    )

    assert client.post("/feedback", json=payload(question)).status_code == 200

    detail = client.get(f"/documents/{doc.id}")
    assert detail.status_code == 200
    stored = detail.json()["clauses"][0]["explanation"]
    assert stored["explanation_id"] == explanation.id
    assert stored["my_feedback"]["rating"] == "down"

    questions = client.get(f"/documents/{doc.id}/questions").json()["questions"]
    assert questions[0]["my_feedback"]["rating"] == "up"

    doc.title = "Renamed lease"
    db.commit()

    body = client.get("/admin/feedback").json()
    assert body["totals"] == {
        "answer": {"up": 1, "down": 0},
        "explanation": {"up": 0, "down": 1},
    }
    assert body["reason_counts"]["other"] == 1
    assert body["reason_counts"]["hard_to_understand"] == 0
    assert all(item["target"]["document_title"] == "Renamed lease" for item in body["latest"])
    assert all(item["target"]["clause_position"] == 1 for item in body["latest"])
    assert "user_id" not in str(body)
    assert "email" not in str(body)


def test_deleting_targets_cascades_ratings_and_unpublished_refused(state):
    db, client, owner, _, answer, doc, explanation, question = state

    for row, kind in [
        (answer, "answer"),
        (question, "answer"),
        (explanation, "explanation"),
    ]:
        assert (
            client.post(
                "/feedback",
                json=payload(row, kind),
            ).status_code
            == 200
        )

    answer.status = "insufficient_support"
    answer.sentences = []
    answer.word_count = 0
    db.commit()

    assert client.post("/feedback", json=payload(answer)).status_code == 404

    db.execute(delete(Answer).where(Answer.id == answer.id))
    db.execute(delete(Document).where(Document.id == doc.id))
    db.commit()

    assert (
        db.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.user_id == owner.clerk_user_id)
        )
        == 0
    )


def test_admin_latest_is_limited_and_defaults_include_zeros(state):
    db, client, owner, _, answer, *_ = state

    assert client.get("/admin/feedback").json()["reason_counts"]["other"] == 0

    for _ in range(53):
        row = Answer(
            user_id=owner.clerk_user_id,
            query_id=answer.query_id,
            retrieval_id=uuid4().hex,
            facts_revision=1,
            status="answered",
            sentences=answer.sentences,
            word_count=3,
        )
        db.add(row)
        db.flush()
        assert client.post("/feedback", json=payload(row)).status_code == 200

    body = client.get("/admin/feedback").json()
    assert body["totals"]["answer"]["up"] == 53
    assert len(body["latest"]) == 50

    times = [row["updated_at"] for row in body["latest"]]
    assert times == sorted(times, reverse=True)


def test_admin_preview_is_read_only_and_restricted(state):
    _db, client, _owner, other, answer, _doc, explanation, question = state

    for row, kind in [
        (answer, "answer"),
        (question, "answer"),
        (explanation, "explanation"),
    ]:
        rating = client.post(
            "/feedback",
            json=payload(row, kind),
        ).json()
        endpoint = f"/admin/feedback/{rating['feedback_id']}/target"

        view = client.get(endpoint)
        assert view.status_code == 200
        assert view.json()["content"]["word_count"] == 3
        assert "my_feedback" not in view.json()["content"]

        old = app.dependency_overrides[get_current_user]
        app.dependency_overrides[get_current_user] = lambda: other
        assert client.get(endpoint).status_code == 403
        assert client.post("/feedback", json=payload(row, kind)).status_code == 404
        app.dependency_overrides[get_current_user] = old


ITEM_GONE = "The rated answer or explanation is no longer available. Return to the feedback list."


def test_db_admin_preview_of_a_missing_rating_names_the_missing_item(state):
    _, client, *_ = state

    view = client.get(f"/admin/feedback/{uuid4()}/target")
    assert view.status_code == 404
    assert view.json()["error"]["code"] == "feedback_item_not_found"
    assert view.json()["error"]["message"] == ITEM_GONE


def test_db_admin_preview_of_an_unavailable_rated_item_names_the_missing_item(state):
    db, client, _, _, answer, *_ = state
    rating = client.post("/feedback", json=payload(answer)).json()

    # The rating stays, but its answer is no longer a published answer.
    answer.status = "insufficient_support"
    answer.sentences = []
    answer.word_count = 0
    db.commit()
    assert db.get(Feedback, rating["feedback_id"]) is not None

    view = client.get(f"/admin/feedback/{rating['feedback_id']}/target")
    assert view.status_code == 404
    assert view.json()["error"]["code"] == "feedback_item_not_found"
    assert view.json()["error"]["message"] == ITEM_GONE


def test_db_saving_a_rating_for_a_missing_item_keeps_the_save_sentence(state):
    _, client, *_ = state

    result = client.post(
        "/feedback", json={"target_type": "answer", "target_id": str(uuid4()), "rating": "up"}
    )
    assert result.status_code == 404
    assert result.json()["error"]["code"] == "feedback_target_not_found"


def test_account_cleanup_removes_ratings_without_removing_another_account(state):
    from app.services.account_deletion import remove_local_rows

    db, client, owner, other, answer, _doc, explanation, question = state

    for row, kind in [
        (answer, "answer"),
        (question, "answer"),
        (explanation, "explanation"),
    ]:
        assert (
            client.post(
                "/feedback",
                json=payload(row, kind),
            ).status_code
            == 200
        )

    remove_local_rows(db, owner.clerk_user_id)
    db.commit()

    assert (
        db.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.user_id == owner.clerk_user_id)
        )
        == 0
    )
    assert db.get(User, other.id) is not None


def test_history_cleanup_removes_answer_feedback(state):
    db, client, owner, _, answer, *_ = state
    assert client.post("/feedback", json=payload(answer)).status_code == 200

    result = client.delete(f"/research/queries/{answer.query_id}")
    assert result.status_code == 204

    assert (
        db.scalar(
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.user_id == owner.clerk_user_id)
        )
        == 0
    )


@pytest.mark.parametrize(
    "reason",
    [
        "wrong_or_outdated_law",
        "hard_to_understand",
        "missing_something_important",
        "not_about_my_situation",
        "other",
    ],
)
def test_each_contract_reason_is_accepted_and_counted(state, reason):
    _, client, _, _, answer, *_ = state

    result = client.post(
        "/feedback",
        json=payload(answer, rating="down", reason=reason),
    )
    assert result.status_code == 200
    assert result.json()["reason"] == reason

    summary = client.get("/admin/feedback").json()
    assert summary["reason_counts"][reason] == 1
    assert sum(summary["reason_counts"].values()) == 1


def test_replacement_updates_totals_and_reason_counts_without_an_extra_vote(state):
    _, client, _, _, answer, *_ = state

    first = client.post(
        "/feedback",
        json=payload(answer, rating="down", reason="other"),
    )
    second = client.post(
        "/feedback",
        json=payload(answer, rating="down", reason="hard_to_understand"),
    )
    assert first.json()["feedback_id"] == second.json()["feedback_id"]

    totals = client.get("/admin/feedback").json()
    assert totals["totals"]["answer"] == {"up": 0, "down": 1}
    assert totals["reason_counts"]["other"] == 0
    assert totals["reason_counts"]["hard_to_understand"] == 1

    client.post("/feedback", json=payload(answer))
    totals = client.get("/admin/feedback").json()
    assert totals["totals"]["answer"] == {"up": 1, "down": 0}
    assert sum(totals["reason_counts"].values()) == 0


def test_invalid_reason_and_spoofed_owner_are_rejected(state):
    _, client, _, other, answer, *_ = state

    assert (
        client.post(
            "/feedback",
            json=payload(answer, rating="down", reason="unknown"),
        ).status_code
        == 422
    )

    assert (
        client.post(
            "/feedback",
            json=payload(answer, user_id=other.clerk_user_id),
        ).status_code
        == 422
    )

    empty = client.post(
        "/feedback",
        json=payload(answer, rating="down", reason="other", comment="   "),
    )
    assert empty.status_code == 200
    assert empty.json()["comment"] is None


def test_non_admin_can_rate_their_own_response_but_cannot_read_admin_feedback(state):
    db, client, owner, _, answer, *_ = state
    owner.role = "user"
    db.commit()

    assert client.post("/feedback", json=payload(answer)).status_code == 200

    refusal = client.get("/admin/feedback")
    assert refusal.status_code == 403
    assert refusal.json()["error"]["code"] == "admin_required"

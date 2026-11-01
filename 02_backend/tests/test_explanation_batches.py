"""Specification of the explanation job's batches and checks (US-03-E, T-74): batches of ten,
the 60-word cap, a failed batch and the re-run, the stateless order, the flagged clause, the
missing clause, the malformed replies and the shared pace (app/services/explanations.py).

Every test needs the Docker database running and migrated (app.clause_explanations) and runs
inside a transaction that is rolled back at the end, as in tests/test_explanations.py (T-72),
whose documents and reply builders these tests share. The model is tests/test_generation.py's
FakeAiClient (canned replies, every prompt kept), except in the pace test, which runs a real
PurdueGenAiClient against a fake post_json: no test calls a real model.

In TestClient, a background task runs before client.post returns, so the job has ended by the
test's next line. Inside a job, a FakeAiClient out of replies fails the job with internal_error
instead of the test, so every test checks the prompts sent and the job's final status.
"""

import re
from collections.abc import Callable, Iterator
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import purdue_genai
from app.ai.client import ModelUnavailableError
from app.ai.pacing import MAX_WAIT_SECONDS
from app.ai.purdue_genai import PurdueGenAiClient
from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.core.errors import ERROR_MESSAGES
from app.main import app
from app.models.clause import Clause
from app.models.clause_explanation import ClauseExplanation
from app.services import explanations, jobs
from app.services.clause_explanation import RETRY_NOTE
from app.services.explanations import NOTES
from tests.test_explanations import LONG_TEXT, OWNER, good, paste, reply
from tests.test_generation import FakeAiClient
from tests.test_pacing import fake_pacer

SEVENTY_WORDS = " ".join(["rent"] * 70)  # over the 60 a stored explanation may have
FLAGGED = "You should sue the landlord."  # advice: the second_person_directive rule


def tags(prompt: str) -> list[int]:
    """The clause positions a prompt asks about, in the prompt's order."""
    return [int(number) for number in re.findall(r'<clause number="(\d+)">', prompt)]


def explained_positions(session: Session, document_id: str) -> list[int]:
    """The positions of the document's clauses that have a stored explanation."""
    return list(
        session.scalars(
            select(Clause.position)
            .join(ClauseExplanation, ClauseExplanation.clause_id == Clause.id)
            .where(Clause.document_id == document_id)
            .order_by(Clause.position)
        )
    )


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """A client signed in as OWNER whose requests read and write through `session`."""

    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: OWNER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


@pytest.fixture
def job_session(session: Session, monkeypatch: pytest.MonkeyPatch) -> Session:
    """`session`, which run_job then uses instead of opening a session of its own."""
    monkeypatch.setattr(jobs, "SessionLocal", lambda: nullcontext(session))
    return session


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Callable[[list], FakeAiClient]:
    """Makes a FakeAiClient with the given replies the model of the jobs that follow, and
    returns it. job_client itself is replaced: dataclasses.replace takes no FakeAiClient.
    """

    def use(replies: list[str | Exception]) -> FakeAiClient:
        fake = FakeAiClient(replies)
        monkeypatch.setattr(explanations, "job_client", lambda: fake)
        return fake

    return use


# --- T-74: batches, the checks, a failed batch, the re-run and the pace ---------------------------


def test_db_twelve_clauses_are_explained_in_two_calls_of_ten_and_two(client, job_session, model):
    document_id = paste(job_session)
    fake = model([reply(good(range(1, 11))), reply(good([11, 12]))])

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    assert [tags(prompt) for prompt in fake.prompts] == [list(range(1, 11)), [11, 12]]
    assert client.get(f"/operations/{job_id}").json()["status"] == "completed"
    assert explained_positions(job_session, document_id) == list(range(1, 13))


def test_db_an_explanation_over_60_words_is_asked_again_alone_then_fails_its_batch(
    client, job_session, model
):
    document_id = paste(job_session)
    fake = model([reply({**good(range(1, 11)), 3: SEVENTY_WORDS}), reply({3: SEVENTY_WORDS})])

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    # The batch, then clause 3 alone with the note; the second batch is never asked.
    assert [tags(prompt) for prompt in fake.prompts] == [list(range(1, 11)), [3]]
    assert fake.prompts[1].endswith(NOTES["too_long"])
    job = client.get(f"/operations/{job_id}").json()
    assert job["status"] == "failed"
    assert job["error"]["code"] == "explanation_invalid_output"
    assert job["error"]["message"] == ERROR_MESSAGES["explanation_invalid_output"]
    assert job["error"]["retryable"] is True
    assert job["progress"]["completed"] == 9
    # Nothing is cut to fit: clause 3 has no explanation, the batch's other nine are stored.
    assert explained_positions(job_session, document_id) == [1, 2, 4, 5, 6, 7, 8, 9, 10]


def test_db_a_failed_batch_keeps_the_finished_clauses_and_a_new_start_explains_the_rest(
    client, job_session, model
):
    document_id = paste(job_session)
    model([reply(good(range(1, 11))), ModelUnavailableError("x")])
    first_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    first = client.get(f"/operations/{first_id}").json()
    detail = client.get(f"/documents/{document_id}").json()
    assert first["status"] == "failed"
    assert first["error"]["code"] == "model_unavailable"
    assert explained_positions(job_session, document_id) == list(range(1, 11))
    assert [clause["explanation"] is None for clause in detail["clauses"]] == (
        [False] * 10 + [True] * 2
    )
    assert detail["explanation_progress"] == {
        "status": "failed",
        "explained": 10,
        "total": 12,
        "job_id": first_id,
    }

    # "Continue explaining": a new job for the two missing clauses only.
    fake = model([reply(good([11, 12]))])
    response = client.post(f"/documents/{document_id}/explain")

    assert response.status_code == 202
    second_id = response.json()["job_id"]
    assert second_id != first_id
    assert response.json()["progress"] == {"completed": 10, "total": 12, "unit": "clauses"}
    assert [tags(prompt) for prompt in fake.prompts] == [[11, 12]]
    second = client.get(f"/operations/{second_id}").json()
    assert second["status"] == "completed"
    assert second["progress"] == {"completed": 12, "total": 12, "unit": "clauses"}


def test_db_a_clause_that_failed_before_goes_last_in_the_next_job(client, job_session, model):
    document_id = paste(job_session, LONG_TEXT)
    # Job 1: clause 2 is flagged twice, so the job stops after the first batch.
    model([reply({**good(range(1, 11)), 2: FLAGGED}), reply({2: FLAGGED})])
    first_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]
    assert client.get(f"/operations/{first_id}").json()["error"]["code"] == (
        "explanation_check_failed"
    )
    assert explained_positions(job_session, document_id) == [1, *range(3, 11)]

    fake = model([reply(good(range(11, 21))), reply(good([2, *range(21, 26)]))])
    response = client.post(f"/documents/{document_id}/explain")

    # Clause 2 sits below the highest explained clause (10), so it was tried before: the other
    # missing clauses go first. The adapter writes a batch's clauses in position order.
    assert [tags(prompt) for prompt in fake.prompts] == [
        list(range(11, 21)),
        [2, 21, 22, 23, 24, 25],
    ]
    assert response.json()["progress"] == {"completed": 9, "total": 25, "unit": "clauses"}
    second = client.get(f"/operations/{response.json()['job_id']}").json()
    assert second["status"] == "completed"
    assert second["progress"] == {"completed": 25, "total": 25, "unit": "clauses"}
    assert explained_positions(job_session, document_id) == list(range(1, 26))


def test_db_an_explanation_flagged_twice_as_advice_is_not_stored_and_fails_the_job(
    client, job_session, model
):
    document_id = paste(job_session)
    fake = model([reply({**good(range(1, 11)), 5: FLAGGED}), reply({5: FLAGGED})])

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    assert [tags(prompt) for prompt in fake.prompts] == [list(range(1, 11)), [5]]
    assert fake.prompts[1].endswith(NOTES["flagged"])
    job = client.get(f"/operations/{job_id}").json()
    assert job["status"] == "failed"
    assert job["error"]["code"] == "explanation_check_failed"
    assert job["error"]["message"] == ERROR_MESSAGES["explanation_check_failed"]
    assert job["error"]["retryable"] is False
    assert explained_positions(job_session, document_id) == [1, 2, 3, 4, 6, 7, 8, 9, 10]


def test_db_a_clause_the_reply_left_out_is_asked_again_alone(client, job_session, model):
    document_id = paste(job_session)
    fake = model(
        [
            reply(good([1, 2, 3, 4, 5, 6, 8, 9, 10])),
            reply(good([7])),
            reply(good([11, 12])),
        ]
    )

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    assert [tags(prompt) for prompt in fake.prompts] == [list(range(1, 11)), [7], [11, 12]]
    assert fake.prompts[1].endswith(NOTES["missing"])
    job = client.get(f"/operations/{job_id}").json()
    assert job["status"] == "completed"
    assert job["progress"] == {"completed": 12, "total": 12, "unit": "clauses"}
    assert explained_positions(job_session, document_id) == list(range(1, 13))


def test_db_a_batch_reply_unreadable_twice_fails_the_job_and_stores_none_of_the_batch(
    client, job_session, model
):
    document_id = paste(job_session)
    fake = model(["not json", "not json"])

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    assert len(fake.prompts) == 2
    assert fake.prompts[1].endswith(RETRY_NOTE)  # explain_batch's own retry
    job = client.get(f"/operations/{job_id}").json()
    assert job["status"] == "failed"
    assert job["error"]["code"] == "explanation_invalid_output"
    assert job["error"]["retryable"] is True
    assert job["progress"]["completed"] == 0
    assert explained_positions(job_session, document_id) == []


def test_db_a_lone_re_ask_unreadable_twice_leaves_only_its_clause_missing(
    client, job_session, model
):
    document_id = paste(job_session)
    fake = model([reply(good([1, 2, 3, 4, 5, 6, 8, 9, 10])), "not json", "not json"])

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    assert [tags(prompt) for prompt in fake.prompts] == [list(range(1, 11)), [7], [7]]
    job = client.get(f"/operations/{job_id}").json()
    assert job["status"] == "failed"
    assert job["error"]["code"] == "explanation_invalid_output"
    assert explained_positions(job_session, document_id) == [1, 2, 3, 4, 5, 6, 8, 9, 10]


def test_db_the_second_batch_waits_for_the_pace_longer_than_a_request_may(
    client, job_session, monkeypatch
):
    document_id = paste(job_session)
    # One call per 200 s on a fake clock: the second batch's call must wait 200 s, longer than
    # the MAX_WAIT_SECONDS after which a request's call is refused.
    pacer, clock = fake_pacer(limit=1, window=200.0)
    genai = PurdueGenAiClient(
        api_key="test-key", model="test-model", base_url="https://genai.test/api", pacer=pacer
    )
    monkeypatch.setattr(explanations, "explanation_client", lambda: genai)
    contents = [reply(good(range(1, 11))), reply(good([11, 12]))]
    sent = []

    def post_json(url: str, api_key: str, body: dict, timeout_seconds: float) -> dict:
        sent.append(body["messages"][0]["content"])
        content = contents.pop(0)
        return {"choices": [{"finish_reason": "stop", "message": {"content": content}}]}

    monkeypatch.setattr(purdue_genai, "post_json", post_json)

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    assert clock.sleeps == [200.0]  # between the two batches, and not refused
    assert clock.sleeps[0] > MAX_WAIT_SECONDS
    assert [tags(prompt) for prompt in sent] == [list(range(1, 11)), [11, 12]]
    assert client.get(f"/operations/{job_id}").json()["status"] == "completed"

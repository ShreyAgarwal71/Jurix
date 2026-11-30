"""Specification of the answer style (US-11-D, T-141): the setting on GET and PATCH /users/me,
the column on app.users and app.answers, and the style POST /research/generate writes a new
answer in, stores with it and returns with the length of its longest sentence.

Tests named test_db_* need the Docker database running and migrated (migration answer_style).
Each one runs inside a transaction that is rolled back at the end, and the endpoints read and
write through the same session, so the database is left as it was. The user is signed in
through get_verified_identity and accepts the terms, so require_research_user reads a real row
of app.users. No test calls a real model: the model is tests/test_generation.py's FakeAiClient.
"""

from collections.abc import Iterator
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_verified_identity
from app.core.db import engine, get_db
from app.main import app
from app.models.answer import Answer
from app.schemas.generation import AnswerStyle
from app.services import answers
from app.services.answers import longest_sentence_words
from app.services.generation import STYLE_LIMITS, SUPPORTED, Passage, build_prompt
from tests.test_answers import STORED_FACTS, add_retrieval
from tests.test_generation import (
    GOOD_CLAIMS,
    GOOD_REPLY,
    GOOD_VERDICTS,
    NOTHING_UNSTATED,
    FakeAiClient,
    load_fixture,
    reply_of,
)

OWNER = {"sub": "test-answer-style-owner", "email": "answer-style-owner@example.com"}
OTHER = {"sub": "test-answer-style-other", "email": "answer-style-other@example.com"}
PATH = "/research/generate"
# The demo fixture's retrieval, which every research user may ask about.
REQUEST = {"retrieval_id": "ret_demo_01"}
# The demo fixture's facts and passages, as answers.demo_snapshot reads them.
FACTS = [fact["text"] for fact in load_fixture()["confirmed_facts"]["facts"]]
PASSAGES = [Passage.model_validate(hit) for hit in load_fixture()["retrieval"]["hits"]]


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeAiClient:
    """The model every request asks: GOOD_REPLY with the verdicts and second checks that keep
    its two sentences. A Simple test gives it its own replies (simple_replies)."""
    model = FakeAiClient([GOOD_REPLY, *GOOD_CLAIMS], verdicts=GOOD_VERDICTS)
    monkeypatch.setattr(answers, "generation_client", lambda: model)
    return model


@pytest.fixture
def unsigned_client(
    session: Session, fake: FakeAiClient, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """A client whose requests read and write through `session`, before anyone accepted the
    terms; sign_in chooses who it is."""

    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    # The demo fixture's ids stay as they are, as tests/test_answers.py keeps them.
    monkeypatch.setattr(answers, "with_local_ids", lambda db, snapshot: snapshot)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_verified_identity, None)


@pytest.fixture
def client(unsigned_client: TestClient) -> TestClient:
    """The client signed in as OWNER, who accepted the terms."""
    return sign_in(unsigned_client, OWNER)


def sign_in(client: TestClient, identity: dict) -> TestClient:
    """Makes `identity` the signed-in user and accepts the current terms, which creates the
    user's row in app.users the first time."""
    app.dependency_overrides[get_verified_identity] = lambda: identity
    version = client.get("/terms/current").json()["version"]
    client.post("/terms/accept", json={"version": version, "accepted": True})
    return client


def save_style(client: TestClient, style: str) -> None:
    response = client.patch("/users/me", json={"answer_style": style})
    assert response.status_code == 200


def simple_reply(*lengths: int) -> str:
    """A draft of sentences of these word counts, each citing the fixture's passage 1637."""
    return reply_of(*[(words, ["1637"]) for words in lengths])


def simple_replies(fake: FakeAiClient, *lengths: int) -> None:
    """Gives the fake one draft within Simple's limits, and the verdict and second check that
    keep each of its sentences."""
    fake.replies = [simple_reply(*lengths)] + [NOTHING_UNSTATED] * len(lengths)
    fake.verdicts = [SUPPORTED] * len(lengths)


def stored_styles(session: Session, user_id: str) -> list[str]:
    return list(session.scalars(select(Answer.answer_style).where(Answer.user_id == user_id)))


# --- The setting, saved and read --------------------------------------------------------------


def test_db_a_new_account_reads_detailed(client):
    assert client.get("/users/me").json()["answer_style"] == "detailed"


def test_db_simple_is_saved_and_read_back_then_detailed_again(client):
    save_style(client, "simple")
    assert client.get("/users/me").json()["answer_style"] == "simple"

    save_style(client, "detailed")
    assert client.get("/users/me").json()["answer_style"] == "detailed"


def test_db_a_patch_of_the_theme_keeps_the_style(client):
    save_style(client, "simple")

    client.patch("/users/me", json={"theme": "dark"})

    assert client.get("/users/me").json()["answer_style"] == "simple"


def test_db_a_patch_of_the_style_keeps_the_theme(client):
    client.patch("/users/me", json={"theme": "dark"})

    save_style(client, "simple")

    assert client.get("/users/me").json()["theme"] == "dark"


@pytest.mark.parametrize("value", ["plain", "Simple", "", None, 1, ["simple"]])
def test_db_a_bad_style_is_refused_and_nothing_changes(client, value):
    save_style(client, "simple")
    before = client.get("/users/me").json()

    response = client.patch("/users/me", json={"answer_style": value})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == ["body.answer_style"]
    assert client.get("/users/me").json() == before


def test_the_settings_two_values_are_the_styles_of_style_limits():
    assert set(get_args(AnswerStyle)) == set(STYLE_LIMITS)


# --- The column, in SQL -------------------------------------------------------------------------


def insert_user(session: Session, style_column: str = "", style_value: str = "") -> str:
    """Inserts a user row, with `answer_style` only when a column is named; returns the style
    the database stored."""
    return session.execute(
        text(
            f"INSERT INTO app.users (clerk_user_id, email, role, created_at{style_column}) "
            f"VALUES ('test-answer-style-sql', 'answer-style-sql@example.com', 'user', now()"
            f"{style_value}) RETURNING answer_style"
        )
    ).scalar_one()


def insert_answer(session: Session, style_column: str = "", style_value: str = "") -> str:
    """Inserts an answer row, with `answer_style` only when a column is named; returns the
    style the database stored."""
    return session.execute(
        text(
            "INSERT INTO app.answers (id, user_id, query_id, retrieval_id, facts_revision, "
            f"status, sentences, word_count{style_column}) VALUES ('test-answer-style-sql', "
            "'test-answer-style-sql', 'q', 'r', 1, 'answered', '[]', 0"
            f"{style_value}) RETURNING answer_style"
        )
    ).scalar_one()


@pytest.mark.parametrize("insert", [insert_user, insert_answer])
def test_db_a_row_inserted_without_the_style_reads_detailed(session, insert):
    # The server's default: the model's own default would hide a missing one.
    assert insert(session) == "detailed"


@pytest.mark.parametrize("insert", [insert_user, insert_answer])
@pytest.mark.parametrize("value", ["'plain'", "NULL"])
def test_db_a_style_outside_the_two_is_refused_in_sql(session, insert, value):
    # The savepoint is rolled back by the error before pytest.raises catches it.
    with pytest.raises(IntegrityError), session.begin_nested():
        insert(session, ", answer_style", f", {value}")


# --- A new answer in the chosen style ------------------------------------------------------------


def test_db_with_simple_saved_the_model_gets_the_simple_prompt_and_the_answer_says_simple(
    client, session, fake
):
    save_style(client, "simple")
    simple_replies(fake, 12)

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    assert fake.prompts[0] == build_prompt(FACTS, PASSAGES, 100, "simple")
    assert response.json()["answer_style"] == "simple"
    assert stored_styles(session, OWNER["sub"]) == ["simple"]


def test_db_with_the_default_the_model_gets_the_detailed_prompt(client, session, fake):
    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    assert fake.prompts[0] == build_prompt(FACTS, PASSAGES)
    assert response.json()["answer_style"] == "detailed"
    assert stored_styles(session, OWNER["sub"]) == ["detailed"]


def test_db_another_users_simple_does_not_reach_the_owners_answer(unsigned_client, session, fake):
    # The other account is made first, so a read of the style without its owner's id would
    # find the other's row before the owner's.
    save_style(sign_in(unsigned_client, OTHER), "simple")
    client = sign_in(unsigned_client, OWNER)

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    assert fake.prompts[0] == build_prompt(FACTS, PASSAGES)
    assert stored_styles(session, OWNER["sub"]) == ["detailed"]


def test_db_the_owners_simple_is_used_when_another_user_stays_at_the_default(
    unsigned_client, session, fake
):
    # The other account is made after the owner's, the order the test above does not cover.
    save_style(sign_in(unsigned_client, OWNER), "simple")
    sign_in(unsigned_client, OTHER)
    client = sign_in(unsigned_client, OWNER)
    simple_replies(fake, 12)

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    assert fake.prompts[0] == build_prompt(FACTS, PASSAGES, 100, "simple")
    assert stored_styles(session, OWNER["sub"]) == ["simple"]


def test_db_a_simple_sentence_over_25_words_given_twice_is_removed(client, fake):
    save_style(client, "simple")
    reply = simple_reply(26, 12)
    # The first draft is over the limits and asked for again; the second is the same.
    fake.replies = [reply, reply, NOTHING_UNSTATED]
    fake.verdicts = [SUPPORTED]

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    assert fake.prompts[0] == build_prompt(FACTS, PASSAGES, 100, "simple")
    body = response.json()
    assert [kept["sentence_id"] for kept in body["sentences"]] == ["sent_2"]
    [reason] = body["validation_report"]["removed_sentences"][0]["reasons"]
    assert reason["code"] == "sentence_length_exceeded"
    assert "25" in reason["message"]


def test_db_six_simple_sentences_of_24_words_are_cut_at_120_words(client, fake):
    save_style(client, "simple")
    reply = simple_reply(*[24] * 6)
    fake.replies = [reply, reply] + [NOTHING_UNSTATED] * 6
    fake.verdicts = [SUPPORTED] * 6

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    body = response.json()
    assert len(body["sentences"]) == 5
    assert body["word_count"] == 120
    [removed] = body["validation_report"]["removed_sentences"]
    assert removed["sentence_id"] == "sent_6"
    [reason] = removed["reasons"]
    assert reason["code"] == "word_limit_exceeded"
    assert reason["message"] == "The answer reached its 120-word limit before this sentence."


def test_db_a_stored_answer_keeps_its_style_after_the_setting_changes(client, fake):
    first = client.post(PATH, json=REQUEST).json()
    prompts = len(fake.prompts)
    save_style(client, "simple")

    again = client.post(PATH, json=REQUEST).json()

    assert again["answer_id"] == first["answer_id"]
    assert again["answer_style"] == "detailed"
    assert len(fake.prompts) == prompts  # no model call


def test_db_a_new_search_after_the_change_is_answered_in_the_new_style(client, session, fake):
    first = client.post(PATH, json=REQUEST).json()
    save_style(client, "simple")
    retrieval = add_retrieval(session, user_id=OWNER["sub"])
    simple_replies(fake, 12)
    asked = len(fake.prompts)

    second = client.post(PATH, json={"retrieval_id": retrieval.id})

    assert second.status_code == 200
    assert fake.prompts[asked] == build_prompt(STORED_FACTS, PASSAGES, 100, "simple")
    assert second.json()["answer_style"] == "simple"
    assert client.get(f"/answers/{first['answer_id']}").json()["answer_style"] == "detailed"


# --- The style and the counts in the API ----------------------------------------------------------


def test_db_the_good_reply_gives_62_words_and_a_longest_sentence_of_32(client):
    body = client.post(PATH, json=REQUEST).json()

    assert (body["word_count"], body["longest_sentence_words"]) == (62, 32)
    again = client.get(f"/answers/{body['answer_id']}").json()
    assert (again["word_count"], again["longest_sentence_words"]) == (62, 32)
    assert again["answer_style"] == body["answer_style"] == "detailed"


def test_db_an_empty_simple_draft_has_no_support_zero_words_and_its_style(client, fake):
    save_style(client, "simple")
    fake.replies = ['{"sentences": []}']
    fake.verdicts = []

    body = client.post(PATH, json=REQUEST).json()

    assert body["status"] == "insufficient_support"
    assert (body["word_count"], body["longest_sentence_words"]) == (0, 0)
    assert body["answer_style"] == "simple"


def test_longest_sentence_words_is_0_without_sentences():
    assert longest_sentence_words([]) == 0


def test_longest_sentence_words_splits_at_any_whitespace():
    assert longest_sentence_words([{"text": "a b\nc\td"}]) == 4

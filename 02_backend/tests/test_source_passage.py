"""Specification of the passage GET /sources/{source_id} returns for a stored search or a stored
clause question (T-135): `source_excerpt` and `passage_location` (app/services/sources.py).

Tests named test_db_* need the Docker database running and migrated. Each one runs inside a
transaction that is rolled back at the end, and the endpoint reads through the same session, so
it sees the test's rows and the dev database is left as it was.
"""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models import Retrieval, StatuteChunk, User
from app.models.clause_question import ClauseQuestion
from app.schemas.retrieval import RetrievalHit
from tests.retrieval.helpers import add_run
from tests.test_cannot_answer import add_query
from tests.test_clause_questions import paste
from tests.test_generation import load_fixture

# The signed-in user every request comes from.
USER_ID = "test-source-passage-user"
# The three chunks of the made-up section most tests store, in reading order.
TEXTS = [
    "First chunk: who this section applies to.",
    "Second chunk: the landlord returns the deposit within 45 days.",
    "Third chunk: what happens when the landlord does not.",
]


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
    """A client signed in as USER_ID (made in memory, never saved), reading through `session`."""
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: User(clerk_user_id=USER_ID, role="user")
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def add_section(session: Session, texts: list[str] = TEXTS) -> list[StatuteChunk]:
    """Store one made-up statute section with one chunk per text; its chunks in reading order."""
    run = add_run(session, "statute")  # the chunks need a run to belong to
    external_id = f"test-{uuid4()}"
    chunks = [
        StatuteChunk(
            jurisdiction="US-IN",
            external_id=external_id,
            citation="Ind. Code § 1-1-1",
            title="Test section",
            chunk_index=index,
            text=text,
            embedding=[0.0] * EMBEDDING_DIM,  # never searched by vector
            source_url="https://example.test/test-section",
            corpus_run_id=run.id,
            code_title="1",
            title_name="TEST TITLE",
            section="1-1-1",
        )
        for index, text in enumerate(texts)
    ]
    session.add_all(chunks)
    session.flush()  # gives the chunks their ids
    return chunks


def hit(chunk: StatuteChunk, excerpt: str | None = None) -> dict:
    """A stored hit for `chunk`, shaped as POST /research/retrieve stores it: the fixture's
    first hit with this chunk's id and, unless another is given, its text as the excerpt.
    """
    first = RetrievalHit.model_validate(load_fixture()["retrieval"]["hits"][0])
    update = {"source_id": str(chunk.id), "excerpt": chunk.text if excerpt is None else excerpt}
    return first.model_copy(update=update).model_dump(mode="json")


def add_search(session: Session, hits: list[dict], user_id: str = USER_ID) -> Retrieval:
    """Store a search of `user_id`'s holding `hits`, with the research request it belongs to."""
    query = add_query(session)
    query.user_id = user_id
    retrieval = Retrieval(
        query_id=query.id,
        user_id=user_id,
        facts_revision=1,
        status="results_found",
        jurisdiction="US-IN",
        issue_category="housing",
        search_text=query.description,
        hits=hits,
    )
    session.add(retrieval)
    session.flush()
    return retrieval


def add_clause_question(
    session: Session, hits: list[dict], user_id: str = USER_ID
) -> ClauseQuestion:
    """Store an answered question of `user_id`'s about the first clause of their pasted lease."""
    document_id, clauses = paste(session, user_id)
    question = ClauseQuestion(
        user_id=user_id,
        document_id=document_id,
        clause_id=clauses[0].id,
        question="When is the deposit returned?",
        jurisdiction="US-IN",
        status="answered",
        word_count=1,
        available_sources=hits,
    )
    session.add(question)
    session.flush()
    return question


def passage_of(client: TestClient, chunk: StatuteChunk, **params: str) -> dict:
    """The source page's response for `chunk`, which must be a 200."""
    response = client.get(f"/sources/{chunk.id}", params=params)
    assert response.status_code == 200
    return response.json()


def test_db_the_passage_comes_from_the_users_own_search(client, session):
    chunks = add_section(session)
    search = add_search(session, [hit(chunks[1])])

    body = passage_of(client, chunks[1], retrieval_id=search.id)

    assert body["source_excerpt"] == TEXTS[1]


def test_db_the_passage_comes_from_the_users_own_clause_question(client, session):
    chunks = add_section(session)
    question = add_clause_question(session, [hit(chunks[1])])

    body = passage_of(client, chunks[1], question_id=question.id)

    assert body["source_excerpt"] == TEXTS[1]


def test_db_with_both_ids_the_passage_comes_from_the_search(client, session):
    chunks = add_section(session)
    search = add_search(session, [hit(chunks[1], "The search's passage.")])
    question = add_clause_question(session, [hit(chunks[1], "The question's passage.")])

    body = passage_of(client, chunks[1], retrieval_id=search.id, question_id=question.id)

    assert body["source_excerpt"] == "The search's passage."


def test_db_another_users_search_gives_no_passage(client, session):
    chunks = add_section(session)
    search = add_search(session, [hit(chunks[1])], user_id="another-user")

    body = passage_of(client, chunks[1], retrieval_id=search.id)

    assert (body["source_excerpt"], body["passage_location"]) == (None, None)
    assert body["full_text"] == "\n\n".join(TEXTS)  # the source itself is still shown


def test_db_another_users_clause_question_gives_no_passage(client, session):
    chunks = add_section(session)
    question = add_clause_question(session, [hit(chunks[1])], user_id="another-user")

    body = passage_of(client, chunks[1], question_id=question.id)

    assert (body["source_excerpt"], body["passage_location"]) == (None, None)


def test_db_an_unknown_id_gives_no_passage(client, session):
    chunks = add_section(session)

    for params in ({"retrieval_id": "ret_unknown"}, {"question_id": "unknown"}):
        body = passage_of(client, chunks[1], **params)
        assert (body["source_excerpt"], body["passage_location"]) == (None, None)


def test_db_an_id_with_a_nul_character_gives_no_passage(client, session):
    # Postgres refuses a NUL character in a text parameter, so such an id must never reach a
    # query (it was a 500): it names nothing, and the source is shown without a passage.
    chunks = add_section(session)

    for params in ({"retrieval_id": "ret\x00x"}, {"question_id": "\x00"}):
        body = passage_of(client, chunks[1], **params)
        assert (body["source_excerpt"], body["passage_location"]) == (None, None)
        assert body["full_text"] == "\n\n".join(TEXTS)  # the source itself is still shown


def test_db_a_source_the_search_does_not_list_gives_no_passage(client, session):
    chunks = add_section(session)
    other = add_section(session, ["Another section's only chunk."])
    search = add_search(session, [hit(other[0])])

    body = passage_of(client, chunks[1], retrieval_id=search.id)

    assert (body["source_excerpt"], body["passage_location"]) == (None, None)


def test_db_the_location_of_a_middle_chunk_slices_out_its_passage(client, session):
    chunks = add_section(session)
    search = add_search(session, [hit(chunks[1])])

    body = passage_of(client, chunks[1], retrieval_id=search.id)

    location = body["passage_location"]
    assert body["full_text"][location["start_char"] : location["end_char"]] == TEXTS[1]


def test_db_a_passage_that_occurs_twice_is_located_at_its_own_chunk(client, session):
    # The first and third chunks hold the same text, so a search of the whole text would find
    # the first one; the passage is the third chunk's and must be located there.
    texts = [TEXTS[0], TEXTS[1], TEXTS[0]]
    chunks = add_section(session, texts)
    search = add_search(session, [hit(chunks[2])])

    body = passage_of(client, chunks[2], retrieval_id=search.id)

    location = body["passage_location"]
    assert location["start_char"] == len(texts[0]) + len(texts[1]) + 2 * len("\n\n")
    assert body["full_text"][location["start_char"] : location["end_char"]] == texts[2]


def test_db_a_passage_whose_text_changed_since_has_no_location(client, session):
    chunks = add_section(session)
    # The search stored the chunk's text as it was before a refresh rewrote it.
    search = add_search(session, [hit(chunks[1], "The landlord returned it within 30 days.")])

    body = passage_of(client, chunks[1], retrieval_id=search.id)

    assert body["source_excerpt"] == "The landlord returned it within 30 days."
    assert body["passage_location"] is None


def test_db_a_passage_now_held_by_another_chunk_is_found_there(client, session):
    chunks = add_section(session)
    # The search stored the first chunk's id, but a refresh moved its text to the third chunk.
    search = add_search(session, [hit(chunks[0], TEXTS[2])])

    body = passage_of(client, chunks[0], retrieval_id=search.id)

    location = body["passage_location"]
    assert location["start_char"] == len(TEXTS[0]) + len(TEXTS[1]) + 2 * len("\n\n")
    assert body["full_text"][location["start_char"] : location["end_char"]] == TEXTS[2]


def test_db_without_a_parameter_both_fields_are_null(client, session):
    chunks = add_section(session)
    add_search(session, [hit(chunks[1])])  # a search that holds the source changes nothing

    body = passage_of(client, chunks[1])

    assert (body["source_excerpt"], body["passage_location"]) == (None, None)
    assert body["full_text"] == "\n\n".join(TEXTS)

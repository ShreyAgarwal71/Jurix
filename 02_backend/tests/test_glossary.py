"""Specification of the glossary's backend (T-137): glossary_terms.json, load_terms, the seed
and GET /glossary.

Tests named test_db_* need the Docker database running and migrated. Each one runs inside a
transaction that is rolled back at the end, and the endpoint reads through the same session. A
test never assumes what the table already holds (it is empty in CI and holds the 44 seeded terms
on a laptop): it first calls seed_glossary with its own entries, which makes the table hold
exactly those, and reads only them.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import engine, get_db
from app.main import app
from app.models import GlossaryTerm
from app.schemas.glossary import MAX_DEFINITION_WORDS, GlossaryEntry
from app.services.seed_glossary import load_terms, seed_glossary

DISCLAIMER = "Research, not legal advice."


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """A client with no sign-in, reading through `session`."""
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def entry(term: str, definition: str = "A short definition.", see_also=()) -> GlossaryEntry:
    return GlossaryEntry(term=term, definition=definition, see_also=list(see_also))


def write_terms(tmp_path: Path, raw_entries: list[dict]) -> Path:
    """Write a made-up terms file and return its path."""
    path = tmp_path / "glossary_terms.json"
    path.write_text(json.dumps(raw_entries), encoding="utf-8")
    return path


def stored_rows(session: Session) -> dict[str, GlossaryTerm]:
    session.expire_all()  # read what the database holds, not what the session remembers
    return {row.term: row for row in session.scalars(select(GlossaryTerm))}


# ---- the file itself ----


def test_file_has_35_to_50_terms():
    assert 35 <= len(load_terms()) <= 50


def test_file_definitions_have_1_to_40_words():
    for term in load_terms():
        assert 1 <= len(term.definition.split()) <= MAX_DEFINITION_WORDS, term.term


def test_file_terms_are_unique_ignoring_case():
    keys = [term.term.lower() for term in load_terms()]
    assert len(keys) == len(set(keys))


def test_file_see_also_names_only_terms_of_the_file():
    terms = load_terms()
    names = {term.term for term in terms}
    for term in terms:
        assert set(term.see_also) <= names, term.term


def test_file_entries_are_in_alphabetical_order_ignoring_case():
    keys = [term.term.lower() for term in load_terms()]
    assert keys == sorted(keys)


# ---- load_terms refuses a bad file ----


def test_load_terms_refuses_a_41_word_definition(tmp_path):
    path = write_terms(tmp_path, [{"term": "lease", "definition": "word " * 41, "see_also": []}])
    with pytest.raises(ValidationError):
        load_terms(path)


def test_load_terms_accepts_a_40_word_definition(tmp_path):
    path = write_terms(tmp_path, [{"term": "lease", "definition": "word " * 40, "see_also": []}])
    assert len(load_terms(path)) == 1


def test_load_terms_refuses_a_definition_with_no_words(tmp_path):
    path = write_terms(tmp_path, [{"term": "lease", "definition": "   ", "see_also": []}])
    with pytest.raises(ValidationError):
        load_terms(path)


def test_load_terms_refuses_an_unknown_key(tmp_path):
    path = write_terms(
        tmp_path,
        [{"term": "lease", "definition": "A rental contract.", "see_also": [], "note": "x"}],
    )
    with pytest.raises(ValidationError):
        load_terms(path)


@pytest.mark.parametrize("length", [0, 81])
def test_load_terms_refuses_a_term_outside_1_to_80_characters(tmp_path, length):
    path = write_terms(
        tmp_path, [{"term": "a" * length, "definition": "A definition.", "see_also": []}]
    )
    with pytest.raises(ValidationError):
        load_terms(path)


def test_load_terms_accepts_an_80_character_term(tmp_path):
    path = write_terms(
        tmp_path, [{"term": "a" * 80, "definition": "A definition.", "see_also": []}]
    )
    assert load_terms(path)[0].term == "a" * 80


def test_load_terms_refuses_a_term_that_differs_only_in_case(tmp_path):
    path = write_terms(
        tmp_path,
        [
            {"term": "lease", "definition": "A rental contract.", "see_also": []},
            {"term": "Lease", "definition": "A rental contract.", "see_also": []},
        ],
    )
    with pytest.raises(ValueError, match="Lease"):
        load_terms(path)


def test_load_terms_refuses_a_see_also_that_names_no_term(tmp_path):
    path = write_terms(
        tmp_path,
        [{"term": "lease", "definition": "A rental contract.", "see_also": ["tenant"]}],
    )
    with pytest.raises(ValueError, match="lease"):
        load_terms(path)


# ---- the seed ----


def test_db_seeding_twice_leaves_one_row_per_entry(session):
    entries = [entry("lease"), entry("tenant")]
    seed_glossary(session, entries)
    count = seed_glossary(session, entries)

    assert count == 2
    assert sorted(stored_rows(session)) == ["lease", "tenant"]


def test_db_seed_updates_a_changed_definition(session):
    seed_glossary(session, [entry("lease", "The old definition.")])
    seed_glossary(session, [entry("lease", "The new definition.", see_also=["lease"])])

    row = stored_rows(session)["lease"]
    assert row.definition == "The new definition."
    assert row.see_also == ["lease"]


def test_db_seed_removes_a_term_that_left_the_entries(session):
    seed_glossary(session, [entry("lease"), entry("tenant")])
    seed_glossary(session, [entry("lease")])

    assert list(stored_rows(session)) == ["lease"]


def test_db_seed_replaces_a_term_whose_capitals_changed(session):
    seed_glossary(session, [entry("Lease")])
    seed_glossary(session, [entry("lease")])

    assert list(stored_rows(session)) == ["lease"]


def test_db_seed_with_no_entries_empties_the_table(session):
    count = seed_glossary(session, [])

    assert count == 0
    assert stored_rows(session) == {}


def test_db_table_refuses_two_terms_that_differ_only_in_case(session):
    seed_glossary(session, [])
    session.add(GlossaryTerm(term="Lease", definition="A rental contract."))
    session.flush()

    # the savepoint keeps the failed insert from breaking the fixture's rollback
    with (
        pytest.raises(IntegrityError, match="uq_glossary_terms_term_lower"),
        session.begin_nested(),
    ):
        session.add(GlossaryTerm(term="lease", definition="A rental contract."))
        session.flush()


# ---- GET /glossary ----


def test_db_glossary_is_public_and_sorted_ignoring_case(session, client):
    seed_glossary(
        session,
        [
            entry("waiver", "Giving up a right.", see_also=["arbitration"]),
            entry("Lease", "A rental contract."),
            entry("arbitration", "Settling outside court.", see_also=["waiver", "Lease"]),
        ],
    )

    response = client.get("/glossary")  # no Authorization header

    assert response.status_code == 200
    assert response.json() == {
        "terms": [
            {
                "term": "arbitration",
                "definition": "Settling outside court.",
                "see_also": ["waiver", "Lease"],
            },
            {"term": "Lease", "definition": "A rental contract.", "see_also": []},
            {"term": "waiver", "definition": "Giving up a right.", "see_also": ["arbitration"]},
        ],
        "disclaimer": DISCLAIMER,
    }


def test_db_glossary_of_an_empty_table_is_an_empty_list(session, client):
    seed_glossary(session, [])

    response = client.get("/glossary")

    assert response.status_code == 200
    assert response.json() == {"terms": [], "disclaimer": DISCLAIMER}

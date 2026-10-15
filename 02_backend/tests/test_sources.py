from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import get_current_user
from app.core.db import SessionLocal
from app.main import app
from app.models.case_law_chunk import CaseLawChunk
from app.models.corpus_run import CorpusRun
from app.models.statute_chunk import StatuteChunk
from app.models.user import User

PREFIX = "test-sources-"
VECTOR = [0.0] * EMBEDDING_DIM


def _cleanup(db):
    db.execute(delete(StatuteChunk).where(StatuteChunk.external_id.like(PREFIX + "%")))
    db.execute(delete(CaseLawChunk).where(CaseLawChunk.external_id.like(PREFIX + "%")))
    db.execute(delete(CorpusRun).where(CorpusRun.source_name == "test-sources"))
    db.commit()


def _statute(run, ext, idx, text, **kw):
    return StatuteChunk(
        jurisdiction="US-FED",
        external_id=PREFIX + ext,
        citation="4 U.S.C. § 113",
        title="Sales or use tax",
        chunk_index=idx,
        text=text,
        embedding=VECTOR,
        source_url="https://example.test/usc/4/113",
        corpus_run_id=run.id,
        code_title="4",
        title_name="FLAG AND SEAL",
        section="113",
        **kw,
    )


def _case(run, ext, idx, text):
    return CaseLawChunk(
        jurisdiction="IN",
        external_id=PREFIX + ext,
        citation="123 N.E.3d 456",
        title="Smith v. Jones",
        chunk_index=idx,
        text=text,
        embedding=VECTOR,
        source_url="https://example.test/opinion/9",
        corpus_run_id=run.id,
        court="indctapp",
        court_name="Indiana Court of Appeals",
        docket_number="49A02-2001-CT-1",
        decision_date=date(2021, 3, 5),
    )


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1, clerk_user_id="test", email="t@example.com", role="user"
    )
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def seeded():
    db = SessionLocal()
    _cleanup(db)  # clears leftovers from a crashed earlier run
    run = CorpusRun(corpus_type="statute", source_name="test-sources", status="succeeded")
    db.add(run)
    db.flush()
    dated = [
        _statute(run, "dated", 0, "First chunk.", effective_date=date(2024, 7, 1)),
        _statute(run, "dated", 1, "Second chunk.", effective_date=date(2024, 7, 1)),
    ]
    undated = _statute(run, "undated", 0, "No date here.", effective_date=None)
    case = [_case(run, "case", 0, "Opinion part one."), _case(run, "case", 1, "Opinion part two.")]
    db.add_all([*dated, undated, *case])
    db.commit()
    ids = {
        "statute_first": dated[0].id,
        "statute_last": dated[1].id,
        "undated": undated.id,
        "case_first": case[0].id,
        "case_last": case[1].id,
    }
    yield ids
    _cleanup(db)
    db.close()


def test_valid_id_returns_full_text_and_statute_metadata(client, seeded):
    res = client.get(
        f"/sources/{seeded['statute_last']}"
    )  # a later chunk still yields the whole text
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == seeded["statute_last"]
    assert body["source_type"] == "statute"
    assert body["full_text"] == "First chunk.\n\nSecond chunk."
    assert body["chunk_count"] == 2
    assert body["citation"] == "4 U.S.C. § 113"
    assert body["title"] == "Sales or use tax"
    assert body["jurisdiction"] == "US-FED"
    assert body["source_url"] == "https://example.test/usc/4/113"
    assert body["date"] == "2024-07-01" and body["date_kind"] == "effective_date"
    assert body["statute"]["section"] == "113"
    assert body["case_law"] is None
    assert body["corpus"]["source_name"] == "United States Code"


def test_statute_without_date_returns_null_not_a_default(client, seeded):
    body = client.get(f"/sources/{seeded['undated']}").json()
    assert body["date"] is None
    assert body["date_kind"] == "effective_date"


def test_case_law_metadata(client, seeded):
    body = client.get(f"/sources/{seeded['case_first']}").json()
    assert body["source_type"] == "case_law"
    assert body["full_text"] == "Opinion part one.\n\nOpinion part two."
    assert body["jurisdiction"] == "IN"
    assert body["date"] == "2021-03-05" and body["date_kind"] == "decision_date"
    assert body["case_law"] == {
        "court": "indctapp",
        "court_name": "Indiana Court of Appeals",
        "docket_number": "49A02-2001-CT-1",
    }
    assert body["statute"] is None
    assert body["corpus"]["source_name"] == "Indiana Court of Appeals"


def test_unknown_id_is_404(client, seeded):
    assert client.get("/sources/999999999").status_code == 404


def test_non_numeric_id_is_422(client):
    assert client.get("/sources/abc").status_code == 422


def test_ids_are_unique_across_both_tables(seeded):
    assert len(set(seeded.values())) == len(seeded)  # shared law.source_id_seq


def test_every_chunk_id_of_a_source_resolves_to_the_same_source(client, seeded):
    # Retrieval will cite whichever chunk it hit; the source view must not depend on which.
    first = client.get(f"/sources/{seeded['statute_first']}").json()
    last = client.get(f"/sources/{seeded['statute_last']}").json()
    assert first["full_text"] == last["full_text"]
    assert first["citation"] == last["citation"]

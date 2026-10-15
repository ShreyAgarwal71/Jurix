# Tests for the ingestion check (app/ingestion/case_law/check.py, US-01-D acceptance criterion 2):
# each malformed sample is skipped with its reason, each valid one gives chunks with their
# metadata, checking them all carries on past the skipped ones, and nothing is ever saved.

from collections.abc import Iterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import engine
from app.ingestion.case_law.check import check_all, check_sample_id, sample_list
from app.ingestion.case_law.records import MALFORMED, NO_TEXT
from app.models import CaseLawChunk, CorpusRun


# A database session inside a transaction that's rolled back after the test.
@pytest.fixture
def session() -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.mark.parametrize(
    ("sample_id", "reason", "detail"),
    [
        ("no-text", NO_TEXT, "opinion has no text"),
        ("no-case-name", MALFORMED, "missing case name"),
        ("no-opinion", MALFORMED, "no opinion attached"),
        ("no-date", MALFORMED, "missing decision date"),
    ],
)
def test_a_malformed_sample_is_skipped_with_its_reason(sample_id, reason, detail):
    result = check_sample_id(sample_id)

    assert result.status == "skipped"
    assert (result.reason, result.detail) == (reason, detail)
    assert result.chunks == []


@pytest.mark.parametrize("sample_id", ["valid-livingston", "valid-aegean"])
def test_a_valid_sample_gives_chunks_with_their_metadata(sample_id):
    result = check_sample_id(sample_id)

    assert result.status == "would_save"
    assert result.reason is None
    assert result.chunks
    assert [chunk.chunk_index for chunk in result.chunks] == list(range(len(result.chunks)))
    for chunk in result.chunks:
        assert chunk.jurisdiction == "US-IN"
        assert chunk.court_name in {"Indiana Supreme Court", "Indiana Court of Appeals"}
        assert chunk.citation and chunk.decision_date
        assert chunk.source_url.startswith("https://www.courtlistener.com/opinion/")
        assert 0 < chunk.tokens <= 500
        assert chunk.preview


def test_checking_all_carries_on_past_the_skipped_samples():
    report = check_all()

    assert report.checked == len(sample_list()) == 6
    assert (report.skipped, report.would_save) == (4, 2)
    assert report.skip_reasons == {NO_TEXT: 1, MALFORMED: 3}
    # the last sample is valid: it's still checked after the four skipped ones
    assert report.results[-1].status == "would_save"


def test_an_unknown_sample_is_none():
    assert check_sample_id("no-such-sample") is None


def test_db_the_check_saves_nothing(session):
    def counts():
        return (
            session.scalar(select(func.count()).select_from(CaseLawChunk)),
            session.scalar(select(func.count()).select_from(CorpusRun)),
        )

    before = counts()
    check_all()

    assert counts() == before

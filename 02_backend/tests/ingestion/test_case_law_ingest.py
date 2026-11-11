# Tests for app/ingestion/case_law/ingest.py, the command that saves opinions to the database.
#
# Tests named test_db_* write to law.case_law_chunks and law.corpus_runs, so they need the
# Docker database running and migrated. Each one runs inside a transaction that gets rolled back
# at the end, so the dev database is left exactly as it was (same setup as Noah's
# tests/ingestion/test_ingest.py). The other tests don't need the database. To run only those:
#     uv run pytest tests/ingestion/test_case_law_ingest.py -k "not test_db_"
#
# Opinions come from fixtures/courtlistener_opinions_sample.json, or are made up where a test
# needs something the fixture doesn't have. Embeddings come from the real model.

import json
import logging
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM, embed_query
from app.core.db import engine
from app.ingestion.case_law import courtlistener, ingest
from app.ingestion.case_law.chunker import chunk_opinion
from app.ingestion.case_law.ingest import (
    build_parser,
    chunk_opinions,
    chunk_row,
    dry_run,
    run_ingestion,
    skipped_text,
)
from app.ingestion.case_law.records import COURTS, MALFORMED, Opinion
from app.models import CorpusRun
from app.models.case_law_chunk import CaseLawChunk as CaseLawChunkRow

FIXTURE = Path(__file__).parent / "fixtures" / "courtlistener_opinions_sample.json"


# Parses both fixture opinions: [Livingston (5 chunks), Aegean (2 chunks)].
def fixture_opinions() -> list[Opinion]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [
        courtlistener.parse_opinion(
            result, data["opinions"][str(result["opinions"][0]["id"])], Counter()
        )
        for result in data["search_page"]["results"]
    ]


LIVINGSTON, AEGEAN = fixture_opinions()


# A made-up opinion with a heading so long the chunker rejects it.
def unchunkable_opinion() -> Opinion:
    return replace(LIVINGSTON, external_id="999", case_name="Party " * 450)


# A made-up opinion whose paragraphs each need their own chunk.
def three_chunk_opinion() -> Opinion:
    paragraph = " ".join(f"Sentence {i} of a long paragraph." for i in range(55))
    return replace(LIVINGSTON, external_id="888", paragraphs=[paragraph] * 3)


# Chunks and saves opinions the same way the command does after fetching them.
def ingest_opinions(session: Session, opinions: list[Opinion]) -> CorpusRun:
    return run_ingestion(session, chunk_opinions(opinions, Counter()))


# Every row of law.case_law_chunks for one opinion, in chunk order.
def rows_for(session: Session, opinion: Opinion) -> list[CaseLawChunkRow]:
    query = (
        select(CaseLawChunkRow)
        .where(CaseLawChunkRow.external_id == opinion.external_id)
        .order_by(CaseLawChunkRow.chunk_index)
    )
    return list(session.scalars(query))


def count_rows(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(CaseLawChunkRow))


# A database session inside a transaction that's rolled back after the test.
@pytest.fixture
def session() -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


# ---- Command line ------------------------------------------------------------------------


def test_parser_defaults_to_every_court_and_no_limit():
    args = build_parser().parse_args([])

    assert args.courts == list(COURTS)
    assert args.limit is None
    assert args.filed_after is None
    assert args.dry_run is False


def test_parser_reads_courts_limit_date_and_dry_run():
    args = build_parser().parse_args(
        ["--courts", "ind", "--limit", "5", "--filed-after", "2024-01-31", "--dry-run"]
    )

    assert args.courts == ["ind"]
    assert args.limit == 5
    assert args.filed_after == date(2024, 1, 31)
    assert args.dry_run is True


def test_parser_rejects_an_unknown_court():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--courts", "scotus"])


def test_parser_accepts_a_limit_of_one():
    assert build_parser().parse_args(["--limit", "1"]).limit == 1


# 0 or less would record a succeeded run that fetched nothing.
@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("0", "must be at least 1, not 0"),
        ("-1", "must be at least 1, not -1"),
        ("abc", "invalid positive_int value: 'abc'"),
    ],
)
def test_parser_rejects_a_limit_below_one_or_not_a_number(capsys, value, message):
    with pytest.raises(SystemExit) as exit_info:
        build_parser().parse_args(["--limit", value])

    assert exit_info.value.code == 2  # argparse's usage error
    assert message in capsys.readouterr().err


# ---- Chunking and dry runs (no database) -------------------------------------------------


def test_opinion_the_chunker_rejects_is_skipped_as_malformed(caplog):
    skipped = Counter()

    with caplog.at_level(logging.WARNING):
        results = list(chunk_opinions([unchunkable_opinion(), AEGEAN], skipped))

    assert [opinion for opinion, _ in results] == [AEGEAN]
    assert skipped == Counter({MALFORMED: 1})
    assert "heading" in caplog.text


def test_dry_run_counts_without_embedding(monkeypatch, capsys):
    def no_embedding(texts):
        raise AssertionError("a dry run must not embed")

    monkeypatch.setattr(ingest, "embed_passages", no_embedding)

    dry_run(chunk_opinions([LIVINGSTON, AEGEAN], Counter()), Counter({MALFORMED: 1}))

    output = capsys.readouterr().out
    assert "Opinions: 2" in output
    assert f"Chunks: {len(chunk_opinion(LIVINGSTON)) + len(chunk_opinion(AEGEAN))}" in output
    assert "Skipped: malformed 1" in output


def test_skipped_text():
    assert skipped_text(Counter()) == "none"
    assert skipped_text(Counter({"no_text": 1, "malformed": 2})) == "malformed 2, no_text 1"


# ---- Rows (no database) ------------------------------------------------------------------


def test_chunk_row_has_the_opinion_metadata():
    chunk = chunk_opinion(AEGEAN)[1]

    row = chunk_row(chunk, [0.5] * EMBEDDING_DIM, run_id=7)

    assert row == {
        "jurisdiction": AEGEAN.court.jurisdiction,
        "source_type": "case_law",
        "external_id": "11062224",
        "citation": AEGEAN.citation,
        "title": AEGEAN.case_name,
        "chunk_index": 1,
        "text": chunk.text,
        "lead_in": None,
        "embedding": [0.5] * EMBEDDING_DIM,
        "source_url": AEGEAN.source_url,
        "corpus_run_id": 7,
        "court": "indctapp",
        "court_name": "Indiana Court of Appeals",
        "docket_number": "24A-PL-2270",
        "decision_date": date(2025, 5, 30),
    }


# Every column except the two the database fills in itself (id and updated_at).
def test_chunk_row_fills_every_column_of_the_table():
    row = chunk_row(chunk_opinion(LIVINGSTON)[0], [0.0] * EMBEDDING_DIM, run_id=1)
    columns = {column.name for column in CaseLawChunkRow.__table__.columns}

    assert set(row) == columns - {"id", "updated_at"}


# ---- Saving to the database --------------------------------------------------------------


def test_db_each_chunk_is_saved_as_one_row_with_its_metadata(session):
    run = ingest_opinions(session, [LIVINGSTON])

    rows = rows_for(session, LIVINGSTON)
    chunks = chunk_opinion(LIVINGSTON)
    assert [row.chunk_index for row in rows] == list(range(len(chunks)))
    assert [row.text for row in rows] == [chunk.text for chunk in chunks]
    for row in rows:
        assert row.jurisdiction == LIVINGSTON.court.jurisdiction
        assert row.source_type == "case_law"
        assert row.citation == "113 N.E.3d 611"
        assert row.title == "Lisa Livingston v. State of Indiana"
        assert row.court == "ind"
        assert row.decision_date == date(2018, 12, 28)
        assert row.source_url == LIVINGSTON.source_url
        assert row.lead_in is None
        assert len(row.embedding) == EMBEDDING_DIM
        assert row.corpus_run_id == run.id


def test_db_run_is_recorded_as_succeeded_with_the_opinions_saved(session):
    run = ingest_opinions(session, [LIVINGSTON, AEGEAN])

    assert run.corpus_type == "case_law"
    assert run.source_name == "courtlistener"
    assert run.status == "succeeded"
    assert run.records_added == 2
    assert run.finished_at is not None


def test_db_a_succeeded_run_stores_the_newest_opinions_date_as_its_label(session):
    # Later than any real opinion, so it is the newest stored whatever the database holds.
    newest = replace(AEGEAN, external_id="777", decision_date=date(2100, 1, 1))

    run = ingest_opinions(session, [LIVINGSTON, newest])

    assert run.current_through == "January 1, 2100, the newest opinion's date"


def test_db_saving_the_same_opinions_twice_updates_rows_in_place(session):
    first = ingest_opinions(session, [LIVINGSTON, AEGEAN])
    rows_after_first = count_rows(session)
    ids_after_first = [row.id for row in rows_for(session, LIVINGSTON)]

    second = ingest_opinions(session, [LIVINGSTON, AEGEAN])

    assert count_rows(session) == rows_after_first
    assert [row.id for row in rows_for(session, LIVINGSTON)] == ids_after_first
    assert {row.corpus_run_id for row in rows_for(session, LIVINGSTON)} == {second.id}
    assert second.id != first.id


def test_db_leftover_chunks_are_deleted_when_an_opinion_shrinks(session):
    opinion = three_chunk_opinion()
    ingest_opinions(session, [opinion])
    assert len(rows_for(session, opinion)) == 3

    ingest_opinions(session, [replace(opinion, paragraphs=["Now it is short."])])

    rows = rows_for(session, opinion)
    assert [row.chunk_index for row in rows] == [0]
    assert rows[0].text == "Now it is short."


# Rows stored before the switch to the contract's codes said "IN". Migration 0007 renames them,
# and since jurisdiction is part of the upsert key, re-ingesting afterwards has to update those
# rows instead of adding the opinion a second time.
def test_db_reingesting_after_the_jurisdiction_rename_updates_rows_in_place(session):
    ingest_opinions(session, [LIVINGSTON])
    rename = text("UPDATE law.case_law_chunks SET jurisdiction = :new WHERE external_id = :id")
    session.execute(rename, {"new": "IN", "id": LIVINGSTON.external_id})  # as stored before 0007
    ids_before = [row.id for row in rows_for(session, LIVINGSTON)]

    # the same statement migration 0007 runs, limited to this opinion
    session.execute(rename, {"new": "US-IN", "id": LIVINGSTON.external_id})
    ingest_opinions(session, [LIVINGSTON])

    rows = rows_for(session, LIVINGSTON)
    assert [row.id for row in rows] == ids_before
    assert {row.jurisdiction for row in rows} == {"US-IN"}


# Acceptance criterion 5 of US-01-D: a query run straight against law.case_law_chunks finds the
# relevant opinion, with its correct citation. The search is limited to the fixture opinions so
# the answer doesn't depend on what else the dev database holds.
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("sentence for methamphetamine dealing reduced on appeal", LIVINGSTON),
        ("insurance broker failed to procure event cancellation coverage", AEGEAN),
    ],
)
def test_db_a_query_returns_the_relevant_opinion_with_its_citation(session, query, expected):
    ingest_opinions(session, [LIVINGSTON, AEGEAN])
    distance = CaseLawChunkRow.embedding.cosine_distance(embed_query(query))

    best = session.execute(
        select(CaseLawChunkRow.external_id, CaseLawChunkRow.citation)
        .where(CaseLawChunkRow.external_id.in_([LIVINGSTON.external_id, AEGEAN.external_id]))
        .order_by(distance, CaseLawChunkRow.id)
        .limit(1)
    ).one()

    assert best.external_id == expected.external_id
    assert best.citation == expected.citation


def test_db_ids_come_from_the_sequence_shared_with_statutes(session):
    ingest_opinions(session, [AEGEAN])
    next_id = session.scalar(select(func.nextval("law.source_id_seq")))

    assert all(row.id < next_id for row in rows_for(session, AEGEAN))


def test_db_failed_run_keeps_what_it_saved_and_is_marked_failed(session, monkeypatch):
    real_save = ingest.save_opinion

    def fail_on_second(session, opinion, chunks, run_id):
        if opinion is AEGEAN:
            raise RuntimeError("embedding service down")
        real_save(session, opinion, chunks, run_id)

    monkeypatch.setattr(ingest, "save_opinion", fail_on_second)

    with pytest.raises(RuntimeError, match="embedding service down"):
        ingest_opinions(session, [LIVINGSTON, AEGEAN])

    run = session.scalars(select(CorpusRun).order_by(CorpusRun.id.desc())).first()
    assert run.status == "failed"
    assert run.error == "RuntimeError: embedding service down"
    assert run.current_through is None  # only a succeeded run says what it is current through
    assert run.records_added == 1
    assert run.finished_at is not None
    assert len(rows_for(session, LIVINGSTON)) == len(chunk_opinion(LIVINGSTON))
    assert rows_for(session, AEGEAN) == []

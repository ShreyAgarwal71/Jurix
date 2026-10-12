# Helpers that store made-up chunks for the retrieval tests (tests/retrieval/).
#
# Rows made here get REAL embeddings (embed_passages), because the tests search by vector:
# a zero vector, like the ones the status tests use, has no direction, and its cosine distance
# is NaN. Everything runs inside a transaction that's rolled back, so the dev database is left
# exactly as it was.

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.ai.embeddings import embed_passages
from app.models import CaseLawChunk, CorpusRun, StatuteChunk


# Stores a succeeded run for the rows a test adds.
def add_run(session: Session, corpus_type: str) -> CorpusRun:
    run = CorpusRun(
        corpus_type=corpus_type,
        source_name="tests/retrieval",
        status="succeeded",
        records_added=0,
        finished_at=datetime(2100, 1, 1, tzinfo=UTC),
    )
    session.add(run)
    session.flush()
    return run


# Stores one chunk per text as made-up court opinions, each embedded for real.
# Input: session, texts, jurisdiction
# Output: the stored rows, in the order of `texts`
def add_cases(
    session: Session, texts: list[str], jurisdiction: str = "US-IN"
) -> list[CaseLawChunk]:
    run = add_run(session, "case_law")
    rows = []
    for text, vector in zip(texts, embed_passages(texts), strict=True):
        external_id = f"test-{uuid.uuid4()}"
        rows.append(
            CaseLawChunk(
                jurisdiction=jurisdiction,
                external_id=external_id,
                citation=f"Test v. Case, No. {external_id} (Ind. 2100)",
                title="Test v. Case",
                chunk_index=0,
                text=text,
                embedding=vector,
                source_url=f"https://www.courtlistener.com/opinion/{external_id}/",
                corpus_run_id=run.id,
                court="ind",
                court_name="Indiana Supreme Court",
                decision_date=date(2100, 1, 1),
            )
        )
    session.add_all(rows)
    session.flush()
    return rows


# Stores one chunk per text as made-up statute sections, each embedded for real.
# Input: session, texts, jurisdiction
# Output: the stored rows, in the order of `texts`
def add_statutes(
    session: Session, texts: list[str], jurisdiction: str = "US-FED"
) -> list[StatuteChunk]:
    run = add_run(session, "statute")
    rows = []
    for text, vector in zip(texts, embed_passages(texts), strict=True):
        section = f"test-{uuid.uuid4()}"
        rows.append(
            StatuteChunk(
                jurisdiction=jurisdiction,
                external_id=section,
                citation=f"Test Code § {section}",
                title="Test section",
                chunk_index=0,
                text=text,
                embedding=vector,
                source_url=f"https://example.com/{section}",
                corpus_run_id=run.id,
                code_title="99",
                title_name="TEST TITLE",
                section=section,
            )
        )
    session.add_all(rows)
    session.flush()
    return rows

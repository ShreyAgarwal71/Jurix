from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.case_law_chunk import CaseLawChunk
from app.models.corpus_run import CASE_LAW_CORPUS, STATUTE_CORPUS, SUCCEEDED, CorpusRun
from app.models.retrieval import Retrieval
from app.models.statute_chunk import StatuteChunk
from app.schemas.retrieval import RetrievalHit

# The code a statute comes from, by jurisdiction, as pages name its source; a case names its court.
STATUTE_SOURCE_NAMES = {"US-IN": "Indiana Code", "US-FED": "United States Code"}


def _chunks_of_source(db: Session, model, source_id: int):
    """All chunks of the source that chunk `source_id` belongs to, in reading order."""
    hit = db.get(model, source_id)
    if hit is None:
        return None
    return db.scalars(
        select(model)
        .where(model.jurisdiction == hit.jurisdiction, model.external_id == hit.external_id)
        .order_by(model.chunk_index)
    ).all()


def get_source(db: Session, source_id: int) -> dict | None:
    # The shared sequence means at most one of these finds the id.
    statute_chunks = _chunks_of_source(db, StatuteChunk, source_id)
    case_chunks = None if statute_chunks else _chunks_of_source(db, CaseLawChunk, source_id)
    chunks = statute_chunks or case_chunks
    if not chunks:
        return None

    first = chunks[0]  # every chunk repeats its source's metadata
    result = {
        "id": source_id,
        "source_type": first.source_type,
        "title": first.title,
        "citation": first.citation,
        "jurisdiction": first.jurisdiction,
        "source_url": first.source_url,
        "full_text": "\n\n".join(c.text for c in chunks),
        "chunk_count": len(chunks),
        # Statutes and cases both carry their corpus line (T-12); the response model requires it.
        "corpus": {
            "source_name": source_name(first),
            "last_refreshed": last_refreshed(db, first.corpus_run_id),
            "current_through": current_through(db, first.corpus_run_id),
        },
    }
    if statute_chunks:
        result |= {
            "date": first.effective_date,
            "date_kind": "effective_date",
            "statute": {
                "code_title": first.code_title,
                "title_name": first.title_name,
                "section": first.section,
                "history": first.history,
            },
        }
    else:
        result |= {
            "date": first.decision_date,
            "date_kind": "decision_date",
            "case_law": {
                "court": first.court,
                "court_name": first.court_name,
                "docket_number": first.docket_number,
            },
        }
    return result


def source_name(chunk: StatuteChunk | CaseLawChunk) -> str:
    """Where a chunk's law comes from, as pages name it: the court for a case, the code for a
    statute (the jurisdiction code when STATUTE_SOURCE_NAMES lacks it).
    """
    if isinstance(chunk, CaseLawChunk):
        return chunk.court_name
    return STATUTE_SOURCE_NAMES.get(chunk.jurisdiction, chunk.jurisdiction)


def last_refreshed(db: Session, corpus_run_id: int) -> datetime | None:
    """When the corpus a chunk was ingested from was last refreshed: the latest finish time of a
    succeeded run of the same ingestion source that added rows, or None when no run qualifies.

    Reusable for search results and citations: pass each hit's corpus_run_id.
    """
    run = db.get(CorpusRun, corpus_run_id)
    if run is None:
        return None
    return db.scalar(
        select(func.max(CorpusRun.finished_at)).where(
            CorpusRun.corpus_type == run.corpus_type,
            CorpusRun.source_name == run.source_name,
            CorpusRun.status == "succeeded",
            CorpusRun.records_added > 0,
        )
    )  # max() skips NULL finished_at; no qualifying run gives None


def current_through(db: Session, corpus_run_id: int) -> str | None:
    """What a chunk's text is current through, shown as "Current through <label>" (T-131).

    A statute chunk shows the label of the run that last wrote it, since a small refresh
    rewrites only some titles and the others keep their older text. An opinion shows the label
    of the newest succeeded case-law run, since that label is the newest decision date stored
    and every opinion is as current as the corpus around it: an opinion stored in October does
    not keep October's line. None when the run, or its label, is unknown.

    Reusable for search results: pass each hit's corpus_run_id.
    """
    run = db.get(CorpusRun, corpus_run_id)
    if run is None:
        return None
    if run.corpus_type == STATUTE_CORPUS:
        return run.current_through
    return db.scalar(
        select(CorpusRun.current_through)
        .where(CorpusRun.corpus_type == CASE_LAW_CORPUS, CorpusRun.status == SUCCEEDED)
        .order_by(CorpusRun.id.desc())
        .limit(1)
    )


def saved_source_hit(
    db: Session,
    user_id: str,
    retrieval_id: str,
    source_id: str,
) -> RetrievalHit:
    """Resolve evidence from an owned research or clause-law snapshot."""
    from app.services.clause_law import saved_law_source

    snapshot = db.scalar(
        select(Retrieval).where(
            Retrieval.id == retrieval_id,
            Retrieval.user_id == user_id,
        )
    )

    if snapshot is not None:
        for hit in snapshot.hits:
            if hit["source_id"] == source_id:
                return RetrievalHit.model_validate(hit)
        raise HTTPException(404, detail="source_not_found")

    return saved_law_source(db, user_id, retrieval_id, source_id)

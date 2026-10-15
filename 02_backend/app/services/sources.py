from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.case_law_chunk import CaseLawChunk
from app.models.corpus_run import CorpusRun
from app.models.statute_chunk import StatuteChunk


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
        # Statutes and cases both carry their corpus line (T-12); the response model requires it
        "corpus": corpus_info(db, first.corpus_run_id),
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


def corpus_info(db: Session, corpus_run_id: int) -> dict:
    """Source name and last-refreshed time for the corpus a chunk was ingested from.

    Reusable for search results and citations: pass each hit's corpus_run_id.
    """
    run = db.get(CorpusRun, corpus_run_id)
    if run is None:
        return {"source_name": None, "last_refreshed": None}
    last_refreshed = db.scalar(
        select(func.max(CorpusRun.finished_at)).where(
            CorpusRun.corpus_type == run.corpus_type,
            CorpusRun.source_name == run.source_name,
            CorpusRun.status == "succeeded",
            CorpusRun.records_added > 0,
        )
    )  # max() skips NULL finished_at; no qualifying run gives None
    return {"source_name": run.source_name, "last_refreshed": last_refreshed}

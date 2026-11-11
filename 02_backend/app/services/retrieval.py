from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ResearchQuery, Retrieval
from app.models.case_law_chunk import SOURCE_TYPE as CASE_LAW
from app.retrieval.fusion import FusedHit, fuse, one_per_source
from app.retrieval.keyword import keyword_search
from app.retrieval.records import Candidate
from app.retrieval.vector import vector_search
from app.schemas.cannot_answer import no_relevant_sources
from app.schemas.retrieval import (
    NO_RELEVANT_RESULTS_MESSAGE,
    ConfirmedQueriesResponse,
    ConfirmedQuery,
    RetrievalHit,
    RetrieveRequest,
    RetrieveResponse,
)
from app.services.research_history import query_history
from app.services.sources import current_through, last_refreshed, source_name

GATE_MIN_SIMILARITY = 0.61

RESULTS_FOUND, NO_RELEVANT_RESULTS = "results_found", "no_relevant_results"
CONFIRMED = "confirmed"
RECENT_QUERIES = 20


@dataclass(frozen=True)
class CorpusLine:
    """What one run's hits say about their corpus: when it was last refreshed, and what its
    text is current through. Looked up once per run in a search, then shared by its hits."""

    refreshed_at: datetime | None
    current_through: str | None


def search(db: Session, text: str, jurisdiction: str) -> list[FusedHit]:
    vector = relevant(vector_search(db, text, jurisdiction))
    keyword = relevant(keyword_search(db, text, jurisdiction))
    return one_per_source(fuse(vector, keyword, limit=len(vector) + len(keyword)))


def relevant(candidates: Sequence[Candidate]) -> list[Candidate]:
    return [candidate for candidate in candidates if candidate.similarity >= GATE_MIN_SIMILARITY]


def retrieve(db: Session, user_id: str, request: RetrieveRequest) -> RetrieveResponse:
    query = db.scalar(
        select(ResearchQuery).where(
            ResearchQuery.id == request.query_id,
            ResearchQuery.user_id == user_id,
        )
    )

    if query is None:
        raise HTTPException(404, detail="query_not_found")

    if query.facts_status != CONFIRMED or not query.confirmed_facts:
        raise HTTPException(409, detail="facts_not_confirmed")

    text = search_text(query)
    found = search(db, text, query.jurisdiction)
    refreshed: dict[int, CorpusLine] = {}

    hits = [hit_for(db, fused, rank, refreshed) for rank, fused in enumerate(found, start=1)]
    status = RESULTS_FOUND if hits else NO_RELEVANT_RESULTS

    snapshot = Retrieval(
        query_id=query.id,
        user_id=user_id,
        facts_revision=query.facts_revision,
        status=status,
        jurisdiction=query.jurisdiction,
        issue_category=query.issue_category,
        search_text=text,
        hits=[hit.model_dump(mode="json") for hit in hits],
    )

    db.add(snapshot)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return RetrieveResponse(
        retrieval_id=snapshot.id,
        query_id=query.id,
        facts_revision=snapshot.facts_revision,
        status=status,
        jurisdiction=query.jurisdiction,
        issue_category=query.issue_category,
        hits=hits,
        message=None if hits else NO_RELEVANT_RESULTS_MESSAGE,
        cannot_answer=None if hits else no_relevant_sources(snapshot.jurisdiction),
    )


def search_text(query: ResearchQuery) -> str:
    facts = [fact["text"].strip() for fact in query.confirmed_facts or [] if fact.get("text")]
    return "\n".join([query.description.strip(), *facts])


def hit_for(
    db: Session,
    fused: FusedHit,
    rank: int,
    refreshed: dict[int, CorpusLine],
) -> RetrievalHit:
    """One ranked hit. `refreshed` is the search's own dictionary of corpus lines by run id,
    empty at the start of each search, so each run is looked up only once."""
    row = fused.candidate.row

    if row.corpus_run_id not in refreshed:
        refreshed[row.corpus_run_id] = CorpusLine(
            refreshed_at=last_refreshed(db, row.corpus_run_id),
            current_through=current_through(db, row.corpus_run_id),
        )
    line = refreshed[row.corpus_run_id]

    is_case = row.source_type == CASE_LAW

    return RetrievalHit(
        rank=rank,
        source_id=fused.candidate.source_id,
        source_type="case" if is_case else "statute",
        title=row.title,
        citation=row.citation,
        jurisdiction=row.jurisdiction,
        source_name=source_name(row),
        source_url=row.source_url,
        excerpt=row.text,
        court=row.court_name if is_case else None,
        decision_date=row.decision_date if is_case else None,
        code_title=None if is_case else row.code_title,
        section=None if is_case else row.section,
        effective_date=None if is_case else row.effective_date,
        corpus_refreshed_at=line.refreshed_at,
        current_through=line.current_through,
        score=round(fused.score, 4),
        vector_rank=fused.vector_rank,
        keyword_rank=fused.keyword_rank,
        matched_by=list(fused.matched_by),
    )


def confirmed_queries(db: Session, user_id: str) -> ConfirmedQueriesResponse:
    rows = db.scalars(
        select(ResearchQuery)
        .where(
            ResearchQuery.user_id == user_id,
            ResearchQuery.facts_status == CONFIRMED,
        )
        .order_by(ResearchQuery.created_at.desc(), ResearchQuery.id)
        .limit(RECENT_QUERIES)
    )

    return ConfirmedQueriesResponse(
        queries=[
            ConfirmedQuery(
                query_id=row.id,
                jurisdiction=row.jurisdiction,
                issue_category=row.issue_category,
                description=row.description,
                created_at=row.created_at,
                **query_history(db, user_id, row),
            )
            for row in rows
        ]
    )


def get_retrieval(db: Session, user_id: str, retrieval_id: str) -> RetrieveResponse:
    """Read an owned stored search without creating a second retrieval."""

    snapshot = db.scalar(
        select(Retrieval).where(
            Retrieval.id == retrieval_id,
            Retrieval.user_id == user_id,
        )
    )

    if snapshot is None:
        raise HTTPException(404, detail="retrieval_not_found")

    empty = snapshot.status == NO_RELEVANT_RESULTS

    return RetrieveResponse(
        retrieval_id=snapshot.id,
        query_id=snapshot.query_id,
        facts_revision=snapshot.facts_revision,
        status=snapshot.status,
        jurisdiction=snapshot.jurisdiction,
        issue_category=snapshot.issue_category,
        hits=snapshot.hits,
        message=NO_RELEVANT_RESULTS_MESSAGE if empty else None,
        cannot_answer=no_relevant_sources(snapshot.jurisdiction) if empty else None,
    )

# POST /research/retrieve: the statutes and cases most relevant to a confirmed research request
# (US-04-D, T-24 and T-25; 03_documents/05 API Contract.md, section 4).
#
# The flow: load the user's request, refuse it until its facts are confirmed, search with its
# description and facts (vector + keyword, each through the relevance gate, then fused), turn
# the top hits into the contract's shape, store them as the retrieval snapshot, return them.
#
# Things to know:
# - search() is the part that finds law. It needs no request or user, so the benchmark
#   (app/retrieval/benchmark.py) runs it on its questions directly. Nothing in it calls an LLM.
# - The relevance gate drops every candidate whose cosine similarity to the search text is below
#   GATE_MIN_SIMILARITY, before fusion, as the contract asks ("a separate relevance gate before
#   ranking/display"). When nothing passes, the response is no_relevant_results with no hits,
#   and the snapshot is still stored, so generation can refuse it (409 no_retrieval_results).
# - issue_category is echoed and stored but doesn't filter yet: no chunk has category tags.
#   Tagging is Sprint 2 work (team decision, 2026-10-14). Jurisdiction always filters. A filter
#   mapping categories to code titles was tried and measured on 2026-10-14: no gain on the
#   benchmark, and on 5 held-out questions it hid a correct answer (49 U.S.C. § 32705 for an
#   odometer rollback, filed under "contracts"), so it was taken out again.
# - Adding legal words for everyday phrases to keyword search ("paycheck" -> "wages") was also
#   tried and measured on 2026-10-14: benchmark 7/10 either way, held-out 5/8 -> 4/8 and
#   1/5 -> 2/5. The added words are common across the code (unemployment insurance says
#   "wages" too), so it helped wrong sections as much as right ones and was taken out.
# - facts_revision is the request's revision at retrieval time: 1 after the first confirmation
#   of its facts, raised by each change to them. The snapshot keeps it because changed facts
#   make an earlier retrieval stale for generation (contract, section 5: 409 stale_retrieval).

from collections.abc import Sequence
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
from app.schemas.retrieval import (
    NO_RELEVANT_RESULTS_MESSAGE,
    ConfirmedQueriesResponse,
    ConfirmedQuery,
    RetrievalHit,
    RetrieveRequest,
    RetrieveResponse,
)
from app.services.sources import last_refreshed, source_name

# The lowest cosine similarity a candidate may have and still be used. Measured on the full
# corpus (2026-10-14, Noah's statute snapshot plus 20 opinions). A real request searches the
# description plus the extracted facts, which scores higher than a bare question both ways: an
# off-topic request (a banana bread recipe, with its 4 extracted facts) reached 0.607, a housing
# request 0.824. Of 0.60 / 0.61 / 0.62 / 0.63 / 0.65, only 0.61 kept every benchmark and held-out
# pass (10/10, 5/8) and gave that off-topic request no hits; 0.62 already lost 2 of 8 held-out
# questions. The margin is thin, so re-measure after changing the corpus or the embedding model.
# T-27's benchmark and tests/retrieval/test_retrieval_service.py check it stays right.
GATE_MIN_SIMILARITY = 0.61

RESULTS_FOUND, NO_RELEVANT_RESULTS = "results_found", "no_relevant_results"
CONFIRMED = "confirmed"  # ResearchQuery.facts_status once the user has confirmed the facts
# How many of the user's confirmed searches GET /research/queries lists.
RECENT_QUERIES = 20


# Finds the passages most relevant to `text` in the jurisdictions the query may search.
# Input: db, text (what to search for), jurisdiction ("US-IN" or "US-FED")
# Output: up to 10 FusedHits, one per source, best first; [] when nothing passes the gate
# Raises: ValueError for an unsupported jurisdiction
# Used in: retrieve, app/retrieval/benchmark.py
def search(db: Session, text: str, jurisdiction: str) -> list[FusedHit]:
    vector = relevant(vector_search(db, text, jurisdiction))
    keyword = relevant(keyword_search(db, text, jurisdiction))
    # every candidate is fused, then each source keeps its best chunk
    return one_per_source(fuse(vector, keyword, limit=len(vector) + len(keyword)))


# The candidates that pass the relevance gate, in the order they came in.
# Input: candidates (from one search)
# Output: those with similarity >= GATE_MIN_SIMILARITY
# Used in: search
def relevant(candidates: Sequence[Candidate]) -> list[Candidate]:
    return [candidate for candidate in candidates if candidate.similarity >= GATE_MIN_SIMILARITY]


# Runs retrieval for one of the user's research requests and stores the snapshot.
# Input: db, user_id (the Clerk id from ResearchUser), request
# Output: the contract's response, results_found or no_relevant_results
# Raises: 404 query_not_found for an unknown request or another user's (the same answer for
#         both), 409 facts_not_confirmed until the facts are confirmed
# Used in: routers/retrieval.py
def retrieve(db: Session, user_id: str, request: RetrieveRequest) -> RetrieveResponse:
    query = db.scalar(
        select(ResearchQuery).where(
            ResearchQuery.id == request.query_id, ResearchQuery.user_id == user_id
        )
    )
    if query is None:
        raise HTTPException(404, detail="query_not_found")
    if query.facts_status != CONFIRMED or not query.confirmed_facts:
        raise HTTPException(409, detail="facts_not_confirmed")

    text = search_text(query)
    found = search(db, text, query.jurisdiction)
    refreshed: dict[int, datetime | None] = {}  # corpus_run_id -> last refresh, one lookup per run
    hits = [hit_for(db, fused, rank, refreshed) for rank, fused in enumerate(found, start=1)]
    status = RESULTS_FOUND if hits else NO_RELEVANT_RESULTS

    snapshot = Retrieval(
        query_id=query.id,
        user_id=user_id,
        facts_revision=query.facts_revision,  # the revision of the facts searched above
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
        # the stored value: query is reloaded after the commit and may have newer facts by then
        facts_revision=snapshot.facts_revision,
        status=status,
        jurisdiction=query.jurisdiction,
        issue_category=query.issue_category,
        hits=hits,
        message=None if hits else NO_RELEVANT_RESULTS_MESSAGE,
    )


# What a request is searched with: the description, then each confirmed fact on its own line.
# Input: query (a ResearchQuery with confirmed facts)
# Output: the search text
# Used in: retrieve
def search_text(query: ResearchQuery) -> str:
    facts = [fact["text"].strip() for fact in query.confirmed_facts or [] if fact.get("text")]
    return "\n".join([query.description.strip(), *facts])


# Turns one fused hit into the contract's hit.
# Input: db, fused, rank (1-based), refreshed (cache of last_refreshed by run id, filled here)
# Output: a RetrievalHit
# Used in: retrieve
def hit_for(
    db: Session, fused: FusedHit, rank: int, refreshed: dict[int, datetime | None]
) -> RetrievalHit:
    row = fused.candidate.row
    if row.corpus_run_id not in refreshed:
        refreshed[row.corpus_run_id] = last_refreshed(db, row.corpus_run_id)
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
        corpus_refreshed_at=refreshed[row.corpus_run_id],
        score=round(fused.score, 4),
        vector_rank=fused.vector_rank,
        keyword_rank=fused.keyword_rank,
        matched_by=list(fused.matched_by),
    )


# The user's searches that retrieval can run on (facts confirmed), newest first. Lets
# /research/results offer them when it's opened without a query_id.
# Input: db, user_id
# Output: the response of GET /research/queries
# Used in: routers/retrieval.py
def confirmed_queries(db: Session, user_id: str) -> ConfirmedQueriesResponse:
    rows = db.scalars(
        select(ResearchQuery)
        .where(ResearchQuery.user_id == user_id, ResearchQuery.facts_status == CONFIRMED)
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
            )
            for row in rows
        ]
    )

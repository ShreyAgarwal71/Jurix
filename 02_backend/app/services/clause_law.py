from typing import Literal, cast

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.clause import Clause
from app.models.clause_law_lookup import ClauseLawLookup
from app.models.clause_risk import ClauseRisk
from app.models.documents import Document
from app.schemas.clause_law import ClauseLawResponse
from app.schemas.operations import JobError
from app.schemas.retrieval import RetrievalHit
from app.services.retrieval import hit_for, search

FlaggedCategory = Literal[
    "mandatory_arbitration",
    "auto_renewal",
    "unilateral_amendment",
    "liability_waiver",
    "non_compete",
]

CATEGORY_SEARCH_TEXT: dict[FlaggedCategory, str] = {
    "mandatory_arbitration": (
        "Mandatory binding arbitration agreements, dispute resolution, "
        "arbitration requirements and exceptions."
    ),
    "auto_renewal": (
        "Automatic contract renewal, subscription renewal, "
        "cancellation notice and disclosure requirements."
    ),
    "unilateral_amendment": (
        "Unilateral contract modification, changes to contract terms, "
        "notice and assent requirements."
    ),
    "liability_waiver": (
        "Waiver or limitation of liability, releases, exculpatory clauses and limits on damages."
    ),
    "non_compete": (
        "Non-compete agreements, restrictive covenants, "
        "restrictions on competitive employment and business activity."
    ),
}


def law_search_text(category: FlaggedCategory, clause_text: str) -> str:
    """Combine the risk category's search terms with the original clause."""
    text = clause_text.strip()
    if not text:
        raise ValueError("Clause text is required.")

    return f"{CATEGORY_SEARCH_TEXT[category]}\n\nContract clause:\n{text}"


def find_clause_law(
    db: Session,
    category: FlaggedCategory,
    clause_text: str,
    jurisdiction: Literal["US-IN", "US-FED"],
) -> list[RetrievalHit]:
    """Find up to three relevant sources for one flagged clause."""
    if jurisdiction not in ("US-IN", "US-FED"):
        raise ValueError("Unsupported jurisdiction.")

    text = law_search_text(category, clause_text)
    refreshed = {}
    hits: list[RetrievalHit] = []
    seen = set()

    # The search already keeps one hit per opinion or section, but two opinions can be filed
    # under one citation, and to the reader that is one source listed twice. So only the
    # best-ranked hit of each citation is kept, and the check runs before the hit is built.
    for fused in search(db, text, jurisdiction):
        row = fused.candidate.row
        if (row.source_type, row.citation) in seen:
            continue
        seen.add((row.source_type, row.citation))
        hits.append(hit_for(db, fused, len(hits) + 1, refreshed))
        if len(hits) == 3:
            break

    return hits


def lookup_and_store_clause_law(
    db: Session,
    clause_id: str,
    jurisdiction: Literal["US-IN", "US-FED"],
) -> ClauseLawLookup:
    """Reuse completed evidence or stage a new lookup for a flagged clause."""
    if jurisdiction not in ("US-IN", "US-FED"):
        raise ValueError("Unsupported jurisdiction.")

    # Serialize lookups for this clause to prevent duplicate rows.
    risk = db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == clause_id).with_for_update())
    if risk is None:
        raise ValueError("A law lookup requires a flagged clause.")

    existing = db.scalar(
        select(ClauseLawLookup)
        .where(
            ClauseLawLookup.clause_id == clause_id,
            ClauseLawLookup.jurisdiction == jurisdiction,
        )
        .execution_options(populate_existing=True)
    )
    if existing is not None and existing.status in (
        "results_found",
        "no_relevant_results",
    ):
        return existing

    clause = db.get(Clause, clause_id)
    if clause is None:
        raise ValueError("Clause not found.")

    category = cast(FlaggedCategory, risk.category)
    hits = find_clause_law(db, category, clause.text, jurisdiction)

    lookup = existing
    if lookup is None:
        lookup = ClauseLawLookup(
            clause_id=clause_id,
            jurisdiction=jurisdiction,
        )
        db.add(lookup)

    lookup.search_text = law_search_text(category, clause.text)
    lookup.status = "results_found" if hits else "no_relevant_results"
    lookup.hits = [hit.model_dump(mode="json") for hit in hits]
    lookup.error = None
    db.flush()
    return lookup


def pending_law_clause_ids(
    db: Session,
    document_id: str,
    jurisdiction: Literal["US-IN", "US-FED"],
) -> list[str]:
    """Return flagged clauses without a completed lookup in this scope."""
    if jurisdiction not in ("US-IN", "US-FED"):
        raise ValueError("Unsupported jurisdiction.")

    return list(
        db.scalars(
            select(Clause.id)
            .join(ClauseRisk, ClauseRisk.clause_id == Clause.id)
            .outerjoin(
                ClauseLawLookup,
                and_(
                    ClauseLawLookup.clause_id == Clause.id,
                    ClauseLawLookup.jurisdiction == jurisdiction,
                ),
            )
            .where(
                Clause.document_id == document_id,
                or_(
                    ClauseLawLookup.id.is_(None),
                    ClauseLawLookup.status.not_in(["results_found", "no_relevant_results"]),
                ),
            )
            .order_by(Clause.position)
        )
    )


def set_clause_law_state(
    db: Session,
    clause_id: str,
    jurisdiction: Literal["US-IN", "US-FED"],
    status: Literal["running", "failed"],
    error: JobError | None = None,
) -> ClauseLawLookup:
    """Stage an attempt's state; completed evidence is never overwritten."""
    if jurisdiction not in ("US-IN", "US-FED"):
        raise ValueError("Unsupported jurisdiction.")
    if status not in ("running", "failed") or (status == "failed") != (error is not None):
        raise ValueError("Only a failed lookup must have an error.")

    risk = db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == clause_id).with_for_update())
    if risk is None:
        raise ValueError("A law lookup requires a flagged clause.")
    lookup = db.scalar(
        select(ClauseLawLookup)
        .where(ClauseLawLookup.clause_id == clause_id, ClauseLawLookup.jurisdiction == jurisdiction)
        .execution_options(populate_existing=True)
    )
    if lookup is not None and lookup.status in ("results_found", "no_relevant_results"):
        return lookup
    clause = db.get(Clause, clause_id)
    if clause is None:
        raise ValueError("Clause not found.")
    if lookup is None:
        lookup = ClauseLawLookup(clause_id=clause_id, jurisdiction=jurisdiction)
        db.add(lookup)
    lookup.search_text = law_search_text(cast(FlaggedCategory, risk.category), clause.text)
    lookup.status = status
    lookup.hits = []
    lookup.error = error.model_dump(mode="json") if error is not None else None
    db.flush()
    return lookup


def law_lookups_by_clause(
    db: Session,
    document_id: str,
    jurisdiction: Literal["US-IN", "US-FED"],
) -> dict[str, ClauseLawResponse]:
    """Read stored evidence without starting any searches."""
    if jurisdiction not in ("US-IN", "US-FED"):
        raise ValueError("Unsupported jurisdiction.")

    rows = db.execute(
        select(Clause.id, ClauseLawLookup)
        .join(ClauseRisk, ClauseRisk.clause_id == Clause.id)
        .outerjoin(
            ClauseLawLookup,
            and_(
                ClauseLawLookup.clause_id == Clause.id,
                ClauseLawLookup.jurisdiction == jurisdiction,
            ),
        )
        .where(Clause.document_id == document_id)
    )

    return {
        clause_id: ClauseLawResponse(
            retrieval_id=lookup.id if lookup else None,
            jurisdiction=jurisdiction,
            status=(
                cast(
                    Literal[
                        "pending",
                        "running",
                        "results_found",
                        "no_relevant_results",
                        "failed",
                    ],
                    lookup.status,
                )
                if lookup is not None
                else "pending"
            ),
            sources=[RetrievalHit.model_validate(hit) for hit in lookup.hits] if lookup else [],
            error=JobError.model_validate(lookup.error) if lookup and lookup.error else None,
        )
        for clause_id, lookup in rows
    }


def saved_law_source(
    db: Session,
    user_id: str,
    retrieval_id: str,
    source_id: str,
) -> RetrievalHit:
    """Return saved evidence only to the document's owner."""
    lookup = db.scalar(
        select(ClauseLawLookup)
        .join(Clause, Clause.id == ClauseLawLookup.clause_id)
        .join(Document, Document.id == Clause.document_id)
        .where(
            ClauseLawLookup.id == retrieval_id,
            Document.user_id == user_id,
            ClauseLawLookup.status == "results_found",
        )
    )

    if lookup is not None:
        for hit in lookup.hits:
            if hit["source_id"] == source_id:
                return RetrievalHit.model_validate(hit)

    raise HTTPException(404, detail="source_not_found")

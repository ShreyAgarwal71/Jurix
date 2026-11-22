"""T-146 history reads and reruns; never clean up history or generate an answer."""

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, true
from sqlalchemy.orm import Session

from app.models.answer import Answer
from app.models.matter import Matter
from app.models.matter_item import MatterItem
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.models.user import User
from app.schemas.past_searches import (
    OpenTarget,
    PastSearch,
    PastSearchesResponse,
    RerunResponse,
    RetrievalChange,
    RetrievalComparison,
    SavedMatter,
)
from app.schemas.retrieval import RetrieveRequest, RetrieveResponse
from app.services.research_history import query_history
from app.services.retrieval import get_retrieval, retrieve


def recorded_only():
    # The checkout predates T-149's per-request history flag: all its rows are recorded.
    # T-149 can add history_recorded without changing this reader. Never filter on
    # the user's CURRENT pause setting, which would incorrectly hide older history.
    marker = getattr(ResearchQuery, "history_recorded", None)
    return true() if marker is None else marker.is_(True)


def saved_matters(db: Session, user_id: str, query_id: str) -> list[SavedMatter]:
    """Find owned matters linked directly or through a saved answer."""
    saved_answer = (
        select(MatterItem.id)
        .join(Answer, Answer.id == MatterItem.item_id)
        .where(
            MatterItem.matter_id == Matter.id,
            MatterItem.item_type == "answer",
            Answer.user_id == user_id,
            Answer.query_id == query_id,
        )
        .correlate(Matter)
        .exists()
    )

    rows = db.scalars(
        select(Matter)
        .join(User, User.id == Matter.user_id)
        .where(
            User.clerk_user_id == user_id,
            or_(Matter.research_query_id == query_id, saved_answer),
        )
        .order_by(Matter.name, Matter.id)
    )

    return [SavedMatter(matter_id=row.id, name=row.name) for row in rows]


def list_searches(
    db: Session,
    user_id: str,
    limit: int = 20,
    cursor: str | None = None,
) -> PastSearchesResponse:
    """List owned history newest first, including unfinished requests."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    conditions = [ResearchQuery.user_id == user_id, recorded_only()]

    if cursor is not None:
        anchor = db.scalar(
            select(ResearchQuery).where(*conditions, ResearchQuery.id == cursor)
        )
        if anchor is None:
            raise HTTPException(422, detail="invalid_cursor")

        conditions.append(
            or_(
                ResearchQuery.created_at < anchor.created_at,
                and_(
                    ResearchQuery.created_at == anchor.created_at,
                    ResearchQuery.id > anchor.id,
                ),
            )
        )

    rows = list(
        db.scalars(
            select(ResearchQuery)
            .where(*conditions)
            .order_by(ResearchQuery.created_at.desc(), ResearchQuery.id)
            .limit(limit + 1)
        )
    )
    page = rows[:limit]
    queries = []

    for row in page:
        history = query_history(db, user_id, row)
        status = history["answer_status"]
        outcome = status if status in {"answered", "no_answer"} else "not_finished"

        if row.facts_status != "confirmed":
            outcome = "not_finished"

        if history["latest_answer_id"] is not None:
            target = OpenTarget(
                kind="answer",
                resource_id=history["latest_answer_id"],
            )
        elif history["latest_retrieval_id"] is not None:
            target = OpenTarget(
                kind="results",
                resource_id=history["latest_retrieval_id"],
            )
        else:
            target = OpenTarget(kind="intake", resource_id=row.id)

        queries.append(
            PastSearch(
                query_id=row.id,
                jurisdiction=row.jurisdiction,
                issue_category=row.issue_category,
                description=row.description,
                created_at=row.created_at,
                description_first_line=(
                    row.description.splitlines()[0] if row.description else ""
                ),
                facts_status=row.facts_status,
                outcome=outcome,
                saved_in_matters=saved_matters(db, user_id, row.id),
                open_target=target,
                **history,
            )
        )

    return PastSearchesResponse(
        queries=queries,
        next_cursor=page[-1].id if len(rows) > limit else None,
    )


def compare_retrievals(
    original: RetrieveResponse | None,
    current: RetrieveResponse,
) -> RetrievalComparison:
    """Compare source order and exact stored passage text."""
    old_hits = original.hits if original is not None else []
    before = {hit.source_id: hit for hit in old_hits}
    after = {hit.source_id: hit for hit in current.hits}
    changes = []

    for hit in current.hits:
        previous = before.get(hit.source_id)
        kinds = []

        if previous is None:
            kinds.append("appeared")
        else:
            if previous.rank != hit.rank:
                kinds.append("moved")
            if previous.excerpt != hit.excerpt:
                kinds.append("changed")

        for kind in kinds:
            changes.append(
                RetrievalChange(
                    source_id=hit.source_id,
                    kind=kind,
                    old_rank=previous.rank if previous is not None else None,
                    new_rank=hit.rank,
                )
            )

    for hit in old_hits:
        if hit.source_id not in after:
            changes.append(
                RetrievalChange(
                    source_id=hit.source_id,
                    kind="disappeared",
                    old_rank=hit.rank,
                    new_rank=None,
                )
            )

    unchanged = (
        original is not None
        and [(hit.source_id, hit.excerpt) for hit in old_hits]
        == [(hit.source_id, hit.excerpt) for hit in current.hits]
    )

    return RetrievalComparison(unchanged=unchanged, changes=changes)


def rerun_search(
    db: Session,
    user_id: str,
    query_id: str,
) -> RerunResponse:
    """Search current facts and corpus without replacing the original run."""
    owned = select(ResearchQuery).where(
        ResearchQuery.id == query_id,
        ResearchQuery.user_id == user_id,
    )
    if db.scalar(owned) is None:
        raise HTTPException(404, detail="query_not_found")

    latest_id = db.scalar(
        select(Retrieval.id)
        .where(
            Retrieval.user_id == user_id,
            Retrieval.query_id == query_id,
        )
        .order_by(Retrieval.created_at.desc(), Retrieval.id.desc())
        .limit(1)
    )

    # Freeze the baseline BEFORE locking/searching/committing, so concurrent reruns
    # retain their own originals. Never reread old passages from the current corpus.
    original = (
        get_retrieval(db, user_id, latest_id).model_copy(deep=True)
        if latest_id is not None
        else None
    )

    # Protect current facts until retrieve commits its new snapshot.
    query = db.scalar(
        owned.with_for_update().execution_options(populate_existing=True)
    )
    if query is None:
        raise HTTPException(404, detail="query_not_found")

    if query.facts_status != "confirmed" or not query.confirmed_facts:
        raise HTTPException(409, detail="facts_not_confirmed")

    new = retrieve(db, user_id, RetrieveRequest(query_id=query_id))

    return RerunResponse(
        original_retrieval=original,
        new_retrieval=new,
        comparison=compare_retrievals(original, new),
    )
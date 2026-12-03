"""T-146 history reads and reruns; never clean up history or generate an answer."""

from fastapi import HTTPException
from sqlalchemy import Row, and_, or_, select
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
from app.services.history_controls import lock_history
from app.services.research_history import query_history
from app.services.retrieval import get_retrieval, retrieve


def recorded_only():
    return ResearchQuery.history_recorded.is_(True)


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


def kept_answer(db: Session, user_id: str, row: ResearchQuery) -> Row | None:
    """The id and status of the newest answer for the request's current facts.

    "Run again" stores a new search without an answer; the request keeps the
    answer it already has, so Past searches still shows and opens it. Only the
    two columns the list reads are loaded, not the answer's large JSON columns.
    """
    return db.execute(
        select(Answer.id, Answer.status)
        .where(
            Answer.user_id == user_id,
            Answer.query_id == row.id,
            Answer.facts_revision == row.facts_revision,
        )
        .order_by(Answer.created_at.desc(), Answer.id.desc())
        .limit(1)
    ).first()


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
        anchor = db.scalar(select(ResearchQuery).where(*conditions, ResearchQuery.id == cursor))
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

        kept = None
        if (
            history["latest_answer_id"] is None
            and status == "not_requested"
            and row.facts_status == "confirmed"
        ):
            kept = kept_answer(db, user_id, row)

        if kept is not None:
            outcome = "answered" if kept.status == "answered" else "no_answer"
            target = OpenTarget(kind="answer", resource_id=kept.id)
        elif history["latest_answer_id"] is not None:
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
                description_first_line=(row.description.splitlines()[0] if row.description else ""),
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

    unchanged = original is not None and [(hit.source_id, hit.excerpt) for hit in old_hits] == [
        (hit.source_id, hit.excerpt) for hit in current.hits
    ]

    return RetrievalComparison(unchanged=unchanged, changes=changes)


def original_retrieval_id(
    db: Session,
    user_id: str,
    query_id: str,
    facts_revision: int,
) -> str | None:
    """The oldest search for the current facts, else the latest search (or None)."""
    owned = select(Retrieval.id).where(
        Retrieval.user_id == user_id,
        Retrieval.query_id == query_id,
    )
    first_for_facts = db.scalar(
        owned.where(Retrieval.facts_revision == facts_revision)
        .order_by(Retrieval.created_at, Retrieval.id)
        .limit(1)
    )
    if first_for_facts is not None:
        return first_for_facts

    # No search for these facts yet: keep the latest search as the baseline.
    return db.scalar(owned.order_by(Retrieval.created_at.desc(), Retrieval.id.desc()).limit(1))


def rerun_search(
    db: Session,
    user_id: str,
    query_id: str,
) -> RerunResponse:
    """Search current facts and corpus without replacing the original run.

    "The original" is the request's first search for its current facts, so every
    "Run again" compares with that same run, not with the previous re-run.
    """
    owned = select(ResearchQuery).where(
        ResearchQuery.id == query_id,
        ResearchQuery.user_id == user_id,
    )
    row = db.scalar(owned)
    if row is None:
        raise HTTPException(404, detail="query_not_found")

    original_id = original_retrieval_id(db, user_id, query_id, row.facts_revision)

    # Freeze the baseline BEFORE locking/searching/committing, so concurrent reruns
    # retain their own originals. Never reread old passages from the current corpus.
    original = (
        get_retrieval(db, user_id, original_id).model_copy(deep=True)
        if original_id is not None
        else None
    )

    # Protect current facts until retrieve commits its new snapshot.
    lock_history(db, user_id)
    query = db.scalar(owned.with_for_update().execution_options(populate_existing=True))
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

"""Owned research read-back and explicit scope broadening (T-97)."""

from copy import deepcopy
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.schemas.intake import IntakeReadResponse
from app.services.history_controls import lock_history


def _owned(db: Session, user_id: str, query_id: str, *, lock: bool = False) -> ResearchQuery:
    statement = select(ResearchQuery).where(
        ResearchQuery.id == query_id,
        ResearchQuery.user_id == user_id,
    )
    if lock:
        statement = statement.with_for_update()

    query = db.scalar(statement)
    if query is None:
        raise HTTPException(404, detail="intake_not_found")

    return query


def response_for(query: ResearchQuery) -> IntakeReadResponse:
    facts = query.confirmed_facts if query.facts_status == "confirmed" else query.extracted_facts

    return IntakeReadResponse(
        query_id=query.id,
        jurisdiction=query.jurisdiction,
        issue_category=query.issue_category,
        description=query.description,
        facts_status=query.facts_status,
        facts_revision=query.facts_revision,
        facts=facts or [],
        clarifying_questions=query.clarifying_questions,
        urgency={
            "flags": query.urgency_flags,
            "dismissed": query.urgency_dismissed,
        },
        broadened_from_query_id=query.broadened_from_query_id,
        created_at=query.created_at,
        updated_at=query.updated_at,
    )


def read_intake(db: Session, user_id: str, query_id: str) -> IntakeReadResponse:
    return response_for(_owned(db, user_id, query_id))


def broaden_intake(db: Session, user_id: str, query_id: str) -> IntakeReadResponse:
    lock_history(db, user_id)
    original = _owned(db, user_id, query_id, lock=True)

    latest = db.scalar(
        select(Retrieval)
        .where(
            Retrieval.query_id == query_id,
            Retrieval.user_id == user_id,
        )
        .order_by(Retrieval.created_at.desc(), Retrieval.id.desc())
        .limit(1)
    )

    if (
        original.jurisdiction != "US-FED"
        or original.facts_status != "confirmed"
        or not original.confirmed_facts
        or latest is None
        or latest.status != "no_relevant_results"
        or latest.facts_revision != original.facts_revision
    ):
        raise HTTPException(409, detail="cannot_broaden_request")

    facts = [
        {"fact_id": f"fact-{uuid4().hex}", "text": fact["text"]}
        for fact in original.confirmed_facts
    ]

    widened = ResearchQuery(
        user_id=user_id,
        jurisdiction="US-IN",
        issue_category=original.issue_category,
        description=original.description,
        facts_status="confirmed",
        facts_revision=1,
        confirmed_facts=facts,
        extracted_facts=deepcopy(facts),
        clarifying_questions=[],
        urgency_flags=deepcopy(original.urgency_flags),
        urgency_dismissed=False,
        broadened_from_query_id=original.id,
    )

    db.add(widened)
    try:
        db.commit()
        db.refresh(widened)
    except Exception:
        db.rollback()
        raise

    return response_for(widened)

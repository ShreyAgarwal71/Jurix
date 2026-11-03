"""Latest owned research outcome for the confirmed-query picker."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.answer import Answer
from app.models.operation import Operation
from app.models.retrieval import Retrieval
from app.schemas.cannot_answer import no_relevant_sources, no_supported_answer


def query_history(db: Session, user_id: str, query) -> dict:
    state = {
        "latest_retrieval_id": None,
        "latest_answer_id": None,
        "answer_status": "not_requested",
        "cannot_answer": None,
    }

    latest = db.scalar(
        select(Retrieval)
        .where(
            Retrieval.user_id == user_id,
            Retrieval.query_id == query.id,
        )
        .order_by(Retrieval.created_at.desc(), Retrieval.id.desc())
        .limit(1)
    )

    if latest is None:
        return state

    state["latest_retrieval_id"] = latest.id

    if latest.facts_revision != query.facts_revision:
        return state

    if latest.status == "no_relevant_results":
        state.update(
            answer_status="no_answer",
            cannot_answer=no_relevant_sources(latest.jurisdiction),
        )
        return state

    answer = db.scalar(
        select(Answer)
        .where(
            Answer.user_id == user_id,
            Answer.query_id == query.id,
            Answer.retrieval_id == latest.id,
            Answer.facts_revision == latest.facts_revision,
        )
        .order_by(Answer.created_at.desc(), Answer.id.desc())
        .limit(1)
    )

    operation = db.scalar(
        select(Operation)
        .where(
            Operation.user_id == user_id,
            Operation.resource_id == latest.id,
            Operation.operation == "generate_answer",
        )
        .order_by(Operation.created_at.desc(), Operation.id.desc())
        .limit(1)
    )

    if operation is not None and (
        answer is None
        or (operation.created_at, operation.id) > (answer.created_at, answer.id)
    ):
        if operation.status in {"queued", "running"}:
            state["answer_status"] = "pending"
            return state

        if operation.status == "failed":
            state["answer_status"] = "failed"
            return state

    if answer is not None:
        state["latest_answer_id"] = answer.id
        state["answer_status"] = "answered" if answer.status == "answered" else "no_answer"

        if answer.status == "insufficient_support":
            state["cannot_answer"] = no_supported_answer()

    return state
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.answer import Answer
from app.models.clause import Clause
from app.models.clause_explanation import ClauseExplanation
from app.models.clause_question import ClauseQuestion
from app.models.documents import Document
from app.models.feedback import Feedback
from app.schemas.feedback import REASONS, FeedbackRequest, FeedbackResponse
from app.services.history_controls import lock_history


def response(row: Feedback) -> FeedbackResponse:
    return FeedbackResponse(
        feedback_id=row.id,
        target_type=row.target_type,
        target_id=row.target_id,
        rating=row.rating,
        reason=row.reason,
        comment=row.comment,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def my_feedback(
    db: Session,
    user_id: str,
    target_type: str,
    target_id: str,
):
    row = db.scalar(
        select(Feedback).where(
            Feedback.user_id == user_id,
            Feedback.target_type == target_type,
            Feedback.target_id == target_id,
        )
    )
    return response(row) if row is not None else None


def target(
    db: Session,
    user_id: str,
    kind: str,
    target_id: str,
    *,
    lock=False,
) -> dict:
    # Lock published targets during writes so deletion cannot race the upsert.
    if kind == "answer":
        statement = select(Answer).where(
            Answer.id == target_id,
            Answer.user_id == user_id,
            Answer.status == "answered",
            Answer.word_count > 0,
        )
        row = db.scalar(statement.with_for_update() if lock else statement)

        if row is not None:
            return {
                "kind": "research_answer",
                "answer_id": row.id,
                "query_id": row.query_id,
                "open_target": {
                    "kind": "answer",
                    "resource_id": row.id,
                },
            }

        model = ClauseQuestion
        conditions = [
            model.status == "answered",
            model.word_count > 0,
        ]
    else:
        model = ClauseExplanation
        conditions = []

    statement = (
        select(model, Document, Clause)
        .join(Document, Document.id == model.document_id)
        .join(Clause, Clause.id == model.clause_id)
        .where(
            model.id == target_id,
            Document.user_id == user_id,
            *conditions,
        )
    )

    found = db.execute(statement.with_for_update() if lock else statement).one_or_none()

    if found is None:
        raise HTTPException(404, detail="feedback_target_not_found")

    row, document, clause = found

    return {
        "kind": "clause_answer" if kind == "answer" else "explanation",
        "document_id": document.id,
        "document_title": document.title,
        "clause_id": clause.id,
        "clause_position": clause.position,
        "answer_id": row.id if kind == "answer" else None,
        "explanation_id": row.id if kind == "explanation" else None,
        "open_target": {
            "kind": "document",
            "resource_id": document.id,
            "clause_id": clause.id,
            "question_id": row.id if kind == "answer" else None,
        },
    }


def save_feedback(
    db: Session,
    user_id: str,
    request: FeedbackRequest,
) -> FeedbackResponse:
    try:
        lock_history(db, user_id)

        target(
            db,
            user_id,
            request.target_type,
            request.target_id,
            lock=True,
        )

        statement = (
            insert(Feedback)
            .values(
                id=str(uuid4()),
                user_id=user_id,
                **request.model_dump(),
            )
            .on_conflict_do_update(
                constraint="feedback_one_per_target",
                set_={
                    "rating": request.rating,
                    "reason": request.reason,
                    "comment": request.comment,
                    "updated_at": func.clock_timestamp(),
                },
            )
            .returning(Feedback)
        )

        row = db.scalar(statement.execution_options(populate_existing=True))
        result = response(row)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def admin_feedback(db: Session) -> dict:
    totals = {kind: {"up": 0, "down": 0} for kind in ["answer", "explanation"]}

    for kind, rating, count in db.execute(
        select(
            Feedback.target_type,
            Feedback.rating,
            func.count(),
        ).group_by(
            Feedback.target_type,
            Feedback.rating,
        )
    ):
        totals[kind][rating] = count

    reasons = dict.fromkeys(REASONS, 0)

    for reason, count in db.execute(
        select(Feedback.reason, func.count())
        .where(Feedback.rating == "down")
        .group_by(Feedback.reason)
    ):
        reasons[reason] = count

    latest = []
    rows = db.scalars(select(Feedback).order_by(Feedback.updated_at.desc(), Feedback.id).limit(50))

    for row in rows:
        item = response(row).model_dump(mode="json")

        try:
            item["target"] = target(
                db,
                row.user_id,
                row.target_type,
                row.target_id,
            )
        except HTTPException as error:
            if error.status_code == 404:
                continue
            raise

        item["open_target"] = item["target"]["open_target"]
        latest.append(item)

    return {
        "totals": totals,
        "reason_counts": reasons,
        "latest": latest,
        "disclaimer": "Research, not legal advice.",
    }


def admin_target(db: Session, feedback_id: str) -> dict:
    row = db.get(Feedback, feedback_id)

    # The administrator is only reading, so the save path's sentence would mislead here.
    if row is None:
        raise HTTPException(404, detail="feedback_item_not_found")

    try:
        descriptor = target(
            db,
            row.user_id,
            row.target_type,
            row.target_id,
            lock=True,
        )
    except HTTPException as error:
        if error.status_code == 404:
            raise HTTPException(404, detail="feedback_item_not_found") from error
        raise

    if descriptor["kind"] == "research_answer":
        from app.services.answers import response_for

        content = response_for(
            db,
            db.get(Answer, row.target_id),
        ).model_dump(mode="json")
    elif descriptor["kind"] == "clause_answer":
        from app.services.clause_questions import response_for

        content = response_for(
            db.get(ClauseQuestion, row.target_id),
        ).model_dump(mode="json")
    else:
        from app.schemas.explanations import ExplanationResponse

        content = ExplanationResponse.model_validate(
            db.get(ClauseExplanation, row.target_id)
        ).model_dump(mode="json")

    # Return only the rated artifact, without granting ownership or editing rights.
    content.pop("my_feedback", None)

    return {
        "target": descriptor,
        "content": content,
        "disclaimer": "Research, not legal advice.",
    }

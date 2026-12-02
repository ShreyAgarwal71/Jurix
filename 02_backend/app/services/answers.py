"""Generate and read saved answers.

Answer content, evidence, and validation reports remain saved snapshots.
Urgency is read from the current owned research request.
"""

import json
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.client import AiClient, ModelTimeoutError, ModelUnavailableError
from app.ai.purdue_genai import client_from_settings
from app.core.errors import retry_after_headers
from app.models.answer import Answer
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.models.statute_chunk import StatuteChunk
from app.models.user import User
from app.schemas.cannot_answer import (
    NO_SUPPORT_MESSAGE,
    no_supported_answer,
)
from app.schemas.generation import GenerateRequest, GenerateResponse
from app.schemas.retrieval import RetrievalHit
from app.schemas.urgency import UrgencyResponse
from app.services.feedback import my_feedback
from app.services.generation import (
    DETAILED,
    MAX_WORDS,
    STYLE_LIMITS,
    TARGET_WORDS,
    VALIDATION_VERSION,
    FinishedAnswer,
    GenerationOutputError,
    NoVerdictError,
    Passage,
    draft_answer,
    finish_answer,
    word_count,
)
from app.services.sources import hits_of_search

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/retrieval_security_deposit.json"
DEMO_RETRIEVAL_ID = "ret_demo_01"


class RetrievalSnapshot(BaseModel):
    """Generation inputs and the complete evidence to preserve."""

    retrieval_id: str
    query_id: str
    facts_revision: int
    status: Literal["results_found", "no_relevant_results"]
    facts: list[str]
    passages: list[Passage]
    available_sources: list[RetrievalHit] = Field(default_factory=list)


def find_snapshot(
    db: Session,
    user_id: str,
    retrieval_id: str,
) -> RetrievalSnapshot | None:
    if retrieval_id == DEMO_RETRIEVAL_ID:
        return demo_snapshot()

    retrieval = db.scalar(
        select(Retrieval).where(
            Retrieval.id == retrieval_id,
            Retrieval.user_id == user_id,
        )
    )

    if retrieval is None:
        return None

    query = db.get(ResearchQuery, retrieval.query_id)

    if query.facts_revision != retrieval.facts_revision:
        raise HTTPException(409, detail="stale_retrieval")

    return RetrievalSnapshot(
        retrieval_id=retrieval.id,
        query_id=retrieval.query_id,
        facts_revision=retrieval.facts_revision,
        status=retrieval.status,
        facts=[fact["text"] for fact in query.confirmed_facts],
        passages=retrieval.hits,
        available_sources=retrieval.hits,
    )


def demo_snapshot() -> RetrievalSnapshot:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    retrieval = fixture["retrieval"]

    return RetrievalSnapshot(
        retrieval_id=retrieval["retrieval_id"],
        query_id=retrieval["query_id"],
        facts_revision=retrieval["facts_revision"],
        status=retrieval["status"],
        facts=[fact["text"] for fact in fixture["confirmed_facts"]["facts"]],
        passages=retrieval["hits"],
        available_sources=retrieval["hits"],
    )


def with_local_ids(
    db: Session,
    snapshot: RetrievalSnapshot,
) -> RetrievalSnapshot:
    """Replace demo statute IDs with matching IDs from this database."""

    passages = []

    for passage in snapshot.passages:
        local_id = None

        if passage.source_type == "statute":
            local_id = db.scalar(
                select(func.min(StatuteChunk.id)).where(
                    StatuteChunk.citation == passage.citation,
                    StatuteChunk.chunk_index == 0,
                )
            )

        if local_id is not None:
            passage = passage.model_copy(update={"source_id": str(local_id)})

        passages.append(passage)

    local_ids = {
        original.source_id: local.source_id
        for original, local in zip(
            snapshot.passages,
            passages,
            strict=True,
        )
    }

    return snapshot.model_copy(
        update={
            "passages": passages,
            "available_sources": [
                hit.model_copy(
                    update={
                        "source_id": local_ids.get(
                            hit.source_id,
                            hit.source_id,
                        )
                    }
                )
                for hit in snapshot.available_sources
            ],
        }
    )


def generation_client() -> AiClient:
    return client_from_settings()


def generate_answer(
    db: Session,
    user_id: str,
    request: GenerateRequest,
) -> GenerateResponse:
    snapshot = find_snapshot(db, user_id, request.retrieval_id)

    if snapshot is None:
        raise HTTPException(404, detail="retrieval_not_found")

    if snapshot.status == "no_relevant_results":
        raise HTTPException(409, detail="no_retrieval_results")

    answer = stored_answer(db, user_id, snapshot)

    if answer is None:
        if snapshot.retrieval_id == DEMO_RETRIEVAL_ID:
            snapshot = with_local_ids(db, snapshot)

        # The style is read once, when the answer is written, and stored with it, so a later
        # change of the setting never rewrites a stored answer (T-141).
        style = answer_style_of(db, user_id)

        # Release the connection while waiting for model calls.
        db.commit()

        answer = store_answer(
            db,
            user_id,
            snapshot,
            answer_sentences(snapshot, style),
            style,
        )

    return response_for(db, answer)


def stored_answer(
    db: Session,
    user_id: str,
    snapshot: RetrievalSnapshot,
) -> Answer | None:
    return db.scalar(
        select(Answer).where(
            Answer.user_id == user_id,
            Answer.retrieval_id == snapshot.retrieval_id,
            Answer.facts_revision == snapshot.facts_revision,
        )
    )


def answer_style_of(db: Session, user_id: str) -> str:
    """The style the user's Settings ask for (T-141). A user without a settings row gets
    DETAILED, the style every answer had before the setting existed."""
    return db.scalar(select(User.answer_style).where(User.clerk_user_id == user_id)) or DETAILED


def answer_sentences(snapshot: RetrievalSnapshot, style: str = DETAILED) -> FinishedAnswer:
    """The checked answer for a research retrieval, at the lengths of its style (STYLE_LIMITS)."""
    limits = STYLE_LIMITS[style]
    return checked_answer(
        snapshot.facts, snapshot.passages, limits.target_words, limits.max_words, style
    )


def longest_sentence_words(sentences: list[dict]) -> int:
    """The words of the longest stored sentence, counted as word_count counts them; 0 for an
    answer without sentences (contract, section 26)."""
    return max((word_count([sentence["text"]]) for sentence in sentences), default=0)


def checked_answer(
    facts: list[str],
    passages: list[Passage],
    target_words: int = TARGET_WORDS,
    max_words: int = MAX_WORDS,
    style: str = DETAILED,
) -> FinishedAnswer:
    """Draft an answer and run its checks; a model failure becomes the endpoint's HTTP error
    (503 model_unavailable with Retry-After, 504 generation_timeout, 502
    generation_invalid_output, 503 validation_unavailable).

    Shared by research answers and clause questions (app/services/clause_questions.py), so that
    both go through the same prompt and the same checks; only the lengths and the style differ.
    `style` chooses the prompt's reading rule and the sentence cap of the checks; a clause
    question passes none and stays Detailed.
    """
    try:
        client = generation_client()
        draft = draft_answer(client, facts, passages, target_words, style)
    except ModelUnavailableError as error:
        raise HTTPException(
            503,
            detail="model_unavailable",
            headers=retry_after_headers(error),
        ) from None
    except ModelTimeoutError:
        raise HTTPException(504, detail="generation_timeout") from None
    except GenerationOutputError:
        raise HTTPException(502, detail="generation_invalid_output") from None

    try:
        return finish_answer(
            draft, passages, client, max_words, STYLE_LIMITS[style].max_sentence_words
        )
    except ModelUnavailableError as error:
        raise HTTPException(
            503,
            detail="validation_unavailable",
            headers=retry_after_headers(error),
        ) from None
    except (ModelTimeoutError, NoVerdictError):
        raise HTTPException(503, detail="validation_unavailable") from None


def store_answer(
    db: Session,
    user_id: str,
    snapshot: RetrievalSnapshot,
    finished: FinishedAnswer,
    style: str = DETAILED,
) -> Answer:
    """Save the finished answer and preserve evidence if none survived."""

    sentences = finished.sentences

    answer = Answer(
        user_id=user_id,
        query_id=snapshot.query_id,
        retrieval_id=snapshot.retrieval_id,
        facts_revision=snapshot.facts_revision,
        status="answered" if sentences else "insufficient_support",
        sentences=[sentence.model_dump() for sentence in sentences],
        word_count=word_count([sentence.text for sentence in sentences]),
        answer_style=style,
        available_sources=(
            [hit.model_dump(mode="json") for hit in snapshot.available_sources]
            if not sentences
            else []
        ),
        validation_report=finished.report.model_dump(),
        validation_version=VALIDATION_VERSION,
    )

    db.add(answer)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return stored_answer(db, user_id, snapshot)

    return answer


def response_for(db: Session, answer: Answer) -> GenerateResponse:
    """Return saved content and the current owned request's urgency."""

    # Read columns directly so repeated reads see the current dismissal.
    urgency_row = db.execute(
        select(
            ResearchQuery.urgency_flags,
            ResearchQuery.urgency_dismissed,
        ).where(
            ResearchQuery.id == answer.query_id,
            ResearchQuery.user_id == answer.user_id,
        )
    ).one_or_none()

    urgency = UrgencyResponse.model_validate(
        {
            "flags": urgency_row[0],
            "dismissed": urgency_row[1],
        }
        if urgency_row is not None
        else {
            "flags": [],
            "dismissed": False,
        }
    )

    return GenerateResponse(
        my_feedback=my_feedback(db, answer.user_id, "answer", answer.id),
        answer_id=answer.id,
        query_id=answer.query_id,
        retrieval_id=answer.retrieval_id,
        facts_revision=answer.facts_revision,
        status=answer.status,
        sentences=answer.sentences,
        word_count=answer.word_count,
        answer_style=answer.answer_style,
        longest_sentence_words=longest_sentence_words(answer.sentences),
        message=(None if answer.status == "answered" else NO_SUPPORT_MESSAGE),
        cannot_answer=(None if answer.status == "answered" else no_supported_answer()),
        available_sources=(
            answer.available_sources
            if answer.status == "insufficient_support"
            else cited_sources(db, answer)
        ),
        validation_version=answer.validation_version,
        validation_report=answer.validation_report,
        advice_check=(
            "not_flagged" if answer.validation_version != "legacy" and answer.sentences else None
        ),
        urgency=urgency,
    )


def cited_sources(db: Session, answer: Answer) -> list[dict]:
    """The stored hits that the answer's sentences cite, so the page can show each cited
    passage without another request (T-134). They are read from the answer's stored search; an
    answer whose search is not stored (the demo fixture) has none, and its markers stay links.
    """
    hits = hits_of_search(db, answer.user_id, answer.retrieval_id)
    cited = {c["source_id"] for sentence in answer.sentences for c in sentence["citations"]}
    return [hit for hit in hits if hit["source_id"] in cited]


def get_answer(
    db: Session,
    user_id: str,
    answer_id: str,
) -> GenerateResponse:
    answer = db.scalar(
        select(Answer).where(
            Answer.id == answer_id,
            Answer.user_id == user_id,
        )
    )

    if answer is None:
        raise HTTPException(404, detail="answer_not_found")

    return response_for(db, answer)

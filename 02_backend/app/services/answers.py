"""POST /research/generate: the answer for a retrieval snapshot, stored and returned.

The flow (03_documents/05 API Contract.md, section 5): find the retrieval snapshot, refuse one
without results, return the answer already stored for it, else draft one with the model
(app/services/generation.py), finish it (uncited sentences dropped, each sentence's support
judged by the model, the 200-word limit, the citations numbered), store it and return it.

What a reader must know:
- A retrieval snapshot is the user's row of app.retrievals, stored by Rachel's
  POST /research/retrieve (app/services/retrieval.py) and looked up by user and id: another
  user's id gets the same 404 retrieval_not_found as an unknown one. Its facts are the confirmed
  facts of its research request; when those facts were confirmed again since the search, the
  request's facts_revision is newer than the snapshot's and the answer is refused with the
  contract's 409 stale_retrieval (Shrey, 2026-10-15), so the user searches again first. The demo
  fixture tests/fixtures/retrieval_security_deposit.json still answers its own id ret_demo_01
  for every signed-in research user (Noah, 2026-10-14). Its source ids are those of the database
  it was copied from, so with_local_ids looks each citation up in the database the request runs
  against before a new answer is written; a stored retrieval's ids are this database's already.
  The fixture and with_local_ids are deleted together in Sprint 2, and the foreign keys of
  app.answers come then too.
- A provider failure is the contract's 503 or 504 and a reply malformed twice its 502, as
  codes app/core/errors.py turns into messages. Nothing the model wrote is logged.
- A failure while the model judges the sentences (T-39: a timeout, the service down, a reply
  that is no verdict) is the contract's 503 validation_unavailable; nothing is stored, so the
  next request tries again.
- The advice-language guard (contract: 503 answer_check_unavailable) is Khue's T-09 to T-11
  and is not applied yet; its place is between finish_answer and the store. When it lands, the
  rows stored before it must go, as migration 0010 did for the support check: a stored answer is
  returned unchanged.
"""

import json
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.client import AiClient, ModelTimeoutError, ModelUnavailableError
from app.ai.purdue_genai import client_from_settings
from app.models.answer import Answer
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.models.statute_chunk import StatuteChunk
from app.schemas.generation import AnswerSentence, GenerateRequest, GenerateResponse
from app.services.generation import (
    GenerationOutputError,
    NoVerdictError,
    Passage,
    draft_answer,
    finish_answer,
    word_count,
)

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/retrieval_security_deposit.json"
# The fixture's retrieval id, answered for every research user until Sprint 2.
DEMO_RETRIEVAL_ID = "ret_demo_01"
# The contract's wording for an answer with no sentence left.
NO_SUPPORT_MESSAGE = "The retrieved sources did not support an answer that could be validated."


class RetrievalSnapshot(BaseModel):
    """What generation needs from a stored retrieval: its ids, the confirmed facts, the hits."""

    retrieval_id: str
    query_id: str
    facts_revision: int
    status: Literal["results_found", "no_relevant_results"]
    facts: list[str]
    passages: list[Passage]


def find_snapshot(db: Session, user_id: str, retrieval_id: str) -> RetrievalSnapshot | None:
    """This user's retrieval snapshot with this id, or None.

    DEMO_RETRIEVAL_ID is the demo fixture, for every user (see the module docstring). Any other
    id is looked up in app.retrievals together with user_id, so another user's retrieval is None
    like an unknown id, and a 404 never tells whether an id exists. A retrieval row holds no
    facts; they are the confirmed facts of the research request it searched for.
    """
    if retrieval_id == DEMO_RETRIEVAL_ID:
        return demo_snapshot()
    retrieval = db.scalar(
        select(Retrieval).where(Retrieval.id == retrieval_id, Retrieval.user_id == user_id)
    )
    if retrieval is None:
        return None
    query = db.get(ResearchQuery, retrieval.query_id)  # always there: query_id is a foreign key
    if query.facts_revision != retrieval.facts_revision:
        raise HTTPException(409, detail="stale_retrieval")  # the facts changed since the search
    return RetrievalSnapshot(
        retrieval_id=retrieval.id,
        query_id=retrieval.query_id,
        facts_revision=retrieval.facts_revision,
        status=retrieval.status,
        facts=[fact["text"] for fact in query.confirmed_facts],
        passages=retrieval.hits,  # a stored hit validates as a Passage unchanged
    )


def demo_snapshot() -> RetrievalSnapshot:
    """The retrieval snapshot of the demo fixture, DEMO_RETRIEVAL_ID."""
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    retrieval = fixture["retrieval"]
    return RetrievalSnapshot(
        retrieval_id=retrieval["retrieval_id"],
        query_id=retrieval["query_id"],
        facts_revision=retrieval["facts_revision"],
        status=retrieval["status"],
        facts=[fact["text"] for fact in fixture["confirmed_facts"]["facts"]],
        passages=retrieval["hits"],
    )


def with_local_ids(db: Session, snapshot: RetrievalSnapshot) -> RetrievalSnapshot:
    """The snapshot with each statute passage's source_id replaced by the id of the row that
    holds the same citation in this database.

    The demo fixture was copied from one laptop's database, and every database assigns its own
    chunk ids (README, "Load the statute corpus from a snapshot"), so on another laptop the
    fixture's ids would open other sections or none. The excerpt the model reads is unchanged;
    only the id behind each citation marker is. A citation this database lacks keeps the
    fixture's id, and a case passage is left alone (the fixture has none). Called only when an
    answer is about to be generated: a stored answer keeps the ids it was written with, and the
    citation column has no index.
    """
    passages = []
    for passage in snapshot.passages:
        local_id = None
        if passage.source_type == "statute":
            # Chunk 0 is where a section starts; min() keeps one id if a citation came in twice.
            local_id = db.scalar(
                select(func.min(StatuteChunk.id)).where(
                    StatuteChunk.citation == passage.citation, StatuteChunk.chunk_index == 0
                )
            )
        if local_id is not None:
            passage = passage.model_copy(update={"source_id": str(local_id)})
        passages.append(passage)
    return snapshot.model_copy(update={"passages": passages})


def generation_client() -> AiClient:
    """The model client .env describes; tests replace this function with a fake."""
    return client_from_settings()


def generate_answer(db: Session, user_id: str, request: GenerateRequest) -> GenerateResponse:
    """The stored answer for this user and retrieval, or a new one, drafted, finished and stored."""
    snapshot = find_snapshot(db, user_id, request.retrieval_id)
    if snapshot is None:
        raise HTTPException(404, detail="retrieval_not_found")
    if snapshot.status == "no_relevant_results":
        raise HTTPException(409, detail="no_retrieval_results")
    answer = stored_answer(db, user_id, snapshot)
    if answer is None:
        # The ids matter only to a new answer, and only the fixture's come from another
        # database. A stored retrieval's ids are this database's already, and with_local_ids
        # would move a hit on a later chunk of a section to the section's first chunk.
        if snapshot.retrieval_id == DEMO_RETRIEVAL_ID:
            snapshot = with_local_ids(db, snapshot)
        answer = store_answer(db, user_id, snapshot, answer_sentences(snapshot))
    return response_for(answer)


def stored_answer(db: Session, user_id: str, snapshot: RetrievalSnapshot) -> Answer | None:
    """The answer this user already has for this retrieval and facts revision, if any."""
    return db.scalar(
        select(Answer).where(
            Answer.user_id == user_id,
            Answer.retrieval_id == snapshot.retrieval_id,
            Answer.facts_revision == snapshot.facts_revision,
        )
    )


def answer_sentences(snapshot: RetrievalSnapshot) -> list[AnswerSentence]:
    """Draft an answer with the model and finish it, the model judging each sentence's support;
    a failure is the contract's error code.
    """
    try:
        # Inside the try: without a key, generation_client() raises ModelUnavailableError too.
        client = generation_client()
        draft = draft_answer(client, snapshot.facts, snapshot.passages)
    except ModelUnavailableError:
        raise HTTPException(503, detail="model_unavailable") from None
    except ModelTimeoutError:
        raise HTTPException(504, detail="generation_timeout") from None
    except GenerationOutputError:
        raise HTTPException(502, detail="generation_invalid_output") from None
    try:
        return finish_answer(draft, snapshot.passages, client)
    except (ModelUnavailableError, ModelTimeoutError, NoVerdictError):
        # The same timeout is 504 from the writer but 503 here: the contract reports a check
        # that could not run as validation_unavailable, never as an unchecked answer.
        raise HTTPException(503, detail="validation_unavailable") from None


def store_answer(
    db: Session, user_id: str, snapshot: RetrievalSnapshot, sentences: list[AnswerSentence]
) -> Answer:
    """Save the finished answer, or return the one a request running at the same time saved."""
    answer = Answer(
        user_id=user_id,
        query_id=snapshot.query_id,
        retrieval_id=snapshot.retrieval_id,
        facts_revision=snapshot.facts_revision,
        status="answered" if sentences else "insufficient_support",
        sentences=[sentence.model_dump() for sentence in sentences],
        word_count=word_count([sentence.text for sentence in sentences]),
    )
    db.add(answer)
    try:
        db.commit()
    except IntegrityError:
        # A second request for the same retrieval (a reload while the model was still writing)
        # stored its answer first and the unique constraint refused this one: use that row.
        db.rollback()
        return stored_answer(db, user_id, snapshot)
    return answer


def response_for(answer: Answer) -> GenerateResponse:
    """The contract's response for a stored answer; message appears only without support."""
    return GenerateResponse(
        answer_id=answer.id,
        query_id=answer.query_id,
        retrieval_id=answer.retrieval_id,
        facts_revision=answer.facts_revision,
        status=answer.status,
        sentences=answer.sentences,
        word_count=answer.word_count,
        message=None if answer.status == "answered" else NO_SUPPORT_MESSAGE,
    )

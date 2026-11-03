"""POST /research/generate and GET /answers/{answer_id}: the answer for a retrieval snapshot,
stored and returned.

The flow (03_documents/05 API Contract.md, sections 5 and 16): find the retrieval snapshot,
refuse one without results, return the answer already stored for it, else draft one with the
model (app/services/generation.py), finish it (finish_answer, whose docstring lists its checks
in order), store it with its validation report and return it. GET /answers/{answer_id} returns
a stored answer again, unchanged (get_answer).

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
  The fixture and with_local_ids stay this sprint, and app.answers gets no foreign keys this
  sprint (Noah, 2026-10-27).
- A provider failure is the contract's 503 or 504 and a reply malformed twice its 502, as
  codes app/core/errors.py turns into messages. Nothing the model wrote is logged.
- A failure while the model judges the sentences (T-39 to T-86: a timeout, the service down, a
  reply that is no verdict, a second-check reply malformed twice) is the contract's 503
  validation_unavailable; nothing is stored, so the next request tries again.
- generate_answer ends its transaction before the model is asked, so a request waiting on the
  model holds none of the connections of the database pool.
- Khue's advice rules (app/services/advice_check.py) are applied per sentence inside
  finish_answer: a sentence that reads as advice is removed and reported as
  advice_check_flagged, and an answer with sentences is returned with advice_check
  "not_flagged". Her middleware (app/core/advice_middleware.py) remains the outer guard over
  both routes, so a stored answer that reads as advice is still held back with a 502.
- Rows stored before T-86 stay (migration 0014 deletes none): a stored answer is returned
  unchanged, and theirs with validation_version "legacy", a null report and null checks, as the
  contract says such an answer must look.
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
from app.schemas.generation import GenerateRequest, GenerateResponse
from app.services.generation import (
    VALIDATION_VERSION,
    FinishedAnswer,
    GenerationOutputError,
    NoVerdictError,
    Passage,
    draft_answer,
    finish_answer,
    word_count,
)
from app.schemas.cannot_answer import (
    NO_SUPPORT_MESSAGE,
    no_supported_answer,
)
from app.schemas.retrieval import RetrievalHit

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/retrieval_security_deposit.json"
# The fixture's retrieval id, answered for every research user this sprint.
DEMO_RETRIEVAL_ID = "ret_demo_01"

class RetrievalSnapshot(BaseModel):
    """Generation inputs and the complete evidence to preserve."""

    retrieval_id: str
    query_id: str
    facts_revision: int
    status: Literal["results_found", "no_relevant_results"]
    facts: list[str]
    passages: list[Passage]
    available_sources: list[RetrievalHit] = Field(
        default_factory=list,
    )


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
        passages=retrieval.hits,
        available_sources=retrieval.hits,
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
        facts=[
            fact["text"]
            for fact in fixture["confirmed_facts"]["facts"]
        ],
        passages=retrieval["hits"],
        available_sources=retrieval["hits"],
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
        # The reads are done: ending the transaction gives the connection back to the pool
        # during the model calls that follow (the draft, then two or more per sentence), which
        # can take a while; store_answer starts a new transaction.
        db.commit()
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


def answer_sentences(snapshot: RetrievalSnapshot) -> FinishedAnswer:
    """Draft an answer with the model and finish it, the model judging each sentence and its
    citations (finish_answer); a failure is the contract's error code.
    """
    try:
        # Inside the try: without a key, generation_client() raises ModelUnavailableError too.
        client = generation_client()
        draft = draft_answer(client, snapshot.facts, snapshot.passages)
    except ModelUnavailableError as error:
        raise HTTPException(
            503, detail="model_unavailable", headers=retry_after_headers(error)
        ) from None
    except ModelTimeoutError:
        raise HTTPException(504, detail="generation_timeout") from None
    except GenerationOutputError:
        raise HTTPException(502, detail="generation_invalid_output") from None
    try:
        return finish_answer(draft, snapshot.passages, client)
    except ModelUnavailableError as error:
        raise HTTPException(
            503, detail="validation_unavailable", headers=retry_after_headers(error)
        ) from None
    except (ModelTimeoutError, NoVerdictError):
        # The same timeout is 504 from the writer but 503 here: the contract reports a check
        # that could not run as validation_unavailable, never as an unchecked answer.
        raise HTTPException(503, detail="validation_unavailable") from None


def store_answer(
    db: Session,
    user_id: str,
    snapshot: RetrievalSnapshot,
    finished: FinishedAnswer,
) -> Answer:
    """Save the finished answer and preserve evidence if none survived."""

    sentences = finished.sentences

    answer = Answer(
        user_id=user_id,
        query_id=snapshot.query_id,
        retrieval_id=snapshot.retrieval_id,
        facts_revision=snapshot.facts_revision,
        status=(
            "answered"
            if sentences
            else "insufficient_support"
        ),
        sentences=[
            sentence.model_dump()
            for sentence in sentences
        ],
        word_count=word_count(
            [sentence.text for sentence in sentences]
        ),
        available_sources=(
            [
                hit.model_dump(mode="json")
                for hit in snapshot.available_sources
            ]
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


def response_for(answer: Answer) -> GenerateResponse:
    """Return saved content without regenerating or rechecking evidence."""

    return GenerateResponse(
        answer_id=answer.id,
        query_id=answer.query_id,
        retrieval_id=answer.retrieval_id,
        facts_revision=answer.facts_revision,
        status=answer.status,
        sentences=answer.sentences,
        word_count=answer.word_count,
        message=(
            None
            if answer.status == "answered"
            else NO_SUPPORT_MESSAGE
        ),
        cannot_answer=(
            None
            if answer.status == "answered"
            else no_supported_answer()
        ),
        available_sources=(
            answer.available_sources
            if answer.status == "insufficient_support"
            else []
        ),
        validation_version=answer.validation_version,
        validation_report=answer.validation_report,
        advice_check=(
            "not_flagged"
            if (
                answer.validation_version != "legacy"
                and answer.sentences
            )
            else None
        ),
    )


def get_answer(db: Session, user_id: str, answer_id: str) -> GenerateResponse:
    """GET /answers/{answer_id}: this user's stored answer, exactly as POST /research/generate
    returned it; nothing is generated or checked again. Another user's id gets the same 404
    answer_not_found as an unknown one, so a 404 never tells whether an id exists.
    """
    answer = db.scalar(select(Answer).where(Answer.id == answer_id, Answer.user_id == user_id))
    if answer is None:
        raise HTTPException(404, detail="answer_not_found")
    return response_for(answer)

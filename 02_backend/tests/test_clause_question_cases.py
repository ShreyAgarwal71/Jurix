"""T-129's cases for clause questions (US-07-E), each through the API: one test per row of the
case table in the Sprint 3 plan (the 150-word cap, every sentence cited, a dropped sentence
counted in the report, the cannot-answer case, the length limits, another user's document and
the list order).

The behaviour is T-127's (app/services/clause_questions.py); its own tests are in
tests/test_clause_questions.py, whose documents, helpers and constants this file imports. The
fixtures below mirror that file's: `session` rolls back every row, `searches` replaces the
corpus search with the demo fixture's hits and records each search, `fake` is the model
(tests/test_generation.py's FakeAiClient) and `client` is signed in as OWNER. Tests named
test_db_* need the Docker database; no test calls a real model or the network.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.clause_question import ClauseQuestion
from app.schemas.generation import ValidationReport
from app.schemas.retrieval import RetrievalHit
from app.services import answers, clause_questions
from tests.test_clause_questions import (
    ASK,
    OWNER,
    QUESTION,
    fixture_hits,
    no_hits,
    paste,
    path,
    stored,
)
from tests.test_generation import (
    GOOD_CLAIMS,
    GOOD_DRAFT,
    GOOD_REPLY,
    GOOD_VERDICTS,
    NOT_SUPPORTED,
    NOTHING_UNSTATED,
    STATES_PART,
    SUPPORTED,
    FakeAiClient,
    counts,
    sentence,
)

# The four fixtures mirror tests/test_clause_questions.py's.


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeAiClient:
    """The model every request asks: GOOD_REPLY, approved by its verdicts and second checks."""
    model = FakeAiClient([GOOD_REPLY, *GOOD_CLAIMS], verdicts=GOOD_VERDICTS)
    monkeypatch.setattr(answers, "generation_client", lambda: model)
    return model


@pytest.fixture
def searches(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Replaces the search with the fixture's hits; returns the (text, jurisdiction) of each
    search. A test sets clause_questions.find_hits again for other hits.
    """
    calls: list[tuple[str, str]] = []

    def find_hits(db: Session, text: str, jurisdiction: str) -> list[RetrievalHit]:
        calls.append((text, jurisdiction))
        return fixture_hits()

    monkeypatch.setattr(clause_questions, "find_hits", find_hits)
    return calls


@pytest.fixture
def client(session: Session, fake: FakeAiClient, searches: list) -> Iterator[TestClient]:
    """A client signed in as OWNER whose requests read and write through `session`."""

    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: OWNER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


# The report's message for a sentence cut by the clause question's cap.
CAP_MESSAGE = "The answer reached its 150-word limit before this sentence."


def draft_reply(items: list[tuple[str, list[str]]]) -> str:
    """The model's reply for a draft of (sentence, source ids) pairs."""
    return json.dumps({"sentences": [{"sentence": text, "source_ids": ids} for text, ids in items]})


# --- Row 1: the 150-word cap ---------------------------------------------------------------------


def test_db_the_150_word_cap_cuts_whole_sentences_from_the_end(client, session, fake):
    # 100 + 50 + 2 = 152 words, each sentence citing one hit and approved by the judge: the
    # first two are exactly the cap, so only the last one goes. (A one-word sentence(3, 1)
    # would end in a space, which the reply's reader strips.)
    texts = [sentence(1, 100), sentence(2, 50), sentence(3, 2)]
    fake.replies = [draft_reply([(text, ["1637"]) for text in texts]), *[NOTHING_UNSTATED] * 3]
    fake.verdicts = [SUPPORTED] * 3
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "answered"
    assert [item["text"] for item in body["sentences"]] == texts[:2]
    assert body["word_count"] == 150
    report = ValidationReport.model_validate(body["validation_report"])
    assert counts(report) == (3, 2, 1, 0)
    [cut] = report.removed_sentences
    assert (cut.sentence_id, cut.text) == ("sent_3", texts[2])
    assert [(reason.code, reason.message) for reason in cut.reasons] == [
        ("word_limit_exceeded", CAP_MESSAGE)
    ]
    [row] = stored(session, document_id)
    assert (row.status, row.word_count) == ("answered", 150)


def test_db_a_single_sentence_of_151_words_leaves_no_answer(client, session, fake):
    text = sentence(1, 151)
    fake.replies = [draft_reply([(text, ["1637"])]), NOTHING_UNSTATED]
    fake.verdicts = [SUPPORTED]
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["sentences"], body["word_count"]) == ("no_answer", [], 0)
    assert body["cannot_answer"]["code"] == "no_supported_answer"
    report = ValidationReport.model_validate(body["validation_report"])
    assert counts(report) == (1, 0, 1, 0)
    [cut] = report.removed_sentences
    assert [(reason.code, reason.message) for reason in cut.reasons] == [
        ("word_limit_exceeded", CAP_MESSAGE)
    ]
    [row] = stored(session, document_id)
    assert (row.status, row.word_count, row.sentences) == ("no_answer", 0, [])


# --- Row 2: every sentence cited -----------------------------------------------------------------


def test_db_every_kept_sentence_cites_only_sources_among_the_hits(client, session, fake):
    # GOOD_DRAFT's first sentence also cites "9999", which is no hit: that citation is dropped
    # and the sentence kept on its real one.
    items = [
        (GOOD_DRAFT[0].sentence, ["1637", "9999"]),
        (GOOD_DRAFT[1].sentence, list(GOOD_DRAFT[1].source_ids)),
    ]
    fake.replies = [draft_reply(items), *GOOD_CLAIMS]
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    hit_ids = {hit.source_id for hit in fixture_hits()}
    cited = [[c["source_id"] for c in item["citations"]] for item in body["sentences"]]
    assert cited == [["1637"], ["1640", "1641", "1637"]]
    for item in body["sentences"]:
        assert item["citations"] != []
        assert {citation["source_id"] for citation in item["citations"]} <= hit_ids
        assert all(citation["validated"] is True for citation in item["citations"])
    report = ValidationReport.model_validate(body["validation_report"])
    assert [(c.sentence_id, c.source_id, c.code) for c in report.removed_citations] == [
        ("sent_1", "9999", "source_not_in_results")
    ]
    [row] = stored(session, document_id)
    assert row.sentences == body["sentences"]


# --- Row 3: a dropped sentence counted in the report ---------------------------------------------


def test_db_a_sentence_without_a_source_id_is_removed_and_counted(client, session, fake):
    items = [
        (GOOD_DRAFT[0].sentence, list(GOOD_DRAFT[0].source_ids)),
        ("A landlord keeps records of every deposit.", []),
        (GOOD_DRAFT[1].sentence, list(GOOD_DRAFT[1].source_ids)),
    ]
    fake.replies = [draft_reply(items), *GOOD_CLAIMS]
    fake.verdicts = list(GOOD_VERDICTS)
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    assert [item["sentence_id"] for item in body["sentences"]] == ["sent_1", "sent_3"]
    report = ValidationReport.model_validate(body["validation_report"])
    assert counts(report) == (3, 2, 1, 0)
    assert report.kept_sentence_count + report.removed_sentence_count == len(items)
    [removed] = report.removed_sentences
    assert (removed.sentence_id, removed.text) == (
        "sent_2",
        "A landlord keeps records of every deposit.",
    )
    assert [reason.code for reason in removed.reasons] == ["no_citation"]
    [row] = stored(session, document_id)
    assert row.validation_report == body["validation_report"]


# --- Row 4: the cannot-answer case stores no partial answer --------------------------------------


@pytest.mark.parametrize(
    ("jurisdiction", "message"),
    [
        ("US-IN", "Jurix cannot answer this from Indiana and federal law"),
        ("US-FED", "Jurix cannot answer this from federal law alone"),
    ],
)
def test_db_every_sentence_removed_by_the_checks_stores_no_partial_answer(
    client,
    session,
    fake,
    jurisdiction,
    message,
):
    # The judge rejects sentence 1, and sentence 2 after approving its three citations.
    fake.replies = [GOOD_REPLY]
    fake.verdicts = [NOT_SUPPORTED, STATES_PART, STATES_PART, STATES_PART, NOT_SUPPORTED]
    document_id, clauses = paste(session)

    response = client.post(
        path(document_id, clauses[0].id),
        json={"question": QUESTION, "jurisdiction": jurisdiction},
    )

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["sentences"], body["word_count"]) == ("no_answer", [], 0)
    assert body["advice_check"] is None
    assert body["cannot_answer"]["code"] == "no_supported_answer"
    assert body["cannot_answer"]["message"] == message
    report = ValidationReport.model_validate(body["validation_report"])
    assert counts(report) == (2, 0, 2, 0)
    assert [r.reasons[0].code for r in report.removed_sentences] == [
        "support_check_failed",
        "support_check_failed",
    ]
    [row] = stored(session, document_id)
    assert (row.status, row.sentences, row.word_count) == ("no_answer", [], 0)


# --- Row 5: the length limits refused ------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "code", "field"),
    [
        ({"question": "abcd", "jurisdiction": "US-IN"}, "validation_error", "body.question"),
        ({"question": "a" * 501, "jurisdiction": "US-IN"}, "validation_error", "body.question"),
        ({"question": "      ", "jurisdiction": "US-IN"}, "validation_error", "body.question"),
        # Five characters, so only the NUL character is wrong: Postgres cannot store or search it.
        ({"question": "abcd\x00", "jurisdiction": "US-IN"}, "validation_error", "body.question"),
        ({**ASK, "urgent": True}, "validation_error", "body.urgent"),
        (
            {"question": QUESTION, "jurisdiction": "US-CA"},
            "unsupported_jurisdiction",
            "body.jurisdiction",
        ),
    ],
    ids=[
        "4_characters",
        "501_characters",
        "blank",
        "nul_character",
        "unknown_field",
        "unknown_jurisdiction",
    ],
)
def test_db_a_question_outside_the_limits_is_422_before_any_search(
    client,
    session,
    fake,
    searches,
    body,
    code,
    field,
):
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=body)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"] == (
        "The selected jurisdiction is not supported. Choose Indiana + federal law or Federal law only."
        if code == "unsupported_jurisdiction"
        else "The submitted fields are invalid. Check them and submit again."
    )
    assert [detail["field"] for detail in error["details"]] == [field]
    assert (searches, fake.prompts) == ([], [])
    assert stored(session, document_id) == []


@pytest.mark.parametrize("length", [5, 500])
def test_db_a_question_of_5_or_500_characters_is_accepted(
    client,
    session,
    monkeypatch,
    length,
):
    no_hits(monkeypatch)
    document_id, clauses = paste(session)
    question = "q" * length

    response = client.post(
        path(document_id, clauses[0].id), json={"question": question, "jurisdiction": "US-IN"}
    )

    assert response.status_code == 201
    [row] = stored(session, document_id)
    assert row.question == question


# --- Row 6: another user's document is 404 -------------------------------------------------------


def test_db_another_users_document_is_404_on_the_post_and_the_get(
    client,
    session,
    fake,
    searches,
):
    document_id, clauses = paste(session, user_id="another-owner")

    posted = client.post(path(document_id, clauses[0].id), json=ASK)
    listed = client.get(f"/documents/{document_id}/questions")

    for response in (posted, listed):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"
        assert (
            response.json()["error"]["message"]
            == "Document not found. Return to your documents list."
        )
    assert (searches, fake.prompts) == ([], [])
    assert stored(session, document_id) == []


# --- Row 7: the list order -----------------------------------------------------------------------


def test_db_the_list_is_newest_first_and_holds_only_this_documents_questions(
    client,
    session: Session,
    monkeypatch,
):
    no_hits(monkeypatch)  # every question is stored as no_answer, with no model call
    document_id, clauses = paste(session)
    other_id, other_clauses = paste(session)
    asked = {}
    for text in ("Question one?", "Question two?", "Question three?"):
        body = {"question": text, "jurisdiction": "US-IN"}
        asked[text] = client.post(path(document_id, clauses[0].id), json=body).json()
    other = client.post(path(other_id, other_clauses[0].id), json=ASK).json()
    # One transaction gives every row the same now(): set distinct times, out of asking order,
    # and the newest of all on the other document's question.
    start = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
    hours = {"Question one?": 2, "Question two?": 0, "Question three?": 1}
    for text, offset in hours.items():
        row = session.get(ClauseQuestion, asked[text]["question_id"])
        row.created_at = start + timedelta(hours=offset)
    session.get(ClauseQuestion, other["question_id"]).created_at = start + timedelta(hours=3)
    session.flush()

    response = client.get(f"/documents/{document_id}/questions")

    assert response.status_code == 200
    questions = response.json()["questions"]
    assert [item["question"] for item in questions] == [
        "Question one?",
        "Question three?",
        "Question two?",
    ]
    assert [item["created_at"] for item in questions] == [
        "2026-11-11T14:00:00Z",
        "2026-11-11T13:00:00Z",
        "2026-11-11T12:00:00Z",
    ]
    assert {item["document_id"] for item in questions} == {document_id}
    assert other["question_id"] not in {item["question_id"] for item in questions}

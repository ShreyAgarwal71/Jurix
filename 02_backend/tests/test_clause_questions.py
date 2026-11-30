"""Specification of clause questions (US-07-E, T-127):
POST /documents/{document_id}/clauses/{clause_id}/questions and
GET /documents/{document_id}/questions (app/routers/clause_questions.py,
app/services/clause_questions.py).

Tests named test_db_* need the Docker database running and migrated (app.clause_questions).
Each one runs inside a transaction that is rolled back at the end, and the endpoint reads and
writes through the same session, so the dev database is left as it was. No test searches the
corpus or calls a real model: find_hits is replaced with the hits of
fixtures/retrieval_security_deposit.json, and the model is tests/test_generation.py's
FakeAiClient, put in place through answers.generation_client as tests/test_answers.py does.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.clause import Clause
from app.models.clause_question import ClauseQuestion
from app.models.documents import Document
from app.models.user import User
from app.schemas.documents import PasteDocumentRequest
from app.schemas.generation import ValidationReport
from app.schemas.retrieval import RetrievalHit
from app.services import answers, clause_questions
from app.services.clause_questions import (
    CLAUSE_EXCERPT_CHARACTERS,
    CUT_MARK,
    clause_excerpt,
    clause_fact,
    search_text,
)
from app.services.documents import create_pasted_document
from app.services.generation import Passage, build_prompt, facts_block
from tests.test_answers import FINISHED
from tests.test_generation import (
    GOOD_CLAIMS,
    GOOD_REPLY,
    GOOD_VERDICTS,
    FakeAiClient,
    counts,
    load_fixture,
)

# The research user every request comes from.
OWNER = "test-clause-question-owner"
# A pasted lease of two sections, each one clause for Shrey's splitter.
LEASE = (
    "1. Security Deposit\nThe tenant pays a security deposit of $500. The landlord returns it "
    "when the lease ends.\n\n"
    "2. Rent\nThe tenant pays rent of $900 on the first day of each month.\n\n"
)
QUESTION = "When does the landlord have to give my deposit back?"
# A question asked in Indiana and federal law, the body most tests post.
ASK = {"question": QUESTION, "jurisdiction": "US-IN"}
EMPTY_DRAFT = '{"sentences": []}'


def fixture_hits() -> list[RetrievalHit]:
    """The five hits of the demo retrieval, the sources GOOD_REPLY cites."""
    return [RetrievalHit.model_validate(hit) for hit in load_fixture()["retrieval"]["hits"]]


def paste(session: Session, user_id: str = OWNER) -> tuple[str, list[Clause]]:
    """A new pasted lease of `user_id`'s: its id and its clauses in order."""
    document = create_pasted_document(session, user_id, PasteDocumentRequest(text=LEASE))
    clauses = session.scalars(
        select(Clause).where(Clause.document_id == document.id).order_by(Clause.position)
    )
    return document.id, list(clauses)


def path(document_id: str, clause_id: str) -> str:
    return f"/documents/{document_id}/clauses/{clause_id}/questions"


def stored(session: Session, document_id: str) -> list[ClauseQuestion]:
    """The document's stored questions, as the test's session sees them."""
    return list(
        session.scalars(select(ClauseQuestion).where(ClauseQuestion.document_id == document_id))
    )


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


def no_hits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Makes every search find nothing, as when no source passes the relevance gate."""
    monkeypatch.setattr(clause_questions, "find_hits", lambda db, text, jurisdiction: [])


# --- The texts the search and the model read -----------------------------------------------------


def test_clause_excerpt_keeps_a_clause_of_6000_characters_whole():
    text = "a" * CLAUSE_EXCERPT_CHARACTERS

    assert CLAUSE_EXCERPT_CHARACTERS == 6_000
    assert clause_excerpt(text) == text


def test_clause_excerpt_cuts_a_longer_clause_and_marks_the_cut():
    text = "a" * CLAUSE_EXCERPT_CHARACTERS + "b"

    assert clause_excerpt(text) == "a" * CLAUSE_EXCERPT_CHARACTERS + " …"
    assert CUT_MARK == " …"


def test_clause_fact_is_wording_a_of_the_probe():
    assert clause_fact("The tenant pays $500.", "Is that legal?") == (
        'A contract clause says: "The tenant pays $500." '
        "The reader's question about this clause: Is that legal?"
    )


def test_clause_fact_reads_only_the_excerpt_of_a_long_clause():
    text = "a" * CLAUSE_EXCERPT_CHARACTERS + "b"

    assert clause_fact(text, "Why?") == (
        f'A contract clause says: "{clause_excerpt(text)}" '
        "The reader's question about this clause: Why?"
    )


def test_search_text_puts_the_question_before_the_excerpt():
    text = "a" * CLAUSE_EXCERPT_CHARACTERS + "b"

    assert search_text("The tenant pays $500.", "Is that legal?") == (
        "Is that legal?\nThe tenant pays $500."
    )
    assert search_text(text, "Why?") == "Why?\n" + clause_excerpt(text)


# --- Asking a question ---------------------------------------------------------------------------


def test_db_the_search_reads_the_search_text_in_the_requests_scope(client, session, searches):
    document_id, clauses = paste(session)

    client.post(
        path(document_id, clauses[0].id), json={"question": QUESTION, "jurisdiction": "US-FED"}
    )

    assert searches == [(search_text(clauses[0].text, QUESTION), "US-FED")]


def test_db_an_answered_question_is_stored_and_returned(client, session, fake):
    document_id, clauses = paste(session)
    clause = clauses[0]

    response = client.post(path(document_id, clause.id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "my_feedback",
        "answer_id",
        "question_id",
        "document_id",
        "clause_id",
        "question",
        "jurisdiction",
        "status",
        "sentences",
        "word_count",
        "validation_version",
        "validation_report",
        "advice_check",
        "cannot_answer",
        "available_sources",
        "created_at",
        "disclaimer",
        "case_treatment_notice",
    }
    assert (body["document_id"], body["clause_id"]) == (document_id, clause.id)
    assert (body["question"], body["jurisdiction"]) == (QUESTION, "US-IN")
    assert body["status"] == "answered"
    assert body["sentences"] == FINISHED
    assert body["word_count"] == 62
    assert body["validation_version"] == "two_check_v1"
    assert counts(ValidationReport.model_validate(body["validation_report"])) == (2, 2, 0, 0)
    assert body["advice_check"] == "not_flagged"
    assert body["cannot_answer"] is None
    expected_sources = [hit.model_dump(mode="json") for hit in fixture_hits()]
    assert body["available_sources"] == expected_sources
    assert body["created_at"].endswith("Z")
    assert body["disclaimer"] == "Research, not legal advice."
    assert body["case_treatment_notice"] == (
        "Jurix does not verify whether a cited case has been overruled or superseded."
    )
    [row] = stored(session, document_id)
    assert row.id == body["question_id"]
    assert (row.user_id, row.clause_id, row.question) == (OWNER, clause.id, QUESTION)
    assert (row.status, row.word_count, row.sentences) == ("answered", 62, FINISHED)
    assert row.validation_report == body["validation_report"]
    assert row.available_sources == expected_sources
    # The model got the clause and the question as its one fact, asked for 120 words.
    draft_prompt = fake.prompts[0]
    assert facts_block([clause_fact(clause.text, QUESTION)]) in draft_prompt
    assert "Write at most 120 words in total." in draft_prompt


def test_db_asking_the_same_question_again_stores_a_new_row(client, session, fake):
    document_id, clauses = paste(session)
    fake.replies += [GOOD_REPLY, *GOOD_CLAIMS]
    fake.verdicts += GOOD_VERDICTS
    body = {"question": QUESTION, "jurisdiction": "US-IN"}

    first = client.post(path(document_id, clauses[0].id), json=body).json()
    second = client.post(path(document_id, clauses[0].id), json=body).json()

    assert first["question_id"] != second["question_id"]
    assert len(stored(session, document_id)) == 2


def test_db_no_hit_is_no_answer_without_a_model_call(client, session, fake, monkeypatch):
    no_hits(monkeypatch)
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["sentences"], body["word_count"]) == ("no_answer", [], 0)
    assert body["cannot_answer"]["code"] == "no_relevant_sources"
    assert body["validation_report"] is None
    assert body["advice_check"] is None
    assert body["available_sources"] == []
    assert fake.prompts == []
    [row] = stored(session, document_id)
    assert (row.status, row.validation_report, row.available_sources) == ("no_answer", None, [])


def test_db_an_empty_draft_is_no_answer_with_its_report(client, session, fake):
    # Criterion 43's demo case: sources found, but the model wrote nothing from them.
    fake.replies = [EMPTY_DRAFT]
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["sentences"], body["word_count"]) == ("no_answer", [], 0)
    assert body["cannot_answer"]["code"] == "no_supported_answer"
    assert counts(ValidationReport.model_validate(body["validation_report"])) == (0, 0, 0, 0)
    assert len(fake.prompts) == 1
    [row] = stored(session, document_id)
    assert row.status == "no_answer"
    assert row.validation_report == body["validation_report"]
    assert len(row.available_sources) == len(fixture_hits())


@pytest.mark.parametrize(
    ("jurisdiction", "message", "actions", "suggested"),
    [
        ("US-FED", "Jurix cannot answer this from federal law alone", ["broaden_scope"], "US-IN"),
        ("US-IN", "Jurix cannot answer this from Indiana and federal law", [], None),
    ],
)
def test_db_only_the_federal_scope_offers_to_broaden(
    client, session, fake, jurisdiction, message, actions, suggested
):
    fake.replies = [EMPTY_DRAFT]
    document_id, clauses = paste(session)

    response = client.post(
        path(document_id, clauses[0].id), json={"question": QUESTION, "jurisdiction": jurisdiction}
    )

    cannot_answer = response.json()["cannot_answer"]
    assert cannot_answer["message"] == message
    assert cannot_answer["actions"] == actions
    assert cannot_answer["suggested_jurisdiction"] == suggested


@pytest.mark.parametrize(
    ("replies", "verdicts", "status", "code"),
    [
        ([ModelUnavailableError("down")], [], 503, "model_unavailable"),
        ([ModelTimeoutError("slow")], [], 504, "generation_timeout"),
        (["no", "still no"], [], 502, "generation_invalid_output"),
        ([GOOD_REPLY], [ModelTimeoutError("slow")], 503, "validation_unavailable"),
    ],
)
def test_db_a_model_failure_stores_nothing(client, session, fake, replies, verdicts, status, code):
    fake.replies, fake.verdicts = list(replies), list(verdicts)
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "Retry-After" not in response.headers
    assert stored(session, document_id) == []


@pytest.mark.parametrize(
    ("at", "code"), [("the draft", "model_unavailable"), ("the judge", "validation_unavailable")]
)
def test_db_a_refusal_for_the_pace_carries_retry_after(client, session, fake, at, code):
    refusal = ModelUnavailableError("the shared model budget is used up", retry_after=60.5)
    if at == "the draft":
        fake.replies = [refusal]
    else:
        fake.verdicts = [refusal]
    document_id, clauses = paste(session)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == code
    assert response.headers["Retry-After"] == "61"
    assert stored(session, document_id) == []


class DeletingModel(FakeAiClient):
    """A model that deletes the document while it writes its draft, as a user could in
    another tab while the answer is made.
    """

    def __init__(self, session: Session, document_id: str) -> None:
        super().__init__([EMPTY_DRAFT])
        self.session, self.document_id = session, document_id

    def generate(self, prompt: str) -> str:
        self.session.execute(delete(Document).where(Document.id == self.document_id))
        self.session.commit()
        return super().generate(prompt)


def test_db_a_document_deleted_while_the_model_works_is_404(client, session, monkeypatch):
    document_id, clauses = paste(session)
    model = DeletingModel(session, document_id)
    monkeypatch.setattr(answers, "generation_client", lambda: model)

    response = client.post(path(document_id, clauses[0].id), json=ASK)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "document_not_found"
    assert len(model.prompts) == 1
    assert stored(session, document_id) == []


def test_db_deleting_a_document_deletes_its_questions(client, session):
    document_id, clauses = paste(session)
    client.post(path(document_id, clauses[0].id), json=ASK)
    assert len(stored(session, document_id)) == 1

    session.execute(delete(Document).where(Document.id == document_id))
    session.flush()

    assert stored(session, document_id) == []


def test_db_a_clause_that_is_not_the_documents_is_404(client, session, fake, searches):
    document_id, _ = paste(session)
    _, other_clauses = paste(session)

    for clause_id in ("clause-unknown", other_clauses[0].id):
        response = client.post(path(document_id, clause_id), json=ASK)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "clause_not_found"
        assert response.json()["error"]["message"] == (
            "Clause or question not found. Reopen the document."
        )
    # Refused before any search or model call.
    assert (searches, fake.prompts) == ([], [])
    assert stored(session, document_id) == []


def test_db_the_list_returns_the_questions_as_the_post_did(client, session):
    document_id, clauses = paste(session)
    posted = client.post(path(document_id, clauses[0].id), json=ASK).json()

    response = client.get(f"/documents/{document_id}/questions")

    assert response.status_code == 200
    body = response.json()
    assert body["questions"] == [posted]
    assert body["disclaimer"] == "Research, not legal advice."


def test_a_question_without_a_token_is_401_before_a_session():
    def forbidden_db():
        pytest.fail("Unauthenticated requests must not open a database session")

    app.dependency_overrides[get_db] = forbidden_db
    try:
        with TestClient(app) as client:
            responses = [
                client.post(path("document-any", "clause-any"), json=ASK),
                client.get("/documents/document-any/questions"),
            ]
    finally:
        app.dependency_overrides.pop(get_db, None)

    for response in responses:
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "authentication_required"


def test_db_a_clause_question_stays_detailed_when_its_owner_saved_simple(client, session, fake):
    # The answer style is a setting of research answers (T-141): checked_answer is called
    # without a style here, so a Simple owner still gets the clause question's own prompt.
    session.add(
        User(
            clerk_user_id=OWNER,
            email="clause-question-owner@example.com",
            role="user",
            answer_style="simple",
        )
    )
    session.flush()
    document_id, clauses = paste(session)
    clause = clauses[0]
    passages = [Passage.model_validate(hit.model_dump()) for hit in fixture_hits()]

    response = client.post(path(document_id, clause.id), json=ASK)

    assert response.status_code == 201
    assert fake.prompts[0] == build_prompt([clause_fact(clause.text, QUESTION)], passages, 120)
    body = response.json()
    assert "answer_style" not in body
    assert "longest_sentence_words" not in body

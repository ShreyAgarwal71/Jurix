"""Specification of POST /research/generate (app/routers/research.py, app/services/answers.py)
and GET /answers/{answer_id} (app/routers/answers.py).

Tests named test_db_* need the Docker database running and migrated (app.answers, app.retrievals).
Each one runs inside a transaction that is rolled back at the end, and the endpoint reads and
writes through the same session, so it sees the test's rows and the dev database is left as it
was. The other tests never touch the database. No test calls a real model: the model is always
FakeAiClient from tests/test_generation.py, or ApprovingJudge. To run only the tests without the
database:
    uv run pytest tests/test_answers.py -k "not test_db_"
"""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models import ResearchQuery, Retrieval, StatuteChunk
from app.models.answer import Answer
from app.schemas.generation import ValidationReport
from app.schemas.retrieval import RetrievalHit
from app.services import answers
from app.services.answers import RetrievalSnapshot
from app.services.generation import NOT_SUPPORTED, STATES_PART, SUPPORTED, finish_answer, word_count
from tests.retrieval.helpers import add_run
from tests.test_generation import (
    GOOD_CLAIMS,
    GOOD_DRAFT,
    GOOD_REPLY,
    GOOD_VERDICTS,
    ApprovingJudge,
    FakeAiClient,
    counts,
    load_fixture,
)

PATH = "/research/generate"
# The demo fixture's retrieval, which find_snapshot serves to every research user until
# Sprint 2. Retrievals stored in app.retrievals have their own tests (add_retrieval below).
REQUEST = {"retrieval_id": "ret_demo_01"}
# The research user every request comes from, unless a test signs in someone else.
OWNER = "test-answer-owner"
# What finish_answer makes of GOOD_DRAFT on the fixture, as the response and the stored row hold
# it: citations are numbered in order of first appearance, so 1637 is 1 in both sentences, and
# each passed both checks (T-86).
FINISHED = [
    {
        "sentence_id": "sent_1",
        "text": "A landlord must return a security deposit, minus any deductions listed in a "
        "written notice, within 45 days after the rental agreement ends and the tenant gives "
        "back the unit.",
        "citations": [
            {
                "citation_number": 1,
                "source_id": "1637",
                "validated": True,
                "support_check": "passed",
                "independent_check": "passed",
                "citation": "Ind. Code § 32-31-3-12",
                "title": "Return of deposits; deductions; liability",
            }
        ],
    },
    {
        "sentence_id": "sent_2",
        "text": "A landlord who has the tenant's mailing address in writing but mails no "
        "itemized list of damages within 45 days after the tenant moves out must return the "
        "full deposit right away.",
        "citations": [
            {
                "citation_number": 2,
                "source_id": "1640",
                "validated": True,
                "support_check": "passed",
                "independent_check": "passed",
                "citation": "Ind. Code § 32-31-3-14",
                "title": "Notice of damages; refund of remaining deposits",
            },
            {
                "citation_number": 3,
                "source_id": "1641",
                "validated": True,
                "support_check": "passed",
                "independent_check": "passed",
                "citation": "Ind. Code § 32-31-3-15",
                "title": "Remittance of full deposit",
            },
            {
                "citation_number": 1,
                "source_id": "1637",
                "validated": True,
                "support_check": "passed",
                "independent_check": "passed",
                "citation": "Ind. Code § 32-31-3-12",
                "title": "Return of deposits; deductions; liability",
            },
        ],
    },
]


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
    """The model every request asks, with one good reply (GOOD_REPLY), the verdicts that approve
    it (GOOD_VERDICTS) and the second-check replies that pass its two sentences (GOOD_CLAIMS,
    tests/test_generation.py). A test that needs other replies or verdicts sets fake.replies and
    fake.verdicts; fake.prompts and fake.judged record each call.
    """
    model = FakeAiClient([GOOD_REPLY, *GOOD_CLAIMS], verdicts=GOOD_VERDICTS)
    monkeypatch.setattr(answers, "generation_client", lambda: model)
    return model


@pytest.fixture
def client(
    session: Session, fake: FakeAiClient, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """A client signed in as OWNER, with the fake model, whose requests read and write through
    `session`.
    """

    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: OWNER
    # The ids stay the fixture's, which FINISHED names; with_local_ids has its own tests below.
    monkeypatch.setattr(answers, "with_local_ids", lambda db, snapshot: snapshot)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


@pytest.fixture
def client_without_db(fake: FakeAiClient) -> Iterator[TestClient]:
    """A client signed in as OWNER, with the fake model, for requests that must end before they
    ask for a session: get_db gives None and opens no connection, so these tests run without
    the database.
    """
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[require_research_user] = lambda: OWNER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


def stored(session: Session, user_id: str = OWNER) -> list[Answer]:
    """The rows of app.answers that belong to `user_id`, as the test's session sees them."""
    return list(session.scalars(select(Answer).where(Answer.user_id == user_id)))


def test_db_generate_stores_and_returns_the_finished_answer(client, session):
    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    body = response.json()
    # Exactly the contract's keys: in particular no user_id.
    assert set(body) == {
        "my_feedback",
        "answer_id",
        "query_id",
        "retrieval_id",
        "facts_revision",
        "status",
        "sentences",
        "word_count",
        "answer_style",
        "longest_sentence_words",
        "message",
        "cannot_answer",
        "available_sources",
        "validation_version",
        "validation_report",
        "advice_check",
        "urgency",
        "disclaimer",
        "case_treatment_notice",
    }
    assert body["status"] == "answered"
    assert body["urgency"] == {"flags": [], "dismissed": False}
    assert body["sentences"] == FINISHED
    assert body["word_count"] == 62
    assert body["message"] is None
    assert body["query_id"] == "qry_demo_01"
    assert body["facts_revision"] == 1
    assert body["disclaimer"] == "Research, not legal advice."
    assert body["case_treatment_notice"] == (
        "Jurix does not verify whether a cited case has been overruled or superseded."
    )
    row = session.get(Answer, body["answer_id"])
    assert row is not None
    assert row.user_id == OWNER
    assert row.sentences == FINISHED
    assert row.status == "answered"
    assert row.word_count == 62


def test_db_a_repeat_request_returns_the_stored_answer_without_the_model(client, session, fake):
    first = client.post(PATH, json=REQUEST)
    second = client.post(PATH, json=REQUEST)

    assert second.json() == first.json()
    assert len(fake.prompts) == 3  # the draft and the second check of its two sentences, once
    assert len(stored(session)) == 1


def test_db_each_user_gets_their_own_answer(client, session, fake):
    first = client.post(PATH, json=REQUEST)
    app.dependency_overrides[require_research_user] = lambda: "another-owner"
    fake.replies += [GOOD_REPLY, *GOOD_CLAIMS]
    fake.verdicts += GOOD_VERDICTS
    second = client.post(PATH, json=REQUEST)

    assert second.json()["answer_id"] != first.json()["answer_id"]
    assert len(stored(session, "another-owner")) == 1
    assert len(stored(session)) == 1


def test_db_an_answer_with_no_cited_sentence_is_insufficient_support(client, session, fake):
    fake.replies = ['{"sentences": [{"sentence": "Deposits are regulated.", "source_ids": []}]}']

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "insufficient_support"
    assert body["sentences"] == []
    assert body["word_count"] == 0
    assert body["message"] == (
        "The retrieved sources did not support an answer that could be validated."
    )
    [row] = stored(session)
    assert row.status == "insufficient_support"
    # Finished by the two-check pipeline (T-86): its report, and no advice_check, as no
    # sentence is published.
    assert body["validation_version"] == "two_check_v1"
    assert counts(ValidationReport.model_validate(body["validation_report"])) == (1, 0, 1, 0)
    assert body["advice_check"] is None


def test_db_a_new_answer_is_stored_with_its_validation_report(client, session):
    body = client.post(PATH, json=REQUEST).json()

    row = session.get(Answer, body["answer_id"])
    assert row.validation_version == "two_check_v1"
    report = ValidationReport.model_validate(row.validation_report)
    assert counts(report) == (2, 2, 0, 0)
    assert (report.removed_sentences, report.removed_citations) == ([], [])
    # The response carries the stored report, and the advice rules passed every sentence.
    assert body["validation_version"] == "two_check_v1"
    assert body["validation_report"] == row.validation_report
    assert body["advice_check"] == "not_flagged"


# A citation as the rows stored before T-86 hold it: no support_check or independent_check.
LEGACY_CITATION = {
    "citation_number": 1,
    "source_id": "1637",
    "validated": True,
    "citation": "Ind. Code § 32-31-3-12",
    "title": "Return of deposits; deductions; liability",
}


def add_legacy_answer(session: Session, text: str, user_id: str = OWNER) -> Answer:
    """Store a one-sentence answer to the demo retrieval as a row stored before T-86 is: no
    report, no checks on its citation, and the validation_version "legacy" that the database
    gives a row that sets none (migration 0014).
    """
    snapshot = answers.demo_snapshot()
    row = Answer(
        user_id=user_id,
        query_id=snapshot.query_id,
        retrieval_id=snapshot.retrieval_id,
        facts_revision=snapshot.facts_revision,
        status="answered",
        sentences=[{"sentence_id": "sent_1", "text": text, "citations": [LEGACY_CITATION]}],
        word_count=word_count([text]),
    )
    session.add(row)
    session.flush()
    return row


def test_db_a_legacy_answer_is_returned_without_a_report_or_checks(client, session, fake):
    add_legacy_answer(session, FINISHED[0]["text"])

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    body = response.json()
    # Returned as stored, never labelled as checked twice (contract, section 16).
    assert body["validation_version"] == "legacy"
    assert body["validation_report"] is None
    assert body["advice_check"] is None
    [citation] = body["sentences"][0]["citations"]
    assert (citation["support_check"], citation["independent_check"]) == (None, None)
    assert citation["validated"] is True
    assert fake.prompts == []


@pytest.mark.parametrize(
    ("replies", "status", "code"),
    [
        ([ModelTimeoutError("slow")], 504, "generation_timeout"),
        ([ModelUnavailableError("down")], 503, "model_unavailable"),
        (["no", "still no"], 502, "generation_invalid_output"),
    ],
)
def test_db_a_provider_failure_stores_nothing(client, session, fake, replies, status, code):
    fake.replies = list(replies)  # a copy: the fake model takes replies off its list

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["retryable"] is True
    assert stored(session) == []


def test_db_a_sentence_the_judge_rejects_is_left_out_of_the_stored_answer(client, session, fake):
    # The verdicts that approve GOOD_REPLY, but with the second sentence rejected at the end.
    fake.verdicts = GOOD_VERDICTS[:-1] + [NOT_SUPPORTED]

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["sentences"] == [FINISHED[0]]
    assert body["word_count"] == 30
    [row] = stored(session)
    assert row.sentences == [FINISHED[0]]


@pytest.mark.parametrize(
    "failure",
    [
        ModelTimeoutError("slow"),
        ModelUnavailableError("down"),
        ValueError("no label"),  # classify's error for a reply that is neither label
    ],
)
def test_db_a_judge_failure_is_503_and_stores_nothing(client, session, fake, failure):
    fake.verdicts = [failure]

    response = client.post(PATH, json=REQUEST)

    # Acceptance criterion 5 of US-06-D: an error, never an unchecked answer.
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "validation_unavailable"
    assert response.json()["error"]["retryable"] is True
    assert stored(session) == []
    assert len(fake.prompts) == 1


@pytest.mark.parametrize(
    ("at", "code"), [("the draft", "model_unavailable"), ("the judge", "validation_unavailable")]
)
def test_db_a_refusal_for_the_pace_carries_retry_after(client, session, fake, at, code):
    # What the pacer raises when a call would wait past its ceiling (app/ai/pacing.py, T-100).
    refusal = ModelUnavailableError("the shared model budget is used up", retry_after=60.5)
    if at == "the draft":
        fake.replies = [refusal]
    else:
        fake.verdicts = [refusal]

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == code
    assert response.headers["Retry-After"] == "61"  # whole seconds, rounded up
    assert stored(session) == []


def test_db_a_503_without_a_known_wait_carries_no_retry_after(client, session, fake):
    fake.replies = [ModelUnavailableError("down")]

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 503
    assert "Retry-After" not in response.headers


@pytest.mark.parametrize(
    "claims",
    [
        ["Every part is stated.", '{"unstated": "none"}'],  # malformed twice: no verdict
        [ModelTimeoutError("slow")],
    ],
)
def test_db_a_second_check_failure_is_503_and_stores_nothing(client, session, fake, claims):
    fake.replies = [GOOD_REPLY, *claims]

    response = client.post(PATH, json=REQUEST)

    # As for the first check: an error, never an answer the second check did not pass.
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "validation_unavailable"
    assert response.json()["error"]["retryable"] is True
    assert stored(session) == []


def test_db_a_second_store_for_the_same_retrieval_returns_the_first_row(session):
    snapshot = answers.demo_snapshot()
    passages = snapshot.passages
    first = answers.store_answer(
        session, OWNER, snapshot, finish_answer(GOOD_DRAFT, passages, ApprovingJudge())
    )

    # Two requests at once both found no stored answer and both asked the model; the one that
    # stores second breaks the unique constraint and gets the first one's row instead. Its
    # answer here has no sentence, and a report of 0 candidates.
    second = answers.store_answer(
        session, OWNER, snapshot, finish_answer([], passages, ApprovingJudge())
    )

    assert second.id == first.id
    assert second.status == "answered"
    assert len(stored(session)) == 1  # the rollback left the first row


def add_section(session: Session, citation: str) -> StatuteChunk:
    """Store one made-up statute section, one chunk, inside the test's rolled-back transaction."""
    run = add_run(session, "statute")  # the chunk below needs a run to belong to
    row = StatuteChunk(
        jurisdiction="US-IN",
        external_id=f"test-{uuid4()}",
        citation=citation,
        title="Test section",
        chunk_index=0,
        text="Test text.",
        embedding=[0.0] * EMBEDDING_DIM,  # never searched by vector
        source_url="https://example.test/test-section",
        corpus_run_id=run.id,
        code_title="1",
        title_name="TEST TITLE",
        section="1-1-1",
    )
    session.add(row)
    session.flush()
    return row


def fixture_with_one_passage(source_id: str, citation: str) -> RetrievalSnapshot:
    """The demo snapshot cut to its first passage, renamed to `citation` with `source_id`."""
    snapshot = answers.demo_snapshot()
    passage = snapshot.passages[0].model_copy(update={"source_id": source_id, "citation": citation})
    return snapshot.model_copy(update={"passages": [passage]})


def test_db_with_local_ids_points_a_passage_at_this_databases_row(session):
    row = add_section(session, "Test Code § 1-1-1")
    snapshot = fixture_with_one_passage("1", "Test Code § 1-1-1")

    [passage] = answers.with_local_ids(session, snapshot).passages

    assert passage.source_id == str(row.id)
    assert passage.excerpt == snapshot.passages[0].excerpt  # the text the judge reads is as it was


def test_db_with_local_ids_keeps_the_id_of_a_citation_this_database_lacks(session):
    snapshot = fixture_with_one_passage("7", "Test Code § 9-9-9")

    [passage] = answers.with_local_ids(session, snapshot).passages

    assert passage.source_id == "7"


def renumber_first_passage(db: Session, snapshot: RetrievalSnapshot) -> RetrievalSnapshot:
    """A with_local_ids stand-in that gives the first passage the id 999001, which no hit has."""
    first = snapshot.passages[0].model_copy(update={"source_id": "999001"})
    return snapshot.model_copy(update={"passages": [first, *snapshot.passages[1:]]})


def test_db_generate_drafts_from_the_snapshot_with_local_ids(client, fake, monkeypatch):
    # The stand-in renumbers the first passage, 1637. GOOD_REPLY's first sentence then cites no
    # hit of the snapshot and is removed; its second goes on with 1640 and 1641, its 1637
    # dropped (T-86), so the judge is asked about those two citations first.
    monkeypatch.setattr(answers, "with_local_ids", renumber_first_passage)
    fake.verdicts = [STATES_PART, STATES_PART, SUPPORTED]

    response = client.post(PATH, json=REQUEST)

    assert response.status_code == 200
    assert "source_id: 999001\n" in fake.prompts[0]  # the model read the id it was given
    body = response.json()
    [kept] = body["sentences"]
    assert [citation["source_id"] for citation in kept["citations"]] == ["1640", "1641"]
    assert counts(ValidationReport.model_validate(body["validation_report"])) == (2, 1, 1, 2)


# The confirmed facts of add_retrieval's research request, worded unlike the fixture's.
STORED_FACTS = [
    "I moved out on August 31 and gave my landlord my new address in writing.",
    "Six weeks later my landlord still had not returned my $1,200 security deposit.",
]


def add_retrieval(
    session: Session, user_id: str = OWNER, status: str = "results_found"
) -> Retrieval:
    """Store a research request of `user_id` with confirmed facts (STORED_FACTS) and a retrieval
    for it, as fact confirmation and POST /research/retrieve leave them, inside the test's
    rolled-back transaction. Its hits are the fixture's own, checked against Rachel's RetrievalHit
    so that a change to its shape breaks these tests; no_relevant_results has none.
    """
    query = ResearchQuery(
        user_id=user_id,
        jurisdiction="US-IN",
        issue_category="housing",
        description="My landlord kept my security deposit after I moved out of my apartment.",
        facts_status="confirmed",
        facts_revision=1,
        confirmed_facts=[
            {"fact_id": "fact-1", "text": STORED_FACTS[0]},
            {"fact_id": "fact-2", "text": STORED_FACTS[1]},
        ],
    )
    session.add(query)
    session.flush()  # gives the request its id, which the retrieval refers to
    hits = []  # a retrieval with no_relevant_results has no hits
    if status == "results_found":
        # Stored as JSON, the way POST /research/retrieve stores what it returned.
        hits = [
            RetrievalHit.model_validate(hit).model_dump(mode="json")
            for hit in load_fixture()["retrieval"]["hits"]
        ]
    retrieval = Retrieval(
        query_id=query.id,
        user_id=user_id,
        facts_revision=1,
        status=status,
        jurisdiction="US-IN",
        issue_category="housing",
        search_text=query.description,
        hits=hits,
    )
    session.add(retrieval)
    session.flush()
    return retrieval


def test_db_a_stored_retrieval_is_answered_from_its_hits_and_its_requests_facts(
    client, session, fake
):
    retrieval = add_retrieval(session)

    response = client.post(PATH, json={"retrieval_id": retrieval.id})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["sentences"] == FINISHED  # GOOD_REPLY cites the fixture's ids, which the hits keep
    assert (body["retrieval_id"], body["query_id"]) == (retrieval.id, retrieval.query_id)
    assert session.get(Answer, body["answer_id"]).retrieval_id == retrieval.id
    # The model read the facts of the retrieval's research request.
    assert STORED_FACTS[0] in fake.prompts[0]
    assert STORED_FACTS[1] in fake.prompts[0]


def test_db_a_stored_retrievals_ids_reach_the_model_unchanged(client, session, fake, monkeypatch):
    # Were with_local_ids applied to a stored retrieval, the model would read 999001 for its
    # first hit; a stored retrieval's ids are this database's already.
    monkeypatch.setattr(answers, "with_local_ids", renumber_first_passage)
    retrieval = add_retrieval(session)

    response = client.post(PATH, json={"retrieval_id": retrieval.id})

    assert response.status_code == 200
    assert "source_id: 1637\n" in fake.prompts[0]  # the stored first hit's own id
    assert "source_id: 999001\n" not in fake.prompts[0]


def test_db_a_stored_retrieval_without_results_is_409(client, session, fake):
    retrieval = add_retrieval(session, status="no_relevant_results")

    response = client.post(PATH, json={"retrieval_id": retrieval.id})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_retrieval_results"
    assert fake.prompts == []


def test_db_another_users_retrieval_is_404(client, session, fake):
    retrieval = add_retrieval(session, user_id="another-owner")

    response = client.post(PATH, json={"retrieval_id": retrieval.id})

    # The same answer as for an unknown id (next test), so a 404 never tells that an id exists.
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "retrieval_not_found"
    assert fake.prompts == []


def test_db_an_unknown_retrieval_is_404_before_the_model_is_asked(client, fake):
    response = client.post(PATH, json={"retrieval_id": "ret_unknown"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "retrieval_not_found"
    assert fake.prompts == []


# An answered answer returns the stored hits its sentences cite (T-134), so the answer page can
# show each cited passage without another request.

# The sources FINISHED cites, in the fixture's rank order.
CITED_IDS = ["1637", "1640", "1641"]


def test_db_an_answered_answer_returns_exactly_its_cited_hits(client, session):
    retrieval = add_retrieval(session)

    body = client.post(PATH, json={"retrieval_id": retrieval.id}).json()

    assert body["status"] == "answered"
    returned = body["available_sources"]
    assert [hit["source_id"] for hit in returned] == CITED_IDS
    # Each with the passage exactly as the search stored it.
    stored_excerpts = {hit["source_id"]: hit["excerpt"] for hit in retrieval.hits}
    assert [hit["excerpt"] for hit in returned] == [
        stored_excerpts[source_id] for source_id in CITED_IDS
    ]
    # Reopening the answer returns the same hits.
    assert client.get(f"/answers/{body['answer_id']}").json()["available_sources"] == returned


def test_db_an_insufficient_support_answer_still_returns_all_its_hits(client, session, fake):
    retrieval = add_retrieval(session)
    fake.replies = ['{"sentences": [{"sentence": "Deposits are regulated.", "source_ids": []}]}']

    body = client.post(PATH, json={"retrieval_id": retrieval.id}).json()

    assert body["status"] == "insufficient_support"
    assert [hit["source_id"] for hit in body["available_sources"]] == [
        hit["source_id"] for hit in retrieval.hits
    ]


def test_db_an_answer_whose_search_has_no_row_returns_no_hits(client):
    # The demo fixture's retrieval is read from a file, never stored in app.retrievals.
    body = client.post(PATH, json=REQUEST).json()

    assert body["status"] == "answered"
    assert body["available_sources"] == []


def test_a_retrieval_without_results_is_409(client_without_db, fake, monkeypatch):
    empty = RetrievalSnapshot(
        retrieval_id="ret_empty",
        query_id="qry_demo_01",
        facts_revision=1,
        status="no_relevant_results",
        facts=["A fact."],
        passages=[],
    )
    monkeypatch.setattr(answers, "find_snapshot", lambda db, user_id, retrieval_id: empty)

    response = client_without_db.post(PATH, json={"retrieval_id": "ret_empty"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_retrieval_results"
    assert fake.prompts == []


@pytest.mark.parametrize(
    "body",
    [{}, {"retrieval_id": ""}, {"retrieval_id": "ret_demo_01", "extra": 1}],
)
def test_the_request_body_is_checked(client_without_db, body):
    response = client_without_db.post(PATH, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["retryable"] is False


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [("post", PATH, REQUEST), ("get", "/answers/ans_any", None)],  # generate; GET /answers (T-86)
)
def test_unverified_request_is_denied_before_database_access(method, path, body):
    def forbidden_db():
        pytest.fail("Unauthenticated requests must not open a database session")

    app.dependency_overrides[get_db] = forbidden_db
    try:
        with TestClient(app) as client:
            response = client.request(method, path, json=body)
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "authentication_required"
    finally:
        app.dependency_overrides.pop(get_db, None)


# GET /answers/{answer_id} (T-86) returns a stored answer again, to its owner only.


def test_db_get_answer_returns_the_stored_answer_exactly_as_generated(client, fake):
    generated = client.post(PATH, json=REQUEST).json()
    fake.prompts.clear()
    fake.judged.clear()

    response = client.get(f"/answers/{generated['answer_id']}")

    assert response.status_code == 200
    assert response.json() == generated
    # Read from the stored row: nothing is generated or checked again.
    assert (fake.prompts, fake.judged) == ([], [])


@pytest.mark.parametrize("no_support", [False, True])
def test_db_answer_urgency_tracks_current_dismissal_without_changing_saved_content(
    client, session, fake, no_support
):
    retrieval = add_retrieval(session)
    query = session.get(ResearchQuery, retrieval.query_id)
    query.description = "My court date is tomorrow and I need information."
    flags = [{"kind": "court_date", "evidence": "court date", "detected_by": "phrase_fallback"}]
    query.urgency_flags = flags
    session.flush()
    if no_support:
        fake.replies = [
            '{"sentences": [{"sentence": "Deposits are regulated.", "source_ids": []}]}'
        ]

    generated_response = client.post(PATH, json={"retrieval_id": retrieval.id})
    assert generated_response.status_code == 200
    generated = generated_response.json()
    assert generated["status"] == ("insufficient_support" if no_support else "answered")
    assert generated["urgency"] == {"flags": flags, "dismissed": False}
    fake.prompts.clear()
    fake.judged.clear()

    for dismissed in (True, False):
        assert (
            client.patch(f"/intake/{query.id}/urgency", json={"dismissed": dismissed}).status_code
            == 200
        )
        for response in (
            client.get(f"/answers/{generated['answer_id']}"),
            client.post(PATH, json={"retrieval_id": retrieval.id}),
        ):
            assert response.status_code == 200
            body = response.json()
            assert body["urgency"] == {"flags": flags, "dismissed": dismissed}
            assert {key: value for key, value in body.items() if key != "urgency"} == {
                key: value for key, value in generated.items() if key != "urgency"
            }
        assert (fake.prompts, fake.judged) == ([], [])


def test_db_legacy_answer_never_reads_another_owners_query_urgency(client, session):
    answer = add_legacy_answer(session, FINISHED[0]["text"])
    foreign = ResearchQuery(
        id=answer.query_id,
        user_id="another-owner",
        jurisdiction="US-IN",
        issue_category="housing",
        description="My eviction notice arrived yesterday at my home.",
        urgency_flags=[
            {
                "kind": "eviction_notice",
                "evidence": "eviction notice",
                "detected_by": "model",
            }
        ],
        urgency_dismissed=True,
    )
    session.add(foreign)
    session.flush()
    response = client.get(f"/answers/{answer.id}")
    assert response.status_code == 200
    assert response.json()["urgency"] == {"flags": [], "dismissed": False}


def test_db_get_answer_is_404_for_another_user_and_for_an_unknown_id(client):
    generated = client.post(PATH, json=REQUEST).json()
    app.dependency_overrides[require_research_user] = lambda: "another-owner"

    another_users = client.get(f"/answers/{generated['answer_id']}")
    unknown = client.get("/answers/ans_unknown")

    # The same answer for both, so a 404 never tells that an id exists.
    for response in (another_users, unknown):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "answer_not_found"


def test_db_get_answer_holds_back_a_stored_legacy_answer_with_a_directive(client, session):
    # Stored before T-86, so the advice rules of finish_answer never read it; Khue's middleware
    # covers GET /answers too and holds it back.
    row = add_legacy_answer(session, "You must sue your landlord to get the deposit back.")

    response = client.get(f"/answers/{row.id}")

    body = response.json()
    assert response.status_code == 502
    assert response.headers["x-advice-check"] == "flagged"
    assert body["error"]["code"] == "advice_language_detected"
    assert body["error"]["rules"] == ["second_person_directive"]
    assert "sentences" not in body


def test_demo_snapshot_is_the_fixtures_retrieval():
    snapshot = answers.demo_snapshot()

    assert snapshot.retrieval_id == answers.DEMO_RETRIEVAL_ID
    ids = [passage.source_id for passage in snapshot.passages]
    assert ids == ["1637", "1640", "1641", "1638", "54684"]
    assert len(snapshot.facts) == 2
    assert snapshot.status == "results_found"
    assert snapshot.facts_revision == 1


def test_a_missing_key_is_model_unavailable_before_the_judge(monkeypatch):
    def client_without_a_key():
        # What client_from_settings raises when .env has no key or no model.
        raise ModelUnavailableError("GENAI_API_KEY and GENAI_MODEL must be set in .env")

    monkeypatch.setattr(answers, "generation_client", client_without_a_key)

    with pytest.raises(HTTPException) as caught:
        answers.answer_sentences(answers.demo_snapshot())

    assert (caught.value.status_code, caught.value.detail) == (503, "model_unavailable")


def test_a_judge_failure_is_validation_unavailable(fake):
    fake.verdicts = [ModelUnavailableError("down")]

    with pytest.raises(HTTPException) as caught:
        answers.answer_sentences(answers.demo_snapshot())

    # From the writer this error is model_unavailable; from the judge, the check could not run.
    assert (caught.value.status_code, caught.value.detail) == (503, "validation_unavailable")
    assert len(fake.prompts) == 1

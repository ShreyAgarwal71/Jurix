# Tests for retrieval (US-04-D, T-27): search() and POST /research/retrieve, with the
# acceptance criteria they cover:
#   1. results from both case law and statutes, from both searches
#   2. only the query's state or federal law
#   3. "no relevant results" instead of weak matches
#   4. the same order every time
#   6. each hit's title, excerpt, type and score (the page shows them)
# plus the contract's errors (404 query_not_found, 409 facts_not_confirmed) and the snapshot.
#
# They need the Docker database, migrated, with real embeddings (helpers.py), and run inside a
# transaction that's rolled back. The made-up rows talk about a pet iguana in a greenhouse,
# which nothing in the real corpus does, so they rank first on a full corpus and an empty one.

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import get_db
from app.main import app
from app.models import CorpusRun, ResearchQuery, Retrieval
from app.schemas.retrieval import RetrievalHit
from app.services.retrieval import search
from tests.retrieval.helpers import add_cases, add_statutes

IGUANA = (
    "The tenant's pet iguana escaped from its terrarium and chewed through the irrigation "
    "hoses of the landlord's greenhouse, and the landlord demands that the tenant pay for "
    "the iguana damage to the greenhouse."
)
IGUANA_QUERY = (
    "My pet iguana got out of its terrarium and chewed the hoses in my landlord's greenhouse. "
    "Do I have to pay for the greenhouse damage?"
)
OFF_TOPIC = "What is a good recipe for banana bread with walnuts and chocolate chips at home?"
USER, OTHER_USER = "test-retrieval-user", "test-retrieval-other-user"


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[require_research_user] = lambda: USER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


# Stores a research request the way Shrey's intake and fact confirmation leave it. A confirmed
# request's facts_revision is 1 after the first confirmation, raised by each change to the facts.
def add_query(
    session: Session,
    description: str = IGUANA_QUERY,
    user_id: str = USER,
    jurisdiction: str = "US-IN",
    confirmed: bool = True,
    facts_revision: int = 1,
) -> ResearchQuery:
    query = ResearchQuery(
        user_id=user_id,
        jurisdiction=jurisdiction,
        issue_category="housing",
        description=description,
        facts_status="confirmed" if confirmed else "not_extracted",
        confirmed_facts=[{"id": "fact_1", "text": description}] if confirmed else None,
        facts_revision=facts_revision if confirmed else 0,
    )
    session.add(query)
    session.flush()
    return query


def retrieve(client: TestClient, query_id: str):
    return client.post("/research/retrieve", json={"query_id": query_id})


# ---- search() ----------------------------------------------------------------------------


def test_db_results_come_from_both_case_law_and_statutes(session):
    (case,) = add_cases(session, [IGUANA])
    (statute,) = add_statutes(session, [IGUANA], jurisdiction="US-IN")

    hits = search(session, IGUANA_QUERY, "US-IN")

    found = {hit.candidate.chunk_id: hit for hit in hits}
    assert case.id in found and statute.id in found
    # both searches found them: the words and the meaning match
    assert found[case.id].matched_by == ("vector", "keyword")


def test_db_an_indiana_query_returns_only_indiana_and_federal_law(session):
    add_statutes(session, [IGUANA], jurisdiction="US-IN")
    add_statutes(session, [IGUANA], jurisdiction="US-FED")

    hits = search(session, IGUANA_QUERY, "US-IN")

    assert hits
    assert {hit.candidate.row.jurisdiction for hit in hits} <= {"US-IN", "US-FED"}


def test_db_a_federal_query_never_returns_indiana_law(session):
    (indiana,) = add_statutes(session, [IGUANA], jurisdiction="US-IN")
    (federal,) = add_statutes(session, [IGUANA], jurisdiction="US-FED")

    hits = search(session, IGUANA_QUERY, "US-FED")

    found = [hit.candidate.chunk_id for hit in hits]
    assert federal.id in found
    assert indiana.id not in found
    assert {hit.candidate.row.jurisdiction for hit in hits} == {"US-FED"}


def test_db_an_off_topic_query_finds_nothing(session):
    assert search(session, OFF_TOPIC, "US-IN") == []


def test_db_the_same_query_twice_gives_the_same_order(session):
    add_cases(session, [IGUANA])
    add_statutes(session, [IGUANA, IGUANA + " The landlord also kept the deposit."])

    first = [hit.candidate.chunk_id for hit in search(session, IGUANA_QUERY, "US-IN")]
    second = [hit.candidate.chunk_id for hit in search(session, IGUANA_QUERY, "US-IN")]

    assert first and first == second


def test_db_an_unsupported_jurisdiction_is_an_error_not_a_wider_search(session):
    with pytest.raises(ValueError):
        search(session, IGUANA_QUERY, "US-CA")


# ---- POST /research/retrieve -------------------------------------------------------------


def test_db_retrieve_returns_ranked_hits_in_the_contract_shape(client, session):
    (case,) = add_cases(session, [IGUANA])
    (statute,) = add_statutes(session, [IGUANA], jurisdiction="US-IN")
    query = add_query(session)

    response = retrieve(client, query.id)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "results_found"
    assert body["query_id"] == query.id
    assert body["retrieval_id"].startswith("ret_")
    assert (body["jurisdiction"], body["issue_category"]) == ("US-IN", "housing")
    assert body["disclaimer"] == "Research, not legal advice."
    assert "case_treatment_notice" in body
    assert [hit["rank"] for hit in body["hits"]] == list(range(1, len(body["hits"]) + 1))
    scores = [hit["score"] for hit in body["hits"]]
    assert scores == sorted(scores, reverse=True)

    hits = {hit["source_id"]: hit for hit in body["hits"]}
    case_hit, statute_hit = hits[str(case.id)], hits[str(statute.id)]
    assert case_hit["source_type"] == "case"
    assert case_hit["excerpt"] == IGUANA  # the exact stored chunk
    assert case_hit["court"] == "Indiana Supreme Court"
    assert case_hit["decision_date"] == "2100-01-01"
    assert case_hit["code_title"] is None and case_hit["section"] is None
    assert case_hit["source_name"] == "Indiana Supreme Court"
    assert statute_hit["source_type"] == "statute"
    assert statute_hit["court"] is None and statute_hit["decision_date"] is None
    assert statute_hit["section"] == statute.section
    assert statute_hit["source_name"] == "Indiana Code"
    assert set(case_hit["matched_by"]) == {"vector", "keyword"}
    assert case_hit["vector_rank"] >= 1 and case_hit["keyword_rank"] >= 1


def test_db_each_hit_carries_what_its_source_is_current_through(client, session):
    (case,) = add_cases(session, [IGUANA])
    (statute,) = add_statutes(session, [IGUANA], jurisdiction="US-IN")
    # The statute shows its own run's label; the opinion the newest succeeded case-law run's,
    # which is add_cases' run, the newest there is.
    session.get(CorpusRun, statute.corpus_run_id).current_through = "the 2026 edition"
    session.get(
        CorpusRun, case.corpus_run_id
    ).current_through = "January 1, 2100, the newest opinion's date"
    session.flush()
    query = add_query(session)

    hits = {hit["source_id"]: hit for hit in retrieve(client, query.id).json()["hits"]}

    assert hits[str(statute.id)]["current_through"] == "the 2026 edition"
    assert hits[str(case.id)]["current_through"] == "January 1, 2100, the newest opinion's date"


def test_a_hit_stored_before_current_through_existed_still_loads():
    stored = {
        "rank": 1,
        "source_id": "42",
        "source_type": "statute",
        "title": "Security deposits",
        "citation": "Ind. Code § 32-31-3-12",
        "jurisdiction": "US-IN",
        "source_name": "Indiana Code",
        "source_url": "https://example.test/32-31-3-12",
        "excerpt": "Upon termination of a rental agreement ...",
        "court": None,
        "decision_date": None,
        "code_title": "32",
        "section": "32-31-3-12",
        "effective_date": None,
        "corpus_refreshed_at": "2026-10-03T03:25:01Z",
        "score": 0.0328,
    }

    assert RetrievalHit.model_validate(stored).current_through is None


def test_db_retrieve_stores_the_snapshot_it_returns(client, session):
    add_cases(session, [IGUANA])
    query = add_query(session)

    body = retrieve(client, query.id).json()

    snapshot = session.get(Retrieval, body["retrieval_id"])
    assert snapshot is not None
    assert (snapshot.user_id, snapshot.query_id) == (USER, query.id)
    assert snapshot.status == "results_found"
    assert snapshot.hits == body["hits"]
    assert IGUANA_QUERY in snapshot.search_text


def test_db_retrieve_stores_and_returns_the_requests_facts_revision(client, session):
    query = add_query(session, facts_revision=2)  # the user has changed the facts once

    body = retrieve(client, query.id).json()

    assert body["facts_revision"] == 2
    assert session.get(Retrieval, body["retrieval_id"]).facts_revision == 2


def test_db_nothing_relevant_gives_no_relevant_results_and_still_stores_it(client, session):
    query = add_query(session, description=OFF_TOPIC)

    response = retrieve(client, query.id)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "no_relevant_results"
    assert body["hits"] == []
    assert body["message"] == "No relevant sources were found in the selected scope."
    assert session.get(Retrieval, body["retrieval_id"]).status == "no_relevant_results"


def test_db_another_users_query_is_not_found(client, session):
    query = add_query(session, user_id=OTHER_USER)

    response = retrieve(client, query.id)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "query_not_found"


def test_db_an_unknown_query_is_not_found(client):
    response = retrieve(client, "no-such-query")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "query_not_found"


def test_db_unconfirmed_facts_are_refused_and_nothing_is_stored(client, session):
    query = add_query(session, confirmed=False)

    response = retrieve(client, query.id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "facts_not_confirmed"
    assert session.scalars(select(Retrieval).where(Retrieval.query_id == query.id)).all() == []


def test_unknown_request_fields_are_rejected(client):
    response = client.post("/research/retrieve", json={"query_id": "x", "extra": 1})

    assert response.status_code == 422


# ---- GET /research/queries ---------------------------------------------------------------


def test_db_queries_lists_all_owned_requests_including_unconfirmed(client, session):
    confirmed = add_query(session)
    unfinished = add_query(session, confirmed=False)
    foreign = add_query(session, user_id=OTHER_USER)

    response = client.get("/research/queries")
    assert response.status_code == 200

    body = response.json()
    listed = {item["query_id"]: item for item in body["queries"]}

    assert set(listed) == {confirmed.id, unfinished.id}
    assert foreign.id not in listed
    assert listed[unfinished.id]["outcome"] == "not_finished"
    assert listed[unfinished.id]["open_target"] == {
        "kind": "intake",
        "resource_id": unfinished.id,
    }
    assert body["next_cursor"] is None

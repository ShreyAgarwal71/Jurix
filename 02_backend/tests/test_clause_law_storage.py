from unittest.mock import Mock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import engine
from app.models.clause_law_lookup import ClauseLawLookup
from app.schemas.classification import ModelRiskLabel
from app.schemas.documents import PasteDocumentRequest
from app.schemas.retrieval import RetrievalHit
from app.services import clause_law
from app.services.classifications import pending_clauses, store_batch
from app.services.documents import create_pasted_document


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def clauses(db):
    doc = create_pasted_document(
        db,
        "test-clause-law-storage",
        PasteDocumentRequest(text="1. Subscription renews automatically.\n\n2. Notices by email."),
    )
    batch = pending_clauses(db, doc.id)
    store_batch(
        db,
        doc.id,
        batch,
        {
            "1": ModelRiskLabel(
                category="auto_renewal",
                reason='It "renews automatically".',
                quote="renews automatically",
            ),
            "2": ModelRiskLabel(category="none", reason="", quote=""),
        },
        None,
    )
    db.commit()
    return batch


def source():
    return RetrievalHit(
        rank=1,
        source_id="saved-source",
        source_type="statute",
        title="Renewal",
        citation="Test citation",
        jurisdiction="US-FED",
        source_name="Test corpus",
        source_url="https://example.com/law",
        excerpt="Exact saved passage.",
        court=None,
        decision_date=None,
        code_title=None,
        section=None,
        effective_date=None,
        corpus_refreshed_at=None,
        score=0.9,
    )


def own_lookups(clauses):
    """The lookups of this test's clauses only: a database that is in use holds other
    documents' lookups, which an unfiltered read would return."""
    return select(ClauseLawLookup).where(
        ClauseLawLookup.clause_id.in_([clause.id for clause in clauses])
    )


@pytest.mark.parametrize("hits", [[], [source()]])
def test_completed_lookup_is_reused_after_reopening(db, clauses, monkeypatch, hits):
    search = Mock(return_value=hits)
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    saved = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    saved_id = saved.id
    db.commit()
    db.expire_all()
    reopened = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    assert reopened.id == saved_id
    assert reopened.status == ("results_found" if hits else "no_relevant_results")
    assert reopened.hits == [hit.model_dump(mode="json") for hit in hits]
    search.assert_called_once()


def test_scopes_have_separate_saved_results(db, clauses, monkeypatch):
    search = Mock(side_effect=[[source()], []])
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    first = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    second = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-FED")
    assert first.id != second.id
    assert first.hits and second.hits == []
    assert search.call_count == 2


def test_unflagged_clause_never_searches_or_stores(db, clauses, monkeypatch):
    search = Mock()
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    with pytest.raises(ValueError, match="flagged clause"):
        clause_law.lookup_and_store_clause_law(db, clauses[1].id, "US-IN")
    search.assert_not_called()
    assert db.scalar(own_lookups(clauses)) is None


def test_caller_can_roll_back_saved_lookup(db, clauses, monkeypatch):
    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=[source()]))
    with pytest.raises(RuntimeError), db.begin_nested():
        clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
        raise RuntimeError("Progress could not be saved")
    assert db.scalar(own_lookups(clauses)) is None


def test_failed_search_does_not_store_empty_success(db, clauses, monkeypatch):
    monkeypatch.setattr(clause_law, "find_clause_law", Mock(side_effect=RuntimeError("Offline")))
    with pytest.raises(RuntimeError, match="Offline"):
        clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    assert db.scalar(own_lookups(clauses)) is None


def test_retry_replaces_failed_state_and_clears_error(db, clauses, monkeypatch):
    saved = ClauseLawLookup(
        clause_id=clauses[0].id,
        jurisdiction="US-IN",
        status="failed",
        search_text="old search",
        hits=[],
        error={"code": "temporary"},
    )
    db.add(saved)
    db.flush()
    saved_id = saved.id
    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=[source()]))
    retried = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    assert retried.id == saved_id
    assert retried.status == "results_found"
    assert retried.error is None
    assert retried.hits[0]["excerpt"] == "Exact saved passage."


@pytest.mark.parametrize(
    "status", [None, "pending", "running", "failed", "results_found", "no_relevant_results"]
)
def test_pending_work_uses_lookup_status_and_selected_scope(db, clauses, status):
    clause_id = clauses[0].id
    if status is not None:
        db.add(
            ClauseLawLookup(
                clause_id=clause_id,
                jurisdiction="US-IN",
                status=status,
                search_text="renewal",
                hits=[],
            )
        )
        db.flush()
    expected = [] if status in ("results_found", "no_relevant_results") else [clause_id]
    assert clause_law.pending_law_clause_ids(db, clauses[0].document_id, "US-IN") == expected
    assert clause_law.pending_law_clause_ids(db, clauses[0].document_id, "US-FED") == [clause_id]
    assert clause_law.pending_law_clause_ids(db, "another-document", "US-IN") == []


def test_response_reads_saved_sources_only_for_selected_scope(db, clauses, monkeypatch):
    search = Mock(return_value=[source()])
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    saved = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    db.commit()
    search.reset_mock()

    response = clause_law.law_lookups_by_clause(db, clauses[0].document_id, "US-IN")
    assert set(response) == {clauses[0].id}
    assert response[clauses[0].id].retrieval_id == saved.id
    assert response[clauses[0].id].status == "results_found"
    assert response[clauses[0].id].sources == [source()]
    other = clause_law.law_lookups_by_clause(db, clauses[0].document_id, "US-FED")
    assert other[clauses[0].id].status == "pending"
    assert other[clauses[0].id].retrieval_id is None
    assert other[clauses[0].id].sources == []
    assert clause_law.law_lookups_by_clause(db, "another-document", "US-IN") == {}
    search.assert_not_called()


def test_response_distinguishes_empty_success_from_pending(db, clauses, monkeypatch):
    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=[]))
    clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    response = clause_law.law_lookups_by_clause(db, clauses[0].document_id, "US-IN")
    assert response[clauses[0].id].status == "no_relevant_results"
    assert response[clauses[0].id].retrieval_id is not None
    assert response[clauses[0].id].sources == []


def test_saved_evidence_requires_owner_lookup_and_source_match(db, clauses, monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=[source()]))
    saved = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    owner = "test-clause-law-storage"
    assert clause_law.saved_law_source(db, owner, saved.id, "saved-source") == source()
    for user_id, retrieval_id, source_id in [
        ("another-user", saved.id, "saved-source"),
        (owner, "missing-lookup", "saved-source"),
        (owner, saved.id, "missing-source"),
    ]:
        with pytest.raises(HTTPException) as caught:
            clause_law.saved_law_source(db, user_id, retrieval_id, source_id)
        assert caught.value.status_code == 404
        assert caught.value.detail == "source_not_found"
    saved.status = "failed"
    db.flush()
    with pytest.raises(HTTPException):
        clause_law.saved_law_source(db, owner, saved.id, "saved-source")


def test_shared_source_resolver_reads_clause_evidence_and_checks_owner(db, clauses, monkeypatch):
    from fastapi import HTTPException

    from app.services.sources import saved_source_hit

    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=[source()]))
    saved = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    assert saved_source_hit(db, "test-clause-law-storage", saved.id, "saved-source") == source()
    with pytest.raises(HTTPException) as caught:
        saved_source_hit(db, "another-user", saved.id, "saved-source")
    assert caught.value.status_code == 404


def test_shared_source_resolver_reads_owned_research_evidence(monkeypatch):
    from fastapi import HTTPException

    from app.models.retrieval import Retrieval
    from app.services.sources import saved_source_hit

    db = Mock()
    db.scalar.return_value = Retrieval(hits=[source().model_dump(mode="json")])
    assert saved_source_hit(db, "owner", "ret_research", "saved-source") == source()
    statement = db.scalar.call_args.args[0]
    assert set(statement.compile().params.values()) == {"owner", "ret_research"}
    with pytest.raises(HTTPException) as caught:
        saved_source_hit(db, "owner", "ret_research", "missing-source")
    assert caught.value.detail == "source_not_found"


@pytest.mark.parametrize("live_source", [False, True])
def test_source_endpoint_returns_saved_passage_and_enforces_owner(
    db, clauses, monkeypatch, live_source
):
    from fastapi.testclient import TestClient

    from app.core.auth import get_current_user
    from app.core.db import get_db
    from app.main import app
    from app.models.user import User
    from app.routers import sources as route

    hit = source().model_copy(update={"source_id": "90000001"})
    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=[hit]))
    saved = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    db.commit()
    monkeypatch.setattr(
        route,
        "get_source",
        lambda *args: (
            {
                "id": 90000001,
                "full_text": "Current full text.",
                "chunk_count": 1,
            }
            if live_source
            else None
        ),
    )
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: User(
        clerk_user_id="test-clause-law-storage",
        email="test@example.com",
    )
    try:
        with TestClient(app) as client:
            path = f"/sources/90000001?retrieval_id={saved.id}"
            response = client.get(path)
            assert response.status_code == 200
            body = response.json()
            assert body["cited_passage"] == "Exact saved passage."
            assert body["retrieval_id"] == saved.id
            assert body["title"] == hit.title
            assert body["full_text_available"] is live_source
            assert body["full_text"] == ("Current full text." if live_source else "")
            assert client.get(f"/sources/90000002?retrieval_id={saved.id}").status_code == 404
            app.dependency_overrides[get_current_user] = lambda: User(
                clerk_user_id="another-owner",
                email="other@example.com",
            )
            assert client.get(path).status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_running_and_failed_states_survive_reload_and_retry_clears_error(db, clauses):
    from app.schemas.operations import JobError

    clause_id = clauses[0].id
    running = clause_law.set_clause_law_state(db, clause_id, "US-IN", "running")
    saved_id = running.id
    db.commit()
    db.expire_all()
    state = clause_law.law_lookups_by_clause(db, clauses[0].document_id, "US-IN")[clause_id]
    assert state.status == "running"
    assert state.error is None
    failure = JobError(
        code="clause_law_lookup_failed",
        message="The law lookup could not finish. Try again.",
        retryable=True,
    )
    failed = clause_law.set_clause_law_state(db, clause_id, "US-IN", "failed", failure)
    assert failed.id == saved_id
    db.commit()
    db.expire_all()
    state = clause_law.law_lookups_by_clause(db, clauses[0].document_id, "US-IN")[clause_id]
    assert state.status == "failed"
    assert state.error == failure
    assert state.sources == []
    retried = clause_law.set_clause_law_state(db, clause_id, "US-IN", "running")
    assert retried.id == saved_id
    assert retried.error is None


@pytest.mark.parametrize("hits", [[], [source()]])
def test_state_updates_never_replace_completed_evidence(db, clauses, monkeypatch, hits):
    monkeypatch.setattr(clause_law, "find_clause_law", Mock(return_value=hits))
    saved = clause_law.lookup_and_store_clause_law(db, clauses[0].id, "US-IN")
    original = saved.status
    clause_law.set_clause_law_state(db, clauses[0].id, "US-IN", "running")
    assert saved.status == original
    assert saved.hits == [hit.model_dump(mode="json") for hit in hits]


def test_lookup_writes_are_fenced_while_account_deletion_is_pending(db, clauses):
    from sqlalchemy.exc import DBAPIError

    from app.models.account_deletion import AccountDeletion

    db.add(AccountDeletion(clerk_user_id="test-clause-law-storage", status="provider_pending"))
    db.commit()
    with pytest.raises(DBAPIError, match="account_deletion_pending"), db.begin_nested():
        clause_law.set_clause_law_state(db, clauses[0].id, "US-IN", "running")

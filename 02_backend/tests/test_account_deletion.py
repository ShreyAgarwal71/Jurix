"""T-145: real PostgreSQL cleanup, recovery, fencing and API contract tests.

Uses unique committed fixtures (the recovery journal deliberately commits). Run on
an isolated migrated test database, NOT a shared deployment. Clerk is always fake.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.auth import get_verified_identity
from app.core.config import Settings, settings
from app.core.db import SessionLocal
from app.main import app
from app.models import (
    AccountDeletion,
    Answer,
    Clause,
    ClauseClassification,
    ClauseExplanation,
    ClauseQuestion,
    ClauseRisk,
    Document,
    Matter,
    MatterItem,
    MatterNote,
    Operation,
    ResearchQuery,
    Retrieval,
    TermsAcceptance,
    TermsVersion,
    User,
)
from app.services import account_deletion as service
from app.services import jobs

REAL_CLERK_DELETION = service.ClerkDeletion

NEEDS_ISOLATED_DATABASE = (
    "needs an isolated database (see the note at the top of this file): this one holds the "
    "corpus, and these tests read every table whole and commit their rows"
)


def corpus_is_loaded() -> bool:
    """True on a developer's database, which holds the statutes; CI's database is empty.

    The tests that use `fixture` are skipped there: snapshot() reads every table whole,
    which takes minutes per read on the full corpus, and the fixtures commit their rows.
    """
    with SessionLocal() as db:
        return bool(db.scalar(text("SELECT EXISTS (SELECT 1 FROM law.statute_chunks)")))


@pytest.fixture
def fixture(monkeypatch):
    if corpus_is_loaded():
        pytest.skip(NEEDS_ISOLATED_DATABASE)
    subjects = ["deletion-" + uuid4().hex for _ in range(2)]
    provider = SimpleNamespace(delete=lambda subject: None)
    monkeypatch.setattr(service, "ClerkDeletion", lambda: provider)
    before = dict(app.dependency_overrides)
    app.dependency_overrides[get_verified_identity] = lambda: {"sub": subjects[0]}
    with SessionLocal() as db:
        owners = [make_graph(db, subject, index) for index, subject in enumerate(subjects)]
        db.commit()
    try:
        with TestClient(app) as client:
            yield SimpleNamespace(
                subjects=subjects, owners=owners, client=client, provider=provider
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(before)
        with SessionLocal() as db:
            for subject in subjects:
                service.remove_local_rows(db, subject)
                db.execute(delete(AccountDeletion).where(AccountDeletion.clerk_user_id == subject))
            db.commit()


def make_graph(db, subject, index):
    user = User(clerk_user_id=subject, email=subject + "@example.test")
    db.add(user)
    db.flush()
    terms = db.scalar(select(TermsVersion).where(TermsVersion.is_current.is_(True)))
    db.add(TermsAcceptance(user_id=user.id, terms_version=terms.version))
    query = ResearchQuery(
        user_id=subject,
        jurisdiction="US-IN",
        issue_category="housing",
        description="A landlord and a tenant disagree about their lease.",
        confirmed_facts=[{"fact_id": "f1", "text": "A lease exists."}],
    )
    document = Document(
        user_id=subject,
        title="Lease",
        kind="paste",
        format="text",
        text="Rent is due monthly.",
        character_count=20,
    )
    db.add_all([query, document])
    db.flush()
    retrieval = Retrieval(
        user_id=subject,
        query_id=query.id,
        facts_revision=0,
        jurisdiction="US-IN",
        issue_category="housing",
        status="ok",
        hits=[],
        search_text="lease rent",
    )
    # Use the actual service's allowed snapshot fields; no corpus rows are mutated.
    db.add(retrieval)
    clause = Clause(
        document_id=document.id, position=1, text=document.text, start_char=0, end_char=20
    )
    matter = Matter(user_id=user.id, name="Private matter", research_query_id=query.id)
    db.add_all([clause, matter])
    db.flush()
    answer = Answer(
        user_id=subject,
        query_id=query.id,
        retrieval_id=retrieval.id,
        facts_revision=0,
        status="answered",
        sentences=[],
        word_count=0,
    )
    db.add_all(
        [
            answer,
            MatterNote(matter_id=matter.id, body="Private note"),
            MatterItem(matter_id=matter.id, item_type="document", item_id=document.id),
            ClauseExplanation(
                clause_id=clause.id,
                document_id=document.id,
                text="Payment happens monthly.",
                word_count=3,
                advice_check="not_flagged",
            ),
            ClauseQuestion(
                user_id=subject,
                document_id=document.id,
                clause_id=clause.id,
                question="When is rent due?",
                jurisdiction="US-IN",
                status="answered",
                sentences=[],
                word_count=3,
                available_sources=[{"private": "snapshot"}],
            ),
            ClauseQuestion(
                user_id=subject,
                document_id=document.id,
                clause_id=clause.id,
                question="Is there a deposit?",
                jurisdiction="US-IN",
                status="no_answer",
                sentences=[],
                word_count=0,
            ),
            ClauseClassification(clause_id=clause.id, classification_version="test"),
            Operation(
                user_id=subject,
                operation="explain_document",
                resource_id=document.id,
                status="queued",
            ),
        ]
    )
    db.flush()
    db.add(
        ClauseRisk(
            clause_id=clause.id,
            category="auto_renewal",
            reason="Renews monthly.",
            quote="monthly",
            word_count=2,
        )
    )
    db.flush()
    return {
        "user": user.id,
        "matter": matter.id,
        "document": document.id,
        "clause": clause.id,
        "query": query.id,
        "answer": answer.id,
    }


def snapshot(db):
    """Every application/corpus table, excluding only the intentional recovery tombstone."""
    tables = db.execute(
        text(
            "SELECT tablename FROM pg_tables WHERE schemaname IN ('app', 'law') "
            "AND tablename <> 'account_deletions' ORDER BY schemaname, tablename"
        )
    )
    return {
        name: db.execute(
            text(f'SELECT * FROM {"law" if name in LAW_TABLES else "app"}."{name}" ORDER BY 1')
        ).fetchall()
        for (name,) in tables
    }


LAW_TABLES = {"statute_chunks", "case_law_chunks", "corpus_runs"}


def test_preview_counts_current_owned_data_including_clause_answers(fixture):
    body = fixture.client.get("/users/me/deletion-preview").json()
    assert body == {
        "counts": {"matters": 1, "notes": 1, "documents": 1, "research_requests": 1, "answers": 2},
        "account": True,
        "disclaimer": service.DISCLAIMER,
    }


def test_success_cleans_every_private_table_and_preserves_other_user_and_corpus(fixture):
    other = fixture.owners[1]
    with SessionLocal() as db:
        before = snapshot(db)
        other_before = owned_snapshot(db, fixture.subjects[1], other)
    calls = []
    fixture.provider.delete = calls.append
    response = fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"})
    assert response.status_code == 200
    assert response.json()["deleted"] is True
    assert calls == [fixture.subjects[0]]
    with SessionLocal() as db:
        owner = fixture.owners[0]
        for model, key in [
            (User, "user"),
            (Matter, "matter"),
            (Document, "document"),
            (Clause, "clause"),
            (ResearchQuery, "query"),
            (Answer, "answer"),
        ]:
            assert db.get(model, owner[key]) is None
            assert db.get(model, other[key]) is not None
        for model, predicate in [
            (MatterItem, MatterItem.matter_id == owner["matter"]),
            (MatterNote, MatterNote.matter_id == owner["matter"]),
            (ClauseExplanation, ClauseExplanation.document_id == owner["document"]),
            (ClauseQuestion, ClauseQuestion.user_id == fixture.subjects[0]),
            (ClauseClassification, ClauseClassification.clause_id == owner["clause"]),
            (ClauseRisk, ClauseRisk.clause_id == owner["clause"]),
            (Retrieval, Retrieval.user_id == fixture.subjects[0]),
            (Operation, Operation.user_id == fixture.subjects[0]),
            (TermsAcceptance, TermsAcceptance.user_id == owner["user"]),
        ]:
            assert db.scalar(select(func.count()).select_from(model).where(predicate)) == 0
        assert owned_snapshot(db, fixture.subjects[1], other) == other_before
        after = snapshot(db)
        # T-149's delete trigger writes one fence per deleted request (its kind and its id, no
        # user text), so that a late write cannot bring the request back. That fence is the one
        # row an account deletion adds outside the recovery journal.
        new_fences = {tuple(row) for row in after["history_deletions"]} - {
            tuple(row) for row in before["history_deletions"]
        }
        assert new_fences == {("query", owner["query"])}
        for name, rows in before.items():
            if name == "history_deletions":
                continue
            # Deleted-owner rows are gone; every surviving row remains byte-for-byte equal.
            assert all(row in rows for row in after[name])
            if name in LAW_TABLES or name in {"terms_versions", "legal_aid_organizations"}:
                assert after[name] == rows
        assert db.get(AccountDeletion, fixture.subjects[0]).status == "completed"
    # Repeating DELETE with the still-valid JWT is idempotent and never calls Clerk again.
    assert (
        fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"}).status_code
        == 200
    )
    assert len(calls) == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"confirmation": "delete"},
        {"confirmation": " DELETE"},
        {"confirmation": True},
        {"confirmation": None},
        [],
        {"confirmation": "DELETE", "extra": True},
    ],
)
def test_confirmation_is_exact_and_never_touches_provider(fixture, body):
    fixture.provider.delete = lambda subject: pytest.fail("Provider must not be called")
    result = fixture.client.request("DELETE", "/users/me", json=body)
    assert result.status_code == 422
    assert result.json()["error"]["code"] == "deletion_confirmation_required"


def test_malformed_or_missing_confirmation(fixture):
    for content in (b"{", b"", b"null"):
        response = fixture.client.request("DELETE", "/users/me", content=content)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "deletion_confirmation_required"


def test_preview_and_delete_do_not_require_current_terms(fixture):
    with SessionLocal() as db:
        db.execute(
            delete(TermsAcceptance).where(TermsAcceptance.user_id == fixture.owners[0]["user"])
        )
        db.commit()
    assert fixture.client.get("/users/me").status_code == 403
    assert fixture.client.get("/users/me/deletion-preview").status_code == 200
    assert (
        fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"}).status_code
        == 200
    )


def test_no_local_user_can_still_delete_provider_identity(fixture):
    with SessionLocal() as db:
        service.remove_local_rows(db, fixture.subjects[0])
        db.commit()
    assert fixture.client.get("/users/me/deletion-preview").json()["counts"]["documents"] == 0
    assert (
        fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"}).status_code
        == 200
    )


def test_requires_authentication():
    with TestClient(app) as client:
        assert client.get("/users/me/deletion-preview").status_code == 401
        assert (
            client.request("DELETE", "/users/me", json={"confirmation": "DELETE"}).status_code
            == 401
        )


def test_pre_provider_failure_rolls_back_every_table(fixture, monkeypatch):
    original = service.remove_local_rows
    with SessionLocal() as db:
        before = snapshot(db)

    def failing(db, subject):
        original(db, subject)
        raise RuntimeError("Simulated failure after local deletes")

    fixture.provider.delete = lambda subject: pytest.fail("Provider must not be called")
    with monkeypatch.context() as changes:
        changes.setattr(service, "remove_local_rows", failing)
        result = fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"})
    assert result.status_code == 503
    assert result.json()["error"]["message"] == service.FAILED
    with SessionLocal() as db:
        assert snapshot(db) == before
        assert db.get(AccountDeletion, fixture.subjects[0]) is None


def test_known_provider_rejection_restores_rows_and_normal_access(fixture):
    fixture.provider.delete = lambda subject: (_ for _ in ()).throw(service.ProviderRejected())
    result = fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"})
    assert result.json()["error"]["code"] == "account_deletion_failed"
    assert fixture.client.get("/users/me").status_code == 200


def test_unknown_provider_outcome_is_pending_and_reconciles(fixture):
    fixture.provider.delete = lambda subject: (_ for _ in ()).throw(service.ProviderUnknown())
    result = fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"})
    assert result.status_code == 503
    assert result.json()["error"]["message"] == service.PENDING
    assert fixture.client.get("/users/me").status_code == 503
    version = fixture.client.get("/terms/current").json()["version"]
    assert (
        fixture.client.post(
            "/terms/accept", json={"version": version, "accepted": True}
        ).status_code
        == 503
    )
    assert fixture.client.post("/auth/sync").status_code == 503
    fixture.provider.delete = lambda subject: None
    # Operator recovery works even when Clerk already revoked the browser's session.
    assert service.delete_account(fixture.subjects[0])["deleted"] is True


def test_final_commit_failure_keeps_durable_pending_journal(fixture, monkeypatch):
    original = Session.commit
    failed = False

    def commit(db):
        nonlocal failed
        for obj in db.dirty:
            if isinstance(obj, AccountDeletion) and obj.status == "completed" and not failed:
                failed = True
                raise RuntimeError("Simulated commit failure after provider success")
        return original(db)

    with monkeypatch.context() as changes:
        changes.setattr(Session, "commit", commit)
        with pytest.raises(HTTPException) as error:
            service.delete_account(fixture.subjects[0])
    assert error.value.detail == "account_deletion_pending"
    with SessionLocal() as db:
        assert db.get(AccountDeletion, fixture.subjects[0]).status == "provider_pending"
        assert db.get(User, fixture.owners[0]["user"]) is not None
    assert service.delete_account(fixture.subjects[0])["deleted"]


def test_fence_blocks_new_and_late_jobs_and_private_rows(fixture):
    subject = fixture.subjects[0]
    with SessionLocal() as db:
        db.add(AccountDeletion(clerk_user_id=subject, status="provider_pending"))
        db.commit()
    for model in [
        Operation(user_id=subject, operation="extract_facts", resource_id="late", status="queued"),
        Answer(
            user_id=subject,
            query_id="late",
            retrieval_id="late",
            facts_revision=0,
            status="answered",
            sentences=[],
            word_count=0,
        ),
        ClauseExplanation(
            clause_id=fixture.owners[0]["clause"],
            document_id=fixture.owners[0]["document"],
            text="Late result.",
            word_count=2,
            advice_check="not_flagged",
        ),
    ]:
        with SessionLocal() as db:
            db.add(model)
            with pytest.raises(DBAPIError, match="account_deletion_pending"):
                db.commit()
            db.rollback()
    with SessionLocal() as db:
        job_id = db.scalar(select(Operation.id).where(Operation.user_id == subject))
    jobs.run_job(job_id, lambda db, job: pytest.fail("Fenced work must not run"))


def test_a_worker_finishing_after_deletion_cannot_publish(fixture):
    subject = fixture.subjects[0]
    with SessionLocal() as db:
        job_id = db.scalar(select(Operation.id).where(Operation.user_id == subject))

    def late_work(db, job):
        service.delete_account(subject)
        db.add(
            Answer(
                user_id=subject,
                query_id="late",
                retrieval_id="late",
                facts_revision=0,
                status="answered",
                sentences=[],
                word_count=0,
            )
        )
        db.commit()  # The database fence refuses this; run_job exits without resurrection.
        return {"kind": "answer", "answer_id": "late"}

    jobs.run_job(job_id, late_work)
    with SessionLocal() as db:
        assert (
            db.scalar(select(func.count()).select_from(Answer).where(Answer.user_id == subject))
            == 0
        )
        assert db.get(Operation, job_id) is None


def test_recreated_identity_same_email_gets_fresh_terms_and_no_data(fixture):
    assert service.delete_account(fixture.subjects[0])["deleted"]
    assert fixture.client.get("/users/me").status_code == 401
    new_subject = "replacement-" + uuid4().hex
    email = fixture.subjects[0] + "@example.test"
    app.dependency_overrides[get_verified_identity] = lambda: {"sub": new_subject, "email": email}
    fixture.subjects.append(new_subject)
    assert fixture.client.get("/users/me").status_code == 403
    version = fixture.client.get("/terms/current").json()["version"]
    assert (
        fixture.client.post(
            "/terms/accept", json={"version": version, "accepted": True}
        ).status_code
        == 200
    )
    assert fixture.client.get("/users/me").json()["display_name"] is None
    assert all(
        count == 0
        for count in fixture.client.get("/users/me/deletion-preview").json()["counts"].values()
    )


def test_concurrent_confirmations_call_provider_once(fixture):
    entered, release = Event(), Event()
    calls = []

    def provider(subject):
        calls.append(subject)
        entered.set()
        assert release.wait(10)

    fixture.provider.delete = provider
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.delete_account, fixture.subjects[0])
        assert entered.wait(10)
        second = pool.submit(service.delete_account, fixture.subjects[0])
        release.set()
        assert first.result(timeout=15)["deleted"]
        assert second.result(timeout=15)["deleted"]
    assert calls == [fixture.subjects[0]]


@pytest.mark.parametrize("status", [200, 204, 404, 401, 403, 429, 500, 302])
def test_clerk_http_results_are_classified_without_real_calls(monkeypatch, status):
    # A fixture-only value, never a real credential.
    monkeypatch.setattr(settings, "clerk_secret_key", SecretStr("test-only"))
    monkeypatch.setattr(
        service.httpx, "delete", lambda *args, **kwargs: SimpleNamespace(status_code=status)
    )
    provider = service.ClerkDeletion()
    if status in (200, 204, 404):
        provider.delete("user_test")
    else:
        error = service.ProviderRejected if status in (401, 403, 429) else service.ProviderUnknown
        with pytest.raises(error):
            provider.delete("user_test")


def test_the_clerk_key_is_read_from_the_settings_not_the_process_environment(monkeypatch):
    # The API is started without the key exported, so the key stands only in the repo's .env,
    # which the settings read (app/core/config.py). A made-up value, never a real credential.
    monkeypatch.delenv("CLERK_SECRET_KEY", raising=False)
    monkeypatch.setattr(settings, "clerk_secret_key", SecretStr("test-only"))
    assert service.ClerkDeletion().key == "test-only"


def test_no_test_holds_a_real_clerk_key():
    # tests/conftest.py empties the key for every test, so Clerk is always fake here. The value
    # is read into a boolean first: a failing assert on the value itself would print the key.
    holds_a_key = bool(settings.clerk_secret_key.get_secret_value())
    assert not holds_a_key


def test_without_a_clerk_key_in_the_settings_the_provider_refuses(monkeypatch):
    monkeypatch.setattr(settings, "clerk_secret_key", SecretStr(""))
    with pytest.raises(service.ProviderRejected):
        service.ClerkDeletion()


def test_the_settings_read_the_clerk_key_from_an_env_file_and_keep_it_out_of_repr(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("CLERK_SECRET_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("CLERK_SECRET_KEY=test-only\n")
    loaded = Settings(_env_file=env_file)
    assert loaded.clerk_secret_key.get_secret_value() == "test-only"
    assert "test-only" not in repr(loaded)


def owned_snapshot(db, subject, owned):
    predicates = [
        (User, User.id == owned["user"]),
        (Matter, Matter.id == owned["matter"]),
        (MatterNote, MatterNote.matter_id == owned["matter"]),
        (MatterItem, MatterItem.matter_id == owned["matter"]),
        (Document, Document.user_id == subject),
        (Clause, Clause.document_id == owned["document"]),
        (ClauseExplanation, ClauseExplanation.document_id == owned["document"]),
        (ClauseQuestion, ClauseQuestion.user_id == subject),
        (ClauseClassification, ClauseClassification.clause_id == owned["clause"]),
        (ClauseRisk, ClauseRisk.clause_id == owned["clause"]),
        (ResearchQuery, ResearchQuery.user_id == subject),
        (Retrieval, Retrieval.user_id == subject),
        (Answer, Answer.user_id == subject),
        (Operation, Operation.user_id == subject),
        (TermsAcceptance, TermsAcceptance.user_id == owned["user"]),
    ]
    return {
        model.__tablename__: db.execute(
            select(model.__table__).where(predicate).order_by(*model.__table__.primary_key.columns)
        ).fetchall()
        for model, predicate in predicates
    }


def test_preview_is_not_a_lock_and_confirmation_deletes_newly_added_data(fixture):
    assert fixture.client.get("/users/me/deletion-preview").json()["counts"]["documents"] == 1
    with SessionLocal() as db:
        db.add(
            Document(
                user_id=fixture.subjects[0],
                title="New draft",
                kind="paste",
                format="text",
                text="New",
                character_count=3,
            )
        )
        db.commit()
    assert service.delete_account(fixture.subjects[0])["deleted"]
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.user_id == fixture.subjects[0])
            )
            == 0
        )


def test_a_known_rejection_on_retry_never_clears_an_uncertain_fence(fixture):
    with SessionLocal() as db:
        db.add(AccountDeletion(clerk_user_id=fixture.subjects[0], status="provider_pending"))
        db.commit()
    fixture.provider.delete = lambda subject: (_ for _ in ()).throw(service.ProviderRejected())
    with pytest.raises(HTTPException) as error:
        service.delete_account(fixture.subjects[0])
    assert error.value.detail == "account_deletion_pending"
    with SessionLocal() as db:
        assert db.get(AccountDeletion, fixture.subjects[0]).status == "provider_pending"


def test_missing_clerk_configuration_removes_nothing(fixture, monkeypatch):
    monkeypatch.setattr(service, "ClerkDeletion", REAL_CLERK_DELETION)
    monkeypatch.setattr(settings, "clerk_secret_key", SecretStr(""))
    with SessionLocal() as db:
        before = snapshot(db)
    result = fixture.client.request("DELETE", "/users/me", json={"confirmation": "DELETE"})
    assert result.status_code == 503
    assert result.json()["error"]["code"] == "account_deletion_failed"
    with SessionLocal() as db:
        assert snapshot(db) == before
        assert db.get(AccountDeletion, fixture.subjects[0]) is None


def test_startup_skips_fenced_jobs_but_marks_other_interrupted_jobs(fixture):
    with SessionLocal() as db:
        db.add(AccountDeletion(clerk_user_id=fixture.subjects[0], status="provider_pending"))
        db.commit()
        jobs.fail_interrupted_jobs(db)
        assert (
            db.scalar(select(Operation.status).where(Operation.user_id == fixture.subjects[0]))
            == "queued"
        )
        assert (
            db.scalar(select(Operation.status).where(Operation.user_id == fixture.subjects[1]))
            == "failed"
        )


def test_missing_config_clears_a_provably_pre_provider_fence(fixture, monkeypatch):
    with SessionLocal() as db:
        db.add(AccountDeletion(clerk_user_id=fixture.subjects[0], status="prepared"))
        db.commit()
    monkeypatch.setattr(service, "ClerkDeletion", REAL_CLERK_DELETION)
    monkeypatch.setattr(settings, "clerk_secret_key", SecretStr(""))
    with pytest.raises(HTTPException) as error:
        service.delete_account(fixture.subjects[0])
    assert error.value.detail == "account_deletion_failed"
    assert fixture.client.get("/users/me").status_code == 200

import json
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.research_query import ResearchQuery


class ScriptedExtractionClient:
    """Controlled provider replies; unexpected extra calls fail the test."""

    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = 0

    def generate(self, prompt):
        self.calls += 1
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


def use_extraction_client(monkeypatch, fake):
    from app.services import extraction

    monkeypatch.setattr(extraction, "extraction_client", lambda: fake)


@pytest.fixture
def intake_session():
    # An outer transaction contains the service's commits; tests leave no saved records.
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(intake_session, monkeypatch):
    from app.services import extraction

    class FakeClient:
        def generate(self, prompt):
            return '{"clarifying_questions": [], "facts": ["The landlord kept a deposit.", "The user moved out."]}'

    monkeypatch.setattr(extraction, "extraction_client", lambda: FakeClient())

    def override_db():
        yield intake_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: "test-intake-owner"
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


def payload(**changes):
    return {
        "jurisdiction": "US-IN",
        "issue_category": "housing",
        "description": "  My landlord kept my security deposit after I moved out.  ",
        **changes,
    }


def test_read_new_intake_returns_empty_review_state_without_modifying_it(client):
    created = client.post("/intake", json=payload()).json()
    response = client.get(f"/intake/{created['query_id']}")
    assert response.status_code == 200
    body = response.json()
    for key in ("query_id", "jurisdiction", "issue_category", "description", "created_at"):
        assert body[key] == created[key]
    assert body["facts_status"] == "not_extracted"
    assert body["facts_revision"] == 0
    assert body["facts"] == body["clarifying_questions"] == []
    assert body["urgency"] == {"flags": [], "dismissed": False}
    assert body["updated_at"].endswith("Z")
    assert client.get(f"/intake/{created['query_id']}").json() == body
    assert "user_id" not in body


def test_read_returns_extracted_then_corrected_facts_and_current_dismissal(client):
    query_id = client.post(
        "/intake", json=payload(description="My court date is tomorrow and I need information.")
    ).json()["query_id"]
    extracted = client.post(f"/intake/{query_id}/extract").json()
    before = client.get(f"/intake/{query_id}").json()
    assert before["facts"] == extracted["facts"]
    assert before["urgency"] == extracted["urgency"]
    corrected = [{**extracted["facts"][0], "text": "The user corrected this statement."}]
    assert client.put(f"/intake/{query_id}/facts", json={"facts": corrected}).status_code == 200
    assert client.patch(f"/intake/{query_id}/urgency", json={"dismissed": True}).status_code == 200
    saved = client.get(f"/intake/{query_id}").json()
    assert saved["facts_status"] == "confirmed"
    assert saved["facts_revision"] == 1
    assert saved["facts"] == corrected
    assert saved["clarifying_questions"] == []
    assert saved["urgency"] == {**extracted["urgency"], "dismissed": True}


def test_read_preserves_clarifying_questions(client, monkeypatch):
    use_extraction_client(
        monkeypatch,
        ScriptedExtractionClient(
            '{"facts": [], "clarifying_questions": ["When did this happen?"], "urgency_flags": []}'
        ),
    )
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    assert client.post(f"/intake/{query_id}/extract").status_code == 200
    saved = client.get(f"/intake/{query_id}").json()
    assert saved["facts_status"] == "needs_detail"
    assert saved["facts"] == []
    assert saved["clarifying_questions"] == ["When did this happen?"]


def test_read_hides_foreign_requests_and_requires_authentication(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    intake_session.get(ResearchQuery, query_id).user_id = "another-owner"
    intake_session.commit()
    foreign = client.get(f"/intake/{query_id}")
    missing = client.get("/intake/missing")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"] == missing.json()["error"]
    app.dependency_overrides.pop(require_research_user)
    assert client.get(f"/intake/{query_id}").status_code == 401


def test_dismissal_persists_and_can_be_reversed_without_deleting_flags(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    query = intake_session.get(ResearchQuery, query_id)
    flags = [{"kind": "deadline", "evidence": "deadline", "detected_by": "phrase_fallback"}]
    query.urgency_flags = flags
    intake_session.commit()

    for dismissed in [True, True, False]:
        response = client.patch(f"/intake/{query_id}/urgency", json={"dismissed": dismissed})
        assert response.status_code == 200
        assert response.json() == {
            "query_id": query_id,
            "urgency": {"flags": flags, "dismissed": dismissed},
            "disclaimer": "Research, not legal advice.",
        }
        intake_session.expire_all()
        stored = intake_session.get(ResearchQuery, query_id)
        assert stored.urgency_dismissed is dismissed
        assert stored.urgency_flags == flags


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"dismissed": "true"},
        {"dismissed": "false"},
        {"dismissed": 1},
        {"dismissed": 0},
        {"dismissed": None},
        {"dismissed": True, "flags": []},
    ],
)
def test_dismissal_requires_only_a_strict_boolean(client, intake_session, body):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    assert client.patch(f"/intake/{query_id}/urgency", json=body).status_code == 422
    intake_session.expire_all()
    assert intake_session.get(ResearchQuery, query_id).urgency_dismissed is False


def test_foreign_and_missing_dismissal_have_identical_errors(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    query = intake_session.get(ResearchQuery, query_id)
    query.user_id = "another-owner"
    intake_session.commit()
    foreign = client.patch(f"/intake/{query_id}/urgency", json={"dismissed": True})
    missing = client.patch("/intake/missing-request/urgency", json={"dismissed": True})
    assert foreign.status_code == missing.status_code == 404
    # Each request gets its own tracing ID; resource existence must not change the error.
    assert foreign.json()["error"] == missing.json()["error"]
    assert foreign.json()["disclaimer"] == missing.json()["disclaimer"]
    intake_session.expire_all()
    assert intake_session.get(ResearchQuery, query_id).urgency_dismissed is False


def test_dismissal_requires_authentication(client):
    app.dependency_overrides.pop(require_research_user)
    response = client.patch("/intake/missing/urgency", json={"dismissed": True})
    assert response.status_code == 401


def test_reextraction_preserves_dismissal_and_new_requests_start_undismissed(
    client, intake_session
):
    query_id = client.post(
        "/intake", json=payload(description="My court date is tomorrow and I need information.")
    ).json()["query_id"]
    client.patch(f"/intake/{query_id}/urgency", json={"dismissed": True})
    extracted = client.post(f"/intake/{query_id}/extract")
    assert extracted.status_code == 200
    assert extracted.json()["urgency"]["dismissed"] is True
    assert extracted.json()["urgency"]["flags"]
    another_id = client.post("/intake", json=payload()).json()["query_id"]
    assert intake_session.get(ResearchQuery, another_id).urgency_dismissed is False


def test_intake_persists_scope_and_server_owned_identity(client, intake_session):
    response = client.post("/intake", json=payload())

    assert response.status_code == 201
    body = response.json()
    stored = intake_session.get(ResearchQuery, body["query_id"])
    assert stored is not None
    assert stored.user_id == "test-intake-owner"
    assert stored.jurisdiction == body["jurisdiction"] == "US-IN"
    assert stored.issue_category == body["issue_category"] == "housing"
    assert stored.description == body["description"] == payload()["description"].strip()
    assert body["facts_status"] == "not_extracted"
    assert body["created_at"].endswith("Z")
    assert body["disclaimer"] == "Research, not legal advice."
    assert "user_id" not in body


@pytest.mark.parametrize(
    "changes",
    [
        {"jurisdiction": "US-CA"},
        {"issue_category": None},
        {"description": "short"},
        {"user_id": "another-user"},
    ],
)
def test_invalid_intake_creates_no_record(client, intake_session, changes):
    response = client.post("/intake", json=payload(**changes))
    assert response.status_code == 422
    assert response.json()["error"]["retryable"] is False
    assert all(
        set(detail) == {"field", "message"} for detail in response.json()["error"]["details"]
    )
    assert payload(**changes)["description"] not in response.text
    assert (
        intake_session.scalar(
            select(ResearchQuery.id).where(ResearchQuery.user_id == "test-intake-owner")
        )
        is None
    )


def test_unverified_request_is_denied_before_database_access():
    def forbidden_db():
        pytest.fail("Unauthenticated requests must not open a database session")

    app.dependency_overrides[get_db] = forbidden_db
    try:
        with TestClient(app) as client:
            response = client.post("/intake", json=payload())
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "authentication_required"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_extraction_returns_facts_for_owned_intake(client):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    response = client.post(f"/intake/{query_id}/extract")
    assert response.status_code == 200
    body = response.json()
    assert body["query_id"] == query_id
    assert body["disclaimer"] == "Research, not legal advice."
    assert len(body["facts"]) == 2
    assert all(set(fact) == {"fact_id", "text"} for fact in body["facts"])
    assert len({fact["fact_id"] for fact in body["facts"]}) == 2


def test_mock_extraction_hides_other_users_intakes(client):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    app.dependency_overrides[require_research_user] = lambda: "different-owner"
    other = client.post(f"/intake/{query_id}/extract")
    missing = client.post("/intake/nonexistent/extract")
    assert other.status_code == missing.status_code == 404
    assert other.json()["error"] == missing.json()["error"]
    assert other.json()["error"]["code"] == "intake_not_found"


def test_mock_extraction_requires_authentication():
    with TestClient(app) as client:
        response = client.post("/intake/nonexistent/extract")
    assert response.status_code == 401


def test_confirm_facts_saves_only_reviewed_facts(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    client.post(f"/intake/{query_id}/extract")
    facts = [{"fact_id": "fact-1", "text": "The landlord kept $800."}]
    response = client.put(f"/intake/{query_id}/facts", json={"facts": facts})
    assert response.status_code == 200
    assert response.json()["facts"] == facts
    stored = intake_session.get(ResearchQuery, query_id)
    assert stored.confirmed_facts == facts
    assert stored.facts_status == "confirmed"
    # Repeating confirmation does not append or duplicate facts.
    assert client.put(f"/intake/{query_id}/facts", json={"facts": facts}).status_code == 200
    assert stored.confirmed_facts == facts


def test_confirm_facts_cannot_change_another_users_intake(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    app.dependency_overrides[require_research_user] = lambda: "different-owner"
    response = client.put(
        f"/intake/{query_id}/facts", json={"facts": [{"fact_id": "a", "text": "A fact"}]}
    )
    assert response.status_code == 404
    assert intake_session.get(ResearchQuery, query_id).confirmed_facts is None


@pytest.mark.parametrize(
    "facts",
    [
        [],
        [{"fact_id": "a", "text": " "}],
        [{"fact_id": "a", "text": "One"}, {"fact_id": "a", "text": "Two"}],
    ],
)
def test_confirm_facts_rejects_invalid_review(client, intake_session, facts):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    response = client.put(f"/intake/{query_id}/facts", json={"facts": facts})
    assert response.status_code == 422
    assert intake_session.get(ResearchQuery, query_id).confirmed_facts is None


def test_confirmation_requires_extraction_and_rejects_invented_ids(client):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    facts = [{"fact_id": "invented", "text": "A fact"}]
    assert client.put(f"/intake/{query_id}/facts", json={"facts": facts}).status_code == 409
    assert client.post(f"/intake/{query_id}/extract").status_code == 200
    assert client.put(f"/intake/{query_id}/facts", json={"facts": facts}).status_code == 422


def test_fact_revision_changes_only_when_confirmed_list_changes(client):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    client.post(f"/intake/{query_id}/extract")
    facts = [{"fact_id": "fact-1", "text": "The landlord kept $800."}]
    for _ in range(2):
        response = client.put(f"/intake/{query_id}/facts", json={"facts": facts})
        assert response.json()["facts_revision"] == 1
    facts[0]["text"] = "The landlord kept $900."
    response = client.put(f"/intake/{query_id}/facts", json={"facts": facts})
    assert response.json()["facts_revision"] == 2
    assert response.json()["facts_status"] == "confirmed"
    assert client.post(f"/intake/{query_id}/extract").status_code == 409


def test_vague_input_returns_questions_and_cannot_be_confirmed(client, monkeypatch):
    from app.services import extraction

    class VagueClient:
        def generate(self, prompt):
            return '{"facts": [], "clarifying_questions": ["What happened?"]}'

    monkeypatch.setattr(extraction, "extraction_client", lambda: VagueClient())
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    response = client.post(f"/intake/{query_id}/extract")
    assert response.status_code == 200
    assert response.json()["status"] == "needs_detail"
    assert response.json()["facts"] == []
    assert response.json()["clarifying_questions"] == ["What happened?"]
    response = client.put(
        f"/intake/{query_id}/facts", json={"facts": [{"fact_id": "fact-1", "text": "A fact"}]}
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "replies,status,code,message,call_count",
    [
        (
            ["PRIVATE_MODEL_OUTPUT", "PRIVATE_MODEL_OUTPUT"],
            502,
            "extraction_invalid_output",
            "Fact extraction returned an invalid response. Try again.",
            2,
        ),
        (
            [
                ModelTimeoutError("PRIVATE_PROVIDER_DETAIL"),
                ModelTimeoutError("PRIVATE_PROVIDER_DETAIL"),
            ],
            504,
            "extraction_timeout",
            "Fact extraction timed out. Try again.",
            2,
        ),
        (
            [ModelUnavailableError("PRIVATE_PROVIDER_DETAIL")],
            503,
            "model_unavailable",
            "The model service is temporarily unavailable. Try again.",
            1,
        ),
    ],
    ids=["malformed-output", "timeout", "provider-unavailable"],
)
def test_extraction_errors_are_clear_private_and_preserve_intake(
    client, intake_session, monkeypatch, replies, status, code, message, call_count
):
    description = "PRIVATE_DESCRIPTION: my landlord kept my deposit."
    query_id = client.post("/intake", json=payload(description=description)).json()["query_id"]
    fake = ScriptedExtractionClient(*replies)
    use_extraction_client(monkeypatch, fake)
    response = client.post(f"/intake/{query_id}/extract")
    assert response.status_code == status
    body = response.json()
    assert body["error"] == {"code": code, "message": message, "retryable": True, "details": []}
    assert body["disclaimer"] == "Research, not legal advice."
    assert UUID(body["request_id"])
    for private in (description, "PRIVATE_MODEL_OUTPUT", "PRIVATE_PROVIDER_DETAIL"):
        assert private not in response.text
    assert fake.calls == call_count
    intake_session.expire_all()
    stored = intake_session.get(ResearchQuery, query_id)
    assert stored.description == description
    assert stored.facts_status == "not_extracted"
    assert stored.extracted_facts is None
    assert stored.confirmed_facts is None
    assert stored.facts_revision == 0


@pytest.mark.parametrize("failure", ["bad JSON", "timeout", "unavailable"])
def test_failed_reextraction_preserves_previous_candidates(
    client, intake_session, monkeypatch, failure
):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    initial = client.post(f"/intake/{query_id}/extract").json()["facts"]
    if failure == "timeout":
        replies = [ModelTimeoutError(), ModelTimeoutError()]
    elif failure == "unavailable":
        replies = [ModelUnavailableError()]
    else:
        replies = [failure, failure]
    use_extraction_client(monkeypatch, ScriptedExtractionClient(*replies))
    assert client.post(f"/intake/{query_id}/extract").status_code in (502, 503, 504)
    intake_session.expire_all()
    stored = intake_session.get(ResearchQuery, query_id)
    assert stored.extracted_facts == initial
    assert stored.facts_status == "ready_for_review"
    assert stored.facts_revision == 0
    # Existing candidates remain usable after the failure.
    response = client.put(f"/intake/{query_id}/facts", json={"facts": initial})
    assert response.status_code == 200
    assert response.json()["facts"] == initial


def test_successful_reextraction_replaces_candidates_and_confirmation_uses_new_list(
    client, intake_session, monkeypatch
):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    initial = client.post(f"/intake/{query_id}/extract").json()["facts"]
    fake = ScriptedExtractionClient(
        json.dumps({"facts": ["The user reports a disputed deposit."], "clarifying_questions": []})
    )
    use_extraction_client(monkeypatch, fake)
    response = client.post(f"/intake/{query_id}/extract")
    assert response.status_code == 200
    latest = response.json()["facts"]
    assert len(latest) == 1
    assert latest != initial
    intake_session.expire_all()
    assert intake_session.get(ResearchQuery, query_id).extracted_facts == latest
    # The old second candidate no longer belongs to the current extracted list.
    assert client.put(f"/intake/{query_id}/facts", json={"facts": [initial[1]]}).status_code == 422
    assert client.put(f"/intake/{query_id}/facts", json={"facts": latest}).status_code == 200
    # Confirmed edits cannot be overwritten by another provider call.
    assert client.post(f"/intake/{query_id}/extract").status_code == 409
    assert fake.calls == 1
    intake_session.expire_all()
    assert intake_session.get(ResearchQuery, query_id).confirmed_facts == latest


def test_unconfigured_provider_returns_clear_error_without_creating_facts(
    client, intake_session, monkeypatch
):
    from app.services import extraction

    def unavailable_client():
        raise ModelUnavailableError("PRIVATE_CONFIGURATION_DETAIL")

    monkeypatch.setattr(extraction, "extraction_client", unavailable_client)
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    response = client.post(f"/intake/{query_id}/extract")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_unavailable"
    assert "PRIVATE_CONFIGURATION_DETAIL" not in response.text
    intake_session.expire_all()
    assert intake_session.get(ResearchQuery, query_id).extracted_facts is None

import json

import pytest
from fastapi import HTTPException

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.models.research_query import ResearchQuery
from app.schemas.extraction import DEFAULT_CLARIFYING_QUESTION
from app.services import extraction
from app.services.extraction import extract_facts, extract_intake_facts


class FakeClient:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeSession:
    def __init__(self, query):
        self.query = query
        self.commits = 0

    def execute(self, statement, params=None):
        assert str(statement) == "SELECT app.lock_history_owner(:owner)"
        assert params == {"owner": self.query.user_id}

    def scalar(self, statement):
        return self.query

    def commit(self):
        self.commits += 1


def extract_intake(monkeypatch, client):
    """Runs the service behind POST /intake/{query_id}/extract on one saved request."""
    monkeypatch.setattr(extraction, "extraction_client", lambda: client)
    query = ResearchQuery(
        id="query-1",
        user_id="owner",
        description="A situation description.",
        facts_status="not_extracted",
        urgency_dismissed=False,
    )
    return extract_intake_facts(FakeSession(query), "owner", "query-1")


@pytest.mark.parametrize(
    "description,expected",
    [
        (
            "My landlord kept my $900 deposit after I moved out.",
            ["The user reports that the landlord kept a $900 deposit."],
        ),
        (
            "My employer has not paid me for the 12 hours I worked last Friday.",
            [
                "The user reports working 12 hours last Friday.",
                "The user reports not being paid for those hours.",
            ],
        ),
        (
            'My contract says "30 days notice", but the company cancelled today.',
            [
                'The user reports a contract requiring "30 days notice".',
                "The company reportedly cancelled today.",
            ],
        ),
        (
            "I paid €500.\nThe contractor hasn’t returned my calls.",
            ["The user reports paying €500.", "The contractor reportedly has not returned calls."],
        ),
    ],
    ids=["housing", "employment", "contracts-with-quotes", "unicode-and-newline"],
)
def test_representative_descriptions_and_valid_responses(description, expected):
    # These are controlled replies, not an evaluation of the live model's accuracy.
    client = FakeClient(json.dumps({"facts": expected, "clarifying_questions": []}))
    result = extract_facts(client, description)
    assert result.facts == expected
    assert result.clarifying_questions == []
    assert json.dumps(description) in client.prompts[0]
    assert len(client.prompts) == 1


@pytest.mark.parametrize(
    "invalid",
    [
        "not JSON",
        '{"clarifying_questions":[],"facts":[123]}',
        '{"clarifying_questions":[],"facts":[" "]}',
        '{"clarifying_questions":[],"facts":["A fact"],"extra":true}',
        json.dumps({"facts": ["x" * 501], "clarifying_questions": []}),
        json.dumps({"facts": ["A fact"] * 21, "clarifying_questions": []}),
        json.dumps({"facts": [], "clarifying_questions": ["What happened?"] * 4}),
        '{"facts":["A fact"]}',
    ],
)
def test_invalid_output_retries_once(invalid):
    client = FakeClient(invalid, '{"clarifying_questions":[],"facts":["The user moved out."]}')
    assert extract_facts(client, "The user moved out.").facts[0] == "The user moved out."
    assert len(client.prompts) == 2


def test_invalid_output_twice_returns_clear_error():
    client = FakeClient("bad", "bad")
    with pytest.raises(HTTPException) as error:
        extract_facts(client, "A situation description.")
    assert error.value.status_code == 502
    assert len(client.prompts) == 2


def test_provider_unavailability_is_not_retried():
    client = FakeClient(ModelUnavailableError())
    with pytest.raises(HTTPException) as error:
        extract_facts(client, "A situation description.")
    assert error.value.status_code == 503
    assert error.value.detail == "model_unavailable"
    assert len(client.prompts) == 1


def test_a_refusal_for_the_pace_carries_retry_after():
    # What the pacer raises when a call would wait past its ceiling (app/ai/pacing.py, T-100).
    refusal = ModelUnavailableError("the shared model budget is used up", retry_after=60.5)
    client = FakeClient(refusal)
    with pytest.raises(HTTPException) as error:
        extract_facts(client, "A situation description.")
    assert error.value.status_code == 503
    assert error.value.headers == {"Retry-After": "61"}  # whole seconds, rounded up


def test_timeout_then_success_returns_facts():
    client = FakeClient(
        ModelTimeoutError(),
        '{"facts":["The user moved out."],"clarifying_questions":[]}',
    )
    result = extract_facts(client, "The user moved out.")
    assert result.facts == ["The user moved out."]
    assert len(client.prompts) == 2


@pytest.mark.parametrize(
    "replies,status,code",
    [
        ([ModelTimeoutError(), ModelTimeoutError()], 504, "extraction_timeout"),
        (["bad JSON", ModelTimeoutError()], 504, "extraction_timeout"),
        ([ModelTimeoutError(), "bad JSON"], 502, "extraction_invalid_output"),
        ([ModelTimeoutError(), ModelUnavailableError()], 503, "model_unavailable"),
    ],
)
def test_failed_attempts_share_one_retry_budget(replies, status, code):
    client = FakeClient(*replies)
    with pytest.raises(HTTPException) as error:
        extract_facts(client, "A situation description.")
    assert error.value.status_code == status
    assert error.value.detail == code
    assert len(client.prompts) == 2


def test_no_facts_returns_questions():
    result = extract_facts(
        FakeClient('{"facts":[],"clarifying_questions":["What happened?"]}'),
        "Help with my landlord please.",
    )
    assert result.facts == []
    assert result.clarifying_questions == ["What happened?"]


def test_corrected_retry_can_request_more_detail():
    client = FakeClient("bad JSON", '{"facts":[],"clarifying_questions":["When did this happen?"]}')
    result = extract_facts(client, "Please help with my situation.")
    assert result.facts == []
    assert result.clarifying_questions == ["When did this happen?"]
    assert len(client.prompts) == 2


def test_reply_with_facts_and_questions_keeps_only_the_facts(monkeypatch):
    reply = '{"facts":["The user moved out."],"clarifying_questions":["When did you move out?"]}'
    # Twice, because a retry at temperature 0 would likely get the same reply.
    client = FakeClient(reply, reply)
    response = extract_intake(monkeypatch, client)
    assert response.status == "ready_for_review"
    assert [fact.text for fact in response.facts] == ["The user moved out."]
    assert response.clarifying_questions == []
    assert len(client.prompts) == 1


def test_reply_with_neither_asks_the_server_question(monkeypatch):
    reply = '{"facts":[],"clarifying_questions":[]}'
    client = FakeClient(reply, reply)
    response = extract_intake(monkeypatch, client)
    assert response.status == "needs_detail"
    assert response.facts == []
    assert response.clarifying_questions == [DEFAULT_CLARIFYING_QUESTION]
    assert len(client.prompts) == 1


def test_retry_note_states_the_reply_shape():
    """Shrey's prompt wording of 10/15 (PR #26). His tests expected a reply with both facts
    and questions to be refused and retried; this branch settles such a reply on the facts
    (the two tests above), so the retry here comes from an over-long fact instead."""
    description = "Got bit by an unleashed dog on my morning run. I suffered major injuries and want compensation."
    facts = [
        "The user reports being bitten by an unleashed dog during a morning run.",
        "The user reports major injuries.",
    ]
    client = FakeClient(
        json.dumps({"facts": ["x" * 501], "clarifying_questions": []}),
        json.dumps({"facts": facts, "clarifying_questions": []}),
    )
    result = extract_facts(client, description)
    assert result.facts == facts
    assert result.clarifying_questions == []
    assert len(client.prompts) == 2
    assert "even when additional details are unknown" in client.prompts[0]
    assert (
        "Never populate both facts and clarifying_questions or leave both empty"
        in client.prompts[1]
    )
    assert (
        "Use exactly the fields facts, clarifying_questions, and urgency_flags" in client.prompts[1]
    )

import json

import pytest

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.services.clause_classification import InvalidClassificationReply, classify_batch
from app.services.clause_splitting import split_clauses


class FakeClient:
    def __init__(self, *replies: str | Exception):
        self.replies = iter(replies)
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def batch():
    return split_clauses(
        "1. Renewal. The subscription renews automatically unless cancelled.\n\n"
        "2. Changes. Changes require both parties to sign.\n"
    )


@pytest.fixture
def valid_reply():
    return json.dumps(
        {
            "1": {
                "category": "auto_renewal",
                "reason": 'The phrase "renews automatically" establishes renewal unless cancelled.',
                "quote": "renews automatically",
            },
            "2": {"category": "none", "reason": "", "quote": ""},
        }
    )


def test_valid_reply_needs_only_one_call(batch, valid_reply):
    client = FakeClient(valid_reply)
    result = classify_batch(client, batch)
    assert result["1"].category == "auto_renewal"
    assert result["2"].category == "none"
    assert len(client.prompts) == 1


@pytest.mark.parametrize(
    "bad_reply",
    [
        "not JSON",
        "{}",
        '{"1": {}, "1": {}}',
        json.dumps(
            {
                "1": {
                    "category": "auto_renewal",
                    "reason": 'It says "invented".',
                    "quote": "invented",
                },
                "2": {"category": "none", "reason": "", "quote": ""},
            }
        ),
    ],
)
def test_invalid_reply_gets_one_corrective_retry(batch, valid_reply, bad_reply):
    client = FakeClient(bad_reply, valid_reply)
    result = classify_batch(client, batch)
    assert result["1"].quote == "renews automatically"
    assert len(client.prompts) == 2
    assert client.prompts[1].startswith(client.prompts[0])
    assert "Your previous reply failed validation:" in client.prompts[1]
    assert "exact quote" in client.prompts[1]


def test_two_invalid_replies_raise_without_a_third_call(batch):
    client = FakeClient("{}", "{}")
    with pytest.raises(InvalidClassificationReply):
        classify_batch(client, batch)
    assert len(client.prompts) == 2


@pytest.mark.parametrize("error", [ModelTimeoutError(), ModelUnavailableError()])
def test_provider_failure_passes_through_without_retry(batch, error):
    client = FakeClient(error)
    with pytest.raises(type(error)) as caught:
        classify_batch(client, batch)
    assert caught.value is error
    assert len(client.prompts) == 1


def test_provider_failure_on_retry_passes_through(batch):
    error = ModelTimeoutError()
    client = FakeClient("{}", error)
    with pytest.raises(ModelTimeoutError) as caught:
        classify_batch(client, batch)
    assert caught.value is error
    assert len(client.prompts) == 2


def test_invalid_input_makes_no_model_call():
    client = FakeClient()
    with pytest.raises(ValueError):
        classify_batch(client, [])
    assert client.prompts == []


def test_none_with_explanation_receives_specific_feedback(batch, valid_reply):
    invalid = json.loads(valid_reply)
    invalid["2"]["reason"] = "PRIVATE_RESPONSE_SENTINEL"
    client = FakeClient(json.dumps(invalid), valid_reply)
    assert classify_batch(client, batch)["2"].category == "none"
    retry = client.prompts[1]
    assert "Position 2" in retry
    assert "A none result must have an empty reason and quote." in retry
    assert "untrusted JSON-string data" in retry
    assert "Return the complete corrected batch" in retry


def test_structured_client_keeps_pacing_and_all_categories(monkeypatch):
    from app.ai.purdue_genai import PurdueGenAiClient
    from app.services import clause_classification

    base = PurdueGenAiClient(api_key="test-only", model="fixture", base_url="https://example.com")
    monkeypatch.setattr(clause_classification, "client_from_settings", lambda: base)
    client = clause_classification.classification_client()
    assert client.pacer is base.pacer
    assert client.wait_ceiling is None
    schema = client.output_schema["additionalProperties"]
    assert set(schema["required"]) == {"category", "reason", "quote"}
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]["category"]["enum"]) == {
        "mandatory_arbitration",
        "auto_renewal",
        "unilateral_amendment",
        "liability_waiver",
        "non_compete",
        "none",
    }


@pytest.mark.parametrize("source_has_period", [True, False])
def test_reason_quote_may_include_only_source_punctuation(source_has_period):
    from app.services.clause_classification import validate_batch

    text = "1. The parties require binding arbitration" + ("." if source_has_period else "")
    batch = split_clauses(text)
    reply = json.dumps(
        {
            "1": {
                "category": "mandatory_arbitration",
                "reason": 'Disputes require "binding arbitration."',
                "quote": "binding arbitration",
            }
        }
    )
    if source_has_period:
        assert validate_batch(reply, batch)["1"].category == "mandatory_arbitration"
    else:
        with pytest.raises(InvalidClassificationReply, match="quoted reason"):
            validate_batch(reply, batch)

import pytest
from fastapi import HTTPException

from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.services.extraction import extract_facts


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


def test_extracts_description_and_assigns_server_ids():
    client = FakeClient('{"facts":[" The user reports a $900 deduction. "]}')
    facts = extract_facts(client, "My landlord kept my $900 deposit.")
    assert facts[0].id == "fact-1"
    assert facts[0].text == "The user reports a $900 deduction."
    assert "My landlord kept my $900 deposit." in client.prompts[0]
    assert len(client.prompts) == 1


@pytest.mark.parametrize(
    "invalid",
    ["not JSON", '{"facts":[123]}', '{"facts":[" "]}', '{"facts":["A fact"],"extra":true}'],
)
def test_invalid_output_retries_once(invalid):
    client = FakeClient(invalid, '{"facts":["The user moved out."]}')
    assert extract_facts(client, "The user moved out.")[0].text == "The user moved out."
    assert len(client.prompts) == 2


def test_invalid_output_twice_returns_clear_error():
    client = FakeClient("bad", "bad")
    with pytest.raises(HTTPException) as error:
        extract_facts(client, "A situation description.")
    assert error.value.status_code == 502
    assert len(client.prompts) == 2


@pytest.mark.parametrize(
    "failure,status", [(ModelTimeoutError(), 504), (ModelUnavailableError(), 503)]
)
def test_provider_failure_is_not_retried(failure, status):
    client = FakeClient(failure)
    with pytest.raises(HTTPException) as error:
        extract_facts(client, "A situation description.")
    assert error.value.status_code == status
    assert len(client.prompts) == 1


def test_no_facts_requests_more_detail():
    with pytest.raises(HTTPException) as error:
        extract_facts(FakeClient('{"facts":[]}'), "Help with my landlord please.")
    assert error.value.detail == "description_needs_detail"

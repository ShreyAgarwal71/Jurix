"""Specification of the Purdue GenAI client in app/ai/purdue_genai.py.

urllib's urlopen is replaced in every test, so no test uses the network or a key: the fake
answers with a canned body or raises what urllib would. The settings tests set the values on
the settings object for the test only.
"""

import http.client
import io
import json
import logging
import urllib.error
import urllib.request

import pytest
from pydantic import SecretStr

from app.ai import purdue_genai
from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.ai.purdue_genai import (
    CHAT_PATH,
    DEFAULT_TIMEOUT_SECONDS,
    MAX_OUTPUT_TOKENS,
    TEMPERATURE,
    PurdueGenAiClient,
    client_from_settings,
)

CLIENT = PurdueGenAiClient(
    api_key="test-key", model="test-model", base_url="https://genai.test/api"
)


def chat_reply(
    content: str | None, usage: dict | None = None, finish_reason: str = "stop"
) -> bytes:
    """A non-streaming reply in the shape of the guide's example."""
    body: dict = {
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ]
    }
    if usage is not None:
        body["usage"] = usage
    return json.dumps(body).encode("utf-8")


def stub_urlopen(monkeypatch: pytest.MonkeyPatch, outcome: bytes | BaseException) -> list:
    """Replace urlopen so that it returns `outcome` as the body, or raises it; return the calls."""
    calls: list[tuple[urllib.request.Request, float | None]] = []

    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> io.BytesIO:
        calls.append((request, timeout))
        if isinstance(outcome, BaseException):
            raise outcome
        return io.BytesIO(outcome)  # readable and a context manager, like the real response

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return calls


def test_generate_posts_one_chat_request_with_the_key_and_returns_the_text(monkeypatch):
    calls = stub_urlopen(monkeypatch, chat_reply("A landlord must give notice."))

    assert CLIENT.generate("What must a landlord do?") == "A landlord must give notice."

    [(request, timeout)] = calls
    assert request.full_url == "https://genai.test/api" + CHAT_PATH
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer test-key"
    # urllib stores header names with str.capitalize(), so "Content-Type" would return None.
    assert request.get_header("Content-type") == "application/json"
    assert timeout == DEFAULT_TIMEOUT_SECONDS
    assert json.loads(request.data) == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "What must a landlord do?"}],
        "stream": False,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_OUTPUT_TOKENS,
    }


@pytest.mark.parametrize("backend", ["vllm", "ollama"])
def test_structured_output_attaches_schema(monkeypatch, backend):
    from dataclasses import replace

    schema = {
        "type": "object",
        "properties": {"facts": {"type": "array", "items": {"type": "string"}}},
    }
    calls = stub_urlopen(monkeypatch, chat_reply('{"facts":[]}'))
    replace(CLIENT, output_schema=schema, structured_backend=backend).generate(
        "Extract facts as JSON."
    )
    body = json.loads(calls[0][0].data)
    if backend == "ollama":
        assert body["format"] == schema
        assert "response_format" not in body
    else:
        assert body["response_format"]["json_schema"]["schema"] == schema
        assert "format" not in body


def test_generate_logs_the_numbers_and_never_the_text(monkeypatch, caplog):
    stub_urlopen(
        monkeypatch, chat_reply("PRIVATE REPLY", {"prompt_tokens": 15, "completion_tokens": 7})
    )

    with caplog.at_level(logging.INFO, logger="app.ai.purdue_genai"):
        CLIENT.generate("PRIVATE PROMPT")

    [message] = caplog.messages
    assert message.startswith("GenAI test-model answered in ")
    assert message.endswith(": 15 prompt tokens, 7 completion tokens")
    assert "PRIVATE" not in caplog.text


@pytest.mark.parametrize(
    ("outcome", "error", "mentions"),
    [
        (b"null", ModelUnavailableError, "no reply text"),
        (b'{"detail": "Not Found"}', ModelUnavailableError, "no reply text"),
        (b'{"choices": []}', ModelUnavailableError, "no reply text"),
        (chat_reply(None), ModelUnavailableError, "no reply text"),
        (
            chat_reply('{"sentences": [{"sen', finish_reason="length"),
            ModelUnavailableError,
            "cut off",
        ),
        (b"<html>maintenance</html>", ModelUnavailableError, "not JSON"),
        (b"caf\xe9", ModelUnavailableError, "not JSON"),  # not even UTF-8 text
        (urllib.error.HTTPError("u", 401, "Unauthorized", {}, None), ModelUnavailableError, "401"),
        (urllib.error.HTTPError("u", 429, "Too Many", {}, None), ModelUnavailableError, "429"),
        (urllib.error.HTTPError("u", 503, "Unavailable", {}, None), ModelUnavailableError, "503"),
        (
            urllib.error.URLError(ConnectionRefusedError(61, "refused")),
            ModelUnavailableError,
            "reached",
        ),
        (http.client.RemoteDisconnected("closed"), ModelUnavailableError, "RemoteDisconnected"),
        (http.client.IncompleteRead(b"", 10), ModelUnavailableError, "IncompleteRead"),
        (ConnectionResetError(54, "reset"), ModelUnavailableError, "ConnectionResetError"),
        (urllib.error.URLError(TimeoutError("timed out")), ModelTimeoutError, "10 seconds"),
        (TimeoutError("timed out"), ModelTimeoutError, "10 seconds"),
    ],
)
def test_generate_turns_every_failure_into_one_of_the_two_errors(
    monkeypatch, outcome, error, mentions
):
    calls = stub_urlopen(monkeypatch, outcome)

    with pytest.raises(error) as caught:
        CLIENT.generate("What must a landlord do?")

    assert mentions in str(caught.value)
    assert "maintenance" not in str(caught.value)
    # Whatever urllib raised stays out of tracebacks (a cut-off reply raises with no context).
    assert caught.value.__context__ is None or caught.value.__suppress_context__ is True
    assert len(calls) == 1  # never a retry


def test_the_key_never_shows_in_the_clients_repr():
    assert "test-key" not in repr(CLIENT)
    assert "test-model" in repr(CLIENT)


def test_the_time_limit_is_the_clients_to_set(monkeypatch):
    calls = stub_urlopen(monkeypatch, chat_reply("OK"))
    client = PurdueGenAiClient(
        api_key="k", model="m", base_url="https://genai.test/api", timeout_seconds=2.5
    )

    client.generate("Reply with OK.")

    assert calls[0][1] == 2.5


@pytest.mark.parametrize(
    "answer",
    [" Housing.\n", '"housing"', "**Housing**", "`housing`", "<think>\nhmm\n</think>\nhousing"],
)
def test_classify_returns_the_label_the_model_picked(monkeypatch, answer):
    calls = stub_urlopen(monkeypatch, chat_reply(answer))

    assert CLIENT.classify("My landlord kept my deposit.", ["housing", "employment"]) == "housing"

    prompt = json.loads(calls[0][0].data)["messages"][0]["content"]
    assert "Labels: housing, employment" in prompt
    assert "<text>\nMy landlord kept my deposit.\n</text>" in prompt


def test_classify_rejects_an_answer_that_is_no_label(monkeypatch):
    stub_urlopen(monkeypatch, chat_reply("Neither applies."))

    with pytest.raises(ValueError, match="one of the labels"):
        CLIENT.classify("My landlord kept my deposit.", ["housing", "employment"])


@pytest.mark.parametrize(("key", "model"), [("", "some-model"), ("some-key", ""), ("  ", "m")])
def test_client_from_settings_needs_a_key_and_a_model(monkeypatch, key, model):
    monkeypatch.setattr(purdue_genai.settings, "genai_api_key", SecretStr(key))
    monkeypatch.setattr(purdue_genai.settings, "genai_model", model)

    with pytest.raises(ModelUnavailableError, match="GENAI_API_KEY and GENAI_MODEL"):
        client_from_settings()


def test_client_from_settings_reads_the_three_settings_and_trims_them(monkeypatch):
    # Spaces, a line break or a trailing slash copied with a value would break the request.
    monkeypatch.setattr(purdue_genai.settings, "genai_api_key", SecretStr("settings-key\n"))
    monkeypatch.setattr(purdue_genai.settings, "genai_model", " settings-model ")
    monkeypatch.setattr(purdue_genai.settings, "genai_base_url", "https://genai.test/api/")

    client = client_from_settings()

    assert client == PurdueGenAiClient(
        api_key="settings-key", model="settings-model", base_url="https://genai.test/api"
    )
    assert client.timeout_seconds == DEFAULT_TIMEOUT_SECONDS

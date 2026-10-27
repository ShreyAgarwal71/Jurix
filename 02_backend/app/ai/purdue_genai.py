"""The Purdue GenAI implementation of AiClient (app/ai/client.py).

GenAI Studio serves open-weight models behind an OpenAI-style chat endpoint. Facts from its
guide (https://docs.rcac.purdue.edu/services/genai/api/, read 2026-10-05):
- POST {base_url}/chat/completions with a Bearer key; the reply's text is
  choices[0].message.content. GET {base_url}/models lists the models the key may use.
- 20 requests a minute per user, concurrent and sequential alike. Over the limit the service
  may answer with JSON null instead of an error status.
- Two serving backends, vLLM and Ollama, ask for structured output differently. Extraction
  supplies output_schema and structured_backend; other callers keep prompt-only output.

Try it from 02_backend, with GENAI_API_KEY and GENAI_MODEL set in .env:
    uv run python -m app.ai.purdue_genai "Say hello in one sentence."

What a reader must know:
- One request per call and never a retry. Callers decide what a failure means: the contract
  gives malformed output one retry, and reports a provider failure as 503 or 504.
- Every call first waits its turn in the app's one pace (app/ai/pacing.py, T-100). A 429 or a
  null reply is ModelRateLimitedError: the refused call still fails, and the pace holds every
  later call for the seconds the service asked (RATE_LIMIT_HOLD_SECONDS when it did not say).
- A reply cut off at MAX_OUTPUT_TOKENS is an error, not a reply: the same prompt would be cut
  off again, so a caller's retry would only spend the quota. A reasoning model's thinking
  counts against the limit.
- Nothing from a prompt or a reply is logged, only the model, the seconds and the token counts.
"""

import http.client
import json
import logging
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

from app.ai.client import ModelRateLimitedError, ModelTimeoutError, ModelUnavailableError
from app.ai.pacing import MAX_WAIT_SECONDS, PACER, Pacer
from app.core.config import settings

log = logging.getLogger(__name__)

CHAT_PATH = "/chat/completions"
# The contract's budget for one model attempt: "Use 10 seconds per model attempt initially".
# urlopen applies it to each wait on the socket, not to the whole call; the reply is not
# streamed, so the wait for its first byte is the whole generation. The name lookup is not
# covered and connecting gets its own limit, so a call can run a little past it.
DEFAULT_TIMEOUT_SECONDS = 10.0
# Enough for a 200-word JSON answer, which is about 400 tokens, with room to spare: on the T-35
# fixture prompt, gemma4:26b-a4b used 221 completion tokens (live survey, 2026-10-05). A
# reasoning model's thinking counts against the limit too; gpt-oss:120b used up to 1,694 there.
MAX_OUTPUT_TOKENS = 1024
# Deterministic answers: the same facts and passages give the same explanation.
TEMPERATURE = 0
# How long a refusal for the rate limit holds every later call when the service does not say:
# the guide's limit is per minute, so a minute later every earlier call has left its window.
RATE_LIMIT_HOLD_SECONDS = 60.0


@dataclass(frozen=True)
class PurdueGenAiClient:
    """Calls one model of Purdue GenAI. client_from_settings() builds the one .env describes."""

    api_key: str = field(repr=False)  # never in a repr, a debugger line or a log
    model: str
    base_url: str  # settings.genai_base_url; app/core/config.py holds the default
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    output_schema: dict | None = None
    structured_backend: str = "vllm"
    # The one pace of the process; dataclasses.replace keeps it, so every copy shares it.
    pacer: Pacer = field(default=PACER, repr=False)
    # A call that would wait longer than this for its turn is refused instead (its caller's 503);
    # None for a job, which waits as long as it takes.
    wait_ceiling: float | None = MAX_WAIT_SECONDS

    def generate(self, prompt: str) -> str:
        """The model's reply to `prompt`, sent as one user message with no system prompt."""
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "temperature": TEMPERATURE,
            "max_tokens": MAX_OUTPUT_TOKENS,
        }
        if self.output_schema is not None:
            if self.structured_backend == "ollama":
                body["format"] = self.output_schema
            else:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "extracted_facts", "schema": self.output_schema},
                }
        # The turn comes first, outside the timed part: the wait is no part of the model's time.
        waited = self.pacer.acquire(self.wait_ceiling)
        started = time.monotonic()
        try:
            reply = post_json(self.base_url + CHAT_PATH, self.api_key, body, self.timeout_seconds)
            content = reply_content(reply)
        except ModelRateLimitedError as error:
            # This call is lost (its caller's 503); the calls after it wait as the service asked.
            self.pacer.hold(error.retry_after)
            raise
        usage = reply.get("usage") or {}
        log.info(
            "GenAI %s answered in %.1f s after a %.1f s wait: %s prompt tokens, "
            "%s completion tokens",
            self.model,
            time.monotonic() - started,
            waited,
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )
        return content

    def classify(self, text: str, labels: list[str]) -> str:
        """The one of `labels` the model picks for `text`; ValueError if it picks none."""
        # A reasoning model may think first, inside <think>...</think>; keep what follows.
        reply = self.generate(classify_prompt(text, labels)).rpartition("</think>")[2]
        # Models wrap a one-word answer in quotes, backticks or bold, or end it with a period.
        answer = reply.strip().strip("\"'`*.").lower()
        for label in labels:
            if answer == label.lower():
                return label
        raise ValueError("the model did not answer with one of the labels")


def classify_prompt(text: str, labels: list[str]) -> str:
    return (
        "Which one of these labels fits the text best? Reply with that label and nothing else.\n"
        f"Labels: {', '.join(labels)}\n\n<text>\n{text}\n</text>"
    )


def client_from_settings() -> PurdueGenAiClient:
    """The client that .env describes.

    A missing key or model is a ModelUnavailableError, so that a laptop without them answers
    503 instead of crashing.
    """
    # Spaces or a line break copied around the key or the model would make the service refuse
    # them; a value that is only whitespace counts as missing.
    api_key = settings.genai_api_key.get_secret_value().strip()
    model = settings.genai_model.strip()
    if not api_key or not model:
        raise ModelUnavailableError("GENAI_API_KEY and GENAI_MODEL must be set in .env")
    # A base URL copied with a trailing slash would put a double slash into the request path.
    base_url = settings.genai_base_url.strip().rstrip("/")
    return PurdueGenAiClient(api_key=api_key, model=model, base_url=base_url)


# --- The HTTP request ----------------------------------------------------------------------------


def post_json(url: str, api_key: str, body: dict, timeout_seconds: float) -> Any:
    """POST `body` as JSON with the key; return the decoded reply, whatever JSON value it is.

    Every failure the service can produce becomes one of the two AiClient errors, raised
    `from None` so that urllib's own errors stay out of tracebacks. urllib wraps only failures
    of sending the request in URLError; a connection that breaks while the reply is read
    raises its own OSError or http.client error, which the last clauses catch.
    """
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        message = f"the model service answered HTTP {error.code}"
        if error.code == 429:
            # Over the rate limit. headers is None on an error built without any.
            retry_after = retry_after_seconds((error.headers or {}).get("Retry-After"))
            raise ModelRateLimitedError(message, retry_after) from None
        raise ModelUnavailableError(message) from None
    except urllib.error.URLError as error:
        # A timeout while connecting arrives wrapped in URLError; one while reading does not.
        if isinstance(error.reason, TimeoutError):
            raise ModelTimeoutError(timeout_message(timeout_seconds)) from None
        raise ModelUnavailableError(
            f"the model service could not be reached: {error.reason}"
        ) from None
    except TimeoutError:
        raise ModelTimeoutError(timeout_message(timeout_seconds)) from None
    except (OSError, http.client.HTTPException) as error:
        # The connection broke after the request was sent: reset, closed early, cut mid-reply.
        # The class name, not the text: a bad status line's text is whatever the server sent.
        raise ModelUnavailableError(
            f"the connection to the model service broke ({type(error).__name__})"
        ) from None
    except ValueError:
        # JSONDecodeError, or UnicodeDecodeError for a body that is not even UTF-8 text. A key
        # that cannot be a header (a curly quote or a line break in it) lands here too, before
        # anything is sent; its message would quote the key, so it is not passed on.
        raise ModelUnavailableError("the model service sent a reply that is not JSON") from None


def timeout_message(timeout_seconds: float) -> str:
    return f"the model did not answer within {timeout_seconds:g} seconds"


def retry_after_seconds(value: str | None) -> float:
    """The seconds a 429's Retry-After header asks for: a whole number of seconds, or an HTTP
    date. RATE_LIMIT_HOLD_SECONDS when the header is missing or unreadable ("1.5" is neither
    form). Kept between 0 and MAX_WAIT_SECONDS, so a wrong header cannot stop every call for a
    day.
    """
    if not value:
        return RATE_LIMIT_HOLD_SECONDS
    try:
        seconds = float(int(value))
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
        except ValueError:  # text that is no date
            return RATE_LIMIT_HOLD_SECONDS
        if when.tzinfo is None:  # a date written with "-0000" comes back without a zone
            when = when.replace(tzinfo=UTC)
        seconds = (when - datetime.now(UTC)).total_seconds()
    return min(max(seconds, 0.0), MAX_WAIT_SECONDS)


def reply_content(reply: Any) -> str:
    """The text of the model's message, or ModelUnavailableError when the reply holds none.

    Over the rate limit the service may answer null instead of an error status (the guide):
    that is ModelRateLimitedError, so that the pace holds the calls after it. Other shapes are
    checked before they are read. A reply cut off at the token limit is refused too: when the
    limit hits during a reasoning model's thinking there is no text at all, and when it hits
    later the JSON is truncated; either way the same prompt would be cut again.
    """
    if reply is None:
        raise ModelRateLimitedError(
            "the model service sent no reply text (over the rate limit)", RATE_LIMIT_HOLD_SECONDS
        )
    try:
        choice = reply["choices"][0]
        content = choice["message"]["content"]
    except (TypeError, KeyError, IndexError):
        raise ModelUnavailableError(
            "the model service sent no reply text (an unexpected reply)"
        ) from None
    if choice.get("finish_reason") == "length":
        raise ModelUnavailableError(f"the reply was cut off at {MAX_OUTPUT_TOKENS} tokens")
    if not isinstance(content, str):
        raise ModelUnavailableError("the model service sent no reply text")
    return content


if __name__ == "__main__":
    # A smoke check of the key and the model in .env; prints the reply, or why there is none.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        client = client_from_settings()
        print(client.generate(" ".join(sys.argv[1:]) or "Say hello in one sentence."))
    except (ModelUnavailableError, ModelTimeoutError) as error:
        sys.exit(
            f"{error}. Check GENAI_API_KEY and GENAI_MODEL ({settings.genai_base_url}/models "
            "lists the models the key may use)."
        )

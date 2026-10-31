from typing import Protocol


class ModelUnavailableError(Exception):
    """The model service could not be used: no key or model configured, a connection failure,
    an error status (401 a bad key, 429 over the rate limit, 5xx), a reply with no text (over
    the limit the service may answer null), a reply cut off at the token limit, or a wait for
    the app's own pace that would pass the caller's ceiling (app/ai/pacing.py). The API reports
    it as 503 model_unavailable. retry_after is the seconds until a call may be worth trying
    again, when the cause says so (the pace's valve, a provider refusal); the API sends it as
    the 503's Retry-After header (app/core/errors.py, retry_after_headers).
    """

    def __init__(self, message: str = "", retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ModelRateLimitedError(ModelUnavailableError):
    """The model service refused a call for the rate limit: HTTP 429, or a JSON null reply.
    retry_after is the seconds to hold every later call (app/ai/pacing.py, Pacer.hold). It is a
    ModelUnavailableError, so every caller still reports the refused call as 503.
    """

    def __init__(self, message: str, retry_after: float) -> None:
        super().__init__(message, retry_after)


class ModelTimeoutError(Exception):
    """The model did not answer within the time limit. The API reports it as 504."""


class AiClient(Protocol):
    """The single seam to the model provider. Nothing else should call a provider directly.

    Embeddings are not part of this interface: they run locally, see app/ai/embeddings.py.
    A client raises ModelTimeoutError and ModelUnavailableError, never a provider's own errors,
    and never retries on its own: callers decide (the contract gives malformed output one
    retry, and reports a provider failure as 503 or 504). classify raises ValueError when the
    model's answer is none of the labels.
    """

    def generate(self, prompt: str) -> str: ...

    def classify(self, text: str, labels: list[str]) -> str: ...

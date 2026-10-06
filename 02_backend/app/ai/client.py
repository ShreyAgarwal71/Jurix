from typing import Protocol


class ModelUnavailableError(Exception):
    """The model service could not be used: no key or model configured, a connection failure,
    an error status (401 a bad key, 429 over the rate limit, 5xx), a reply with no text (over
    the limit the service may answer null), or a reply cut off at the token limit. The API
    reports it as 503 model_unavailable.
    """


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

from typing import Protocol


class AiClient(Protocol):
    """The single seam to the model provider. Nothing else should call a provider directly.

    Embeddings are not part of this interface: they run locally, see app/ai/embeddings.py.
    """

    def generate(self, prompt: str) -> str: ...

    def classify(self, text: str, labels: list[str]) -> str: ...

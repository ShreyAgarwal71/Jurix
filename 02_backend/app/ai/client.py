from typing import Protocol


class AiClient(Protocol):
    """The single seam to the model provider. Nothing else should call a provider directly."""

    def embed(self, text: str) -> list[float]: ...

    def generate(self, prompt: str) -> str: ...

    def classify(self, text: str, labels: list[str]) -> str: ...

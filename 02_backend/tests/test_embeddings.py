import pytest

from app.ai.embeddings import (
    EMBEDDING_DIM,
    MAX_CHUNK_TOKENS,
    count_tokens,
    embed_passages,
    embed_query,
)


def test_vectors_match_declared_dimension():
    passages = embed_passages(["The landlord must return the security deposit."])

    assert len(passages[0]) == EMBEDDING_DIM
    assert len(embed_query("Can my landlord keep my deposit?")) == EMBEDDING_DIM


def test_count_tokens_is_not_capped_at_model_limit():
    assert count_tokens("deposit " * 2000) > 512


def test_oversized_chunk_is_rejected_instead_of_truncated():
    too_long = "deposit " * (MAX_CHUNK_TOKENS + 50)

    with pytest.raises(ValueError, match="Split it first"):
        embed_passages([too_long])


def test_related_text_scores_higher_than_unrelated_text():
    query = embed_query("Can my landlord keep my security deposit?")
    related, unrelated = embed_passages(
        [
            "A landlord shall return the tenant's security deposit within 45 days.",
            "The speed limit in a school zone is twenty miles per hour.",
        ]
    )

    def similarity(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b, strict=True))

    assert similarity(query, related) > similarity(query, unrelated)

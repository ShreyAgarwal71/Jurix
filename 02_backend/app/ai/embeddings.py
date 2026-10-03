"""Shared text embeddings for the law corpus.

Every chunk table and every search query must go through this module, so that all vectors
come from the same model and are comparable. Changing EMBEDDING_MODEL means re-embedding
the whole corpus.
"""

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from fastembed import TextEmbedding
from tokenizers import Tokenizer

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
# Declare vector columns as Vector(EMBEDDING_DIM).
EMBEDDING_DIM = 384
# The model reads at most 512 tokens and silently drops the rest, so chunkers must keep
# count_tokens(chunk) <= MAX_CHUNK_TOKENS. Count the exact text you embed, headings included.
MAX_CHUNK_TOKENS = 500
# fastembed defaults to the OS temp dir, which gets purged; keep the downloaded model.
MODEL_CACHE_DIR = Path.home() / ".cache" / "fastembed"


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    return TextEmbedding(EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE_DIR))


@lru_cache(maxsize=1)
def _tokenizer() -> Tokenizer:
    # The model's own tokenizer truncates at 512, so count with an untruncated copy.
    tokenizer = Tokenizer.from_str(_model().model.tokenizer.to_str())
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return tokenizer


def count_tokens(text: str) -> int:
    """Number of tokens the embedding model sees for `text`, including its special tokens."""
    return len(_tokenizer().encode(text).ids)


def embed_passages(texts: Sequence[str]) -> list[list[float]]:
    """Embed corpus chunks for storage. Raises if a chunk is too long to embed in full."""
    texts = list(texts)
    for encoding in _tokenizer().encode_batch(texts):
        tokens = len(encoding.ids)
        if tokens > MAX_CHUNK_TOKENS:
            raise ValueError(
                f"Chunk has {tokens} tokens; the limit is {MAX_CHUNK_TOKENS}. Split it first."
            )
    return [vector.tolist() for vector in _model().embed(texts)]


def embed_query(query: str) -> list[float]:
    """Embed a search query for comparison against stored chunk vectors."""
    return next(iter(_model().embed([query]))).tolist()

# Import every model here so Alembic autogenerate can see it.
from app.models.corpus_run import CorpusRun
from app.models.statute_chunk import StatuteChunk

__all__ = ["CorpusRun", "StatuteChunk"]

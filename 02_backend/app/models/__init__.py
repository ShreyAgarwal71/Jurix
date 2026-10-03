# Import every model here so Alembic autogenerate can see it.
from app.models.corpus_run import CorpusRun
from app.models.research_query import ResearchQuery

__all__ = ["CorpusRun", "ResearchQuery"]

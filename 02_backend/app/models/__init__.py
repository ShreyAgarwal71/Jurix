# Import every model here so Alembic autogenerate can see it.
from app.models.case_law_chunk import CaseLawChunk
from app.models.corpus_run import CorpusRun
from app.models.research_query import ResearchQuery
from app.models.statute_chunk import StatuteChunk
from app.models.user import User

__all__ = ["CaseLawChunk", "CorpusRun", "ResearchQuery", "StatuteChunk", "User"]

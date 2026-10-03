# Import every model here so Alembic autogenerate can see it.
from app.models.corpus_run import CorpusRun
from app.models.user import User

__all__ = ["CorpusRun", "User"]

# Import every model here so Alembic autogenerate can see it.
from app.models.account_deletion import AccountDeletion
from app.models.answer import Answer
from app.models.case_law_chunk import CaseLawChunk
from app.models.clause import Clause
from app.models.clause_explanation import ClauseExplanation
from app.models.clause_law_lookup import ClauseLawLookup
from app.models.clause_question import ClauseQuestion
from app.models.clause_risk import ClauseClassification, ClauseRisk
from app.models.corpus_run import CorpusRun
from app.models.documents import Document
from app.models.evaluation_run import EvaluationRun
from app.models.feedback import Feedback
from app.models.glossary_term import GlossaryTerm
from app.models.history_deletion import HistoryDeletion
from app.models.legal_aid import LegalAidOrganization
from app.models.matter import Matter
from app.models.matter_item import MatterItem
from app.models.matter_note import MatterNote
from app.models.operation import Operation
from app.models.problem_report import ProblemReport
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.models.statute_chunk import StatuteChunk
from app.models.terms import TermsAcceptance, TermsVersion
from app.models.user import User

__all__ = [
    "AccountDeletion",
    "Answer",
    "CaseLawChunk",
    "Clause",
    "ClauseClassification",
    "ClauseExplanation",
    "ClauseLawLookup",
    "ClauseQuestion",
    "ClauseRisk",
    "CorpusRun",
    "Document",
    "EvaluationRun",
    "Feedback",
    "GlossaryTerm",
    "HistoryDeletion",
    "LegalAidOrganization",
    "Matter",
    "MatterItem",
    "MatterNote",
    "Operation",
    "ProblemReport",
    "ResearchQuery",
    "Retrieval",
    "StatuteChunk",
    "TermsAcceptance",
    "TermsVersion",
    "User",
]

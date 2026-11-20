import datetime as dt
from typing import Literal

from pydantic import BaseModel


class CaseLawDetails(BaseModel):
    court: str
    court_name: str
    docket_number: str


class StatuteDetails(BaseModel):
    code_title: str
    title_name: str
    section: str
    history: str


class CorpusInfo(BaseModel):
    source_name: str | None  # the court or the code: source_name() in app/services/sources.py
    last_refreshed: dt.datetime | None  # None when no qualifying run is recorded
    # "release point 119-138 (November 3, 2026)", shown as "Current through <label>";
    # current_through() in app/services/sources.py. None when unknown.
    current_through: str | None


class PassageLocation(BaseModel):
    # Code-point offsets into full_text: full_text[start_char:end_char] is the passage.
    start_char: int
    end_char: int


class SourceResponse(BaseModel):
    id: int
    source_type: Literal["statute", "case_law"]
    title: str
    citation: str
    jurisdiction: str
    source_url: str
    # decision_date for opinions; effective_date for statutes, which is None when the source
    # states no date. None never means "in force today".
    date: dt.date | None
    date_kind: Literal["decision_date", "effective_date"]
    full_text: str
    chunk_count: int
    case_law: CaseLawDetails | None = None
    statute: StatuteDetails | None = None
    corpus: CorpusInfo
    retrieval_id: str | None = None
    cited_passage: str | None = None
    full_text_available: bool = True
    # The passage that the stored search or clause question named in the request holds for
    # this source (T-135), and where it sits in full_text; None without such a context, and the
    # location None when today's text no longer holds the passage word for word.
    source_excerpt: str | None = None
    passage_location: PassageLocation | None = None

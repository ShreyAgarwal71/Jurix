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

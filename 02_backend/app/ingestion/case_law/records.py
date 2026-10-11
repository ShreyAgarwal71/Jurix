# Data classes shared by the case-law code.
# courtlistener.py builds Opinions, chunker.py splits them into CaseLawChunks.

from dataclasses import dataclass
from datetime import date

# reasons an opinion gets skipped (keys in the `skipped` counter)
MALFORMED = "malformed"  # missing case name or date, or no opinion attached
NO_TEXT = "no_text"
NO_CITATION = "no_citation"  # no reporter citation AND no docket number
DUPLICATE = "duplicate"


# A court we pull opinions from.
# Input: id, name, jurisdiction (the API contract's codes, same as statute_chunks:
#        "US-IN" Indiana, "US-FED" federal)
# Output: a Court, attached to every Opinion from that court
# Used in: COURTS below, courtlistener.py
@dataclass(frozen=True)
class Court:
    id: str  # CourtListener's id, e.g. "indctapp"
    name: str
    jurisdiction: str


# The courts we ingest by default, looked up by CourtListener id.
COURTS = {
    "ind": Court("ind", "Indiana Supreme Court", "US-IN"),
    "indctapp": Court("indctapp", "Indiana Court of Appeals", "US-IN"),
}


# One court opinion. The text is stored as a list of paragraphs so the chunker
# can split between paragraphs instead of in the middle of a sentence.
# Input: the fields below, filled in from the CourtListener API
# Output: an Opinion, ready to be split into chunks
# Used in: built in courtlistener.py, chunked in chunker.py
@dataclass
class Opinion:
    external_id: str  # CourtListener's opinion id
    court: Court
    case_name: str
    # Reporter citation if there is one ("113 N.E.3d 611"). Newer opinions don't have one
    # yet, so we build it from the docket number instead:
    # "Aegean LLC v. Taggart Insurance Center Inc., No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)"
    citation: str
    docket_number: str  # empty string if there isn't one
    decision_date: date
    source_url: str  # link to the opinion on courtlistener.com
    paragraphs: list[str]

    # Joins the paragraphs back into one string.
    # Input: none
    # Output: the full text, with a blank line between paragraphs
    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


# One piece of an opinion, small enough to embed.
# Input: opinion (the one it came from), chunk_index (its position: 0, 1, 2...), text
# Output: a chunk that gets embedded and saved as one row in case_law_chunks
# Used in: built in chunker.py, saved in ingest.py
@dataclass(frozen=True)
class CaseLawChunk:
    opinion: Opinion
    chunk_index: int
    text: str

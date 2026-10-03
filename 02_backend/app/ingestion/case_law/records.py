"""Records shared by the case-law fetcher, chunker, and ingestion.

The fetcher (courtlistener.py) turns one CourtListener opinion into an Opinion. Its text is kept
as a list of paragraphs in reading order, so that the chunker can cut a long opinion between
paragraphs instead of mid-sentence.
"""

from dataclasses import dataclass
from datetime import date

# Why the fetcher left an opinion out, as keys of the `skipped` counter the fetcher and the
# ingestion fill. Shared here so the modules cannot drift apart in spelling.
MALFORMED = "malformed"  # no case name, no filing date, or no opinion attached to the case
NO_TEXT = "no_text"  # the opinion has no text in any field CourtListener serves
NO_CITATION = "no_citation"  # neither a reporter citation nor a docket number to cite it by
DUPLICATE = "duplicate"  # an opinion whose id already came earlier in the same run


@dataclass(frozen=True)
class Court:
    """A court whose opinions Jurix ingests."""

    id: str  # CourtListener's court id, e.g. "indctapp"
    name: str  # "Indiana Court of Appeals"
    jurisdiction: str  # the same codes as law.statute_chunks: "IN" for Indiana, "US" for federal


# The courts the ingestion fetches by default, by CourtListener id.
COURTS = {
    court.id: court
    for court in (
        Court("ind", "Indiana Supreme Court", "IN"),
        Court("indctapp", "Indiana Court of Appeals", "IN"),
    )
}


@dataclass
class Opinion:
    """One court opinion, as published by CourtListener."""

    external_id: str  # CourtListener's opinion id, e.g. "11062224"
    court: Court
    case_name: str  # "Lisa Livingston v. State of Indiana"
    # A reporter citation ("113 N.E.3d 611") when CourtListener has one; otherwise a citation
    # built from the docket number ("Aegean LLC v. ..., No. 24A-PL-2270 (Ind. Ct. App. May 30,
    # 2025)"), because recent opinions are not in a reporter yet.
    citation: str
    docket_number: str  # "24A-PL-2270"; "" when CourtListener gives none
    decision_date: date  # the date the opinion was filed
    source_url: str  # the opinion's page on courtlistener.com
    paragraphs: list[str]  # the opinion's text, one paragraph per item, in reading order

    @property
    def text(self) -> str:
        """The opinion body: paragraphs separated by blank lines."""
        return "\n\n".join(self.paragraphs)


@dataclass(frozen=True)
class CaseLawChunk:
    """A run of consecutive paragraphs of one opinion, small enough to embed. Built by the
    case-law chunker."""

    opinion: Opinion
    chunk_index: int  # 0, 1, ... in reading order
    text: str

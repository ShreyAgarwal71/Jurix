"""Records shared by every statute source (the federal U.S. Code and the state codes).

A parser turns one codified section into a StatuteSection. Its text is kept as a list of Units,
the numbered pieces of the section ((a), (a)(1), ...) in reading order, so that the chunker can
cut a long section at structural boundaries and give each chunk the text that introduces it.
"""

import re
from dataclasses import dataclass
from datetime import date

# Why a parser left a section out, as keys of the `skipped` counter every parser and the
# ingestion fill. Shared here so the three modules cannot drift apart in spelling.
NON_OPERATIVE = "non_operative"  # a stub left by repeal, expiry, transfer, etc.
MALFORMED = "malformed"  # no identifier, empty body, or text the chunker cannot cut
FUTURE_VERSION = "future_version"  # a version of a section not yet in force on the run date
EXPIRED_VERSION = "expired_version"  # a version no longer in force on the run date
DUPLICATE = "duplicate"  # a section whose key already came earlier in the same run

# How both parsers write a table row into plain text: cells separated by this.
TABLE_CELL_SEPARATOR = " | "
WHITESPACE_RUN = re.compile(r"\s+")


def normalise(text: str) -> str:
    """`text` with each whitespace run, line breaks and no-break spaces included, one space."""
    return " ".join(text.split())


@dataclass(frozen=True)
class Unit:
    """One numbered piece of a section's text, such as subsection (a) or paragraph (a)(1).

    label: full structural path, e.g. "(a)(1)"; "" for text directly under the section. It is
        metadata and is not part of `text`.
    text: the words to store and embed. It starts with the unit's own number, e.g.
        "(1) treat such Member as ...".
    lead_in: the text that introduces this unit, so that a chunk that starts here still reads
        as a sentence: the section's chapeau, if one comes before it, then the text of each
        enclosing numbered unit, joined by spaces. "" when nothing introduces it.
    """

    label: str
    text: str
    lead_in: str


@dataclass
class StatuteSection:
    """One section of a code, as published by its official source."""

    jurisdiction: str  # "US-FED" for the U.S. Code, "US-IN" for the Indiana Code
    external_id: str  # the source's identifier, verbatim, e.g. "/us/usc/t4/s113"
    code_title: str  # "4"
    title_name: str  # "FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES"
    section: str  # "113", "1320a-7b" (ASCII hyphen)
    citation: str  # "4 U.S.C. § 113"
    heading: str  # "Residence of Members of Congress for State income tax laws"
    units: list[Unit]
    history: str  # enactment and amendment credits as published, e.g. "(Added Pub. L. 95–67, ...)"
    effective_date: date | None  # None when the source gives no date for the section
    source_url: str  # official web page for the section

    @property
    def text(self) -> str:
        """The section body: each unit's text on its own line."""
        return "\n".join(unit.text for unit in self.units)


@dataclass(frozen=True)
class StatuteChunk:
    """A piece of one section, small enough to embed. Built by the statute chunker."""

    section: StatuteSection
    chunk_index: int
    text: str
    lead_in: str

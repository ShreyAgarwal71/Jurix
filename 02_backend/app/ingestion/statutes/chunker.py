"""Split parsed statute sections into chunks small enough for the embedding model.

Input: a StatuteSection from a statute parser (app/ingestion/statutes/uscode.py for the U.S. Code),
whose body is a list of Units: the numbered pieces of the section in reading order, each with the
lead-in text that introduces it. Output: StatuteChunks, runs of consecutive units whose
embedding_text (heading line, lead-in line, then the units) has at most MAX_CHUNK_TOKENS tokens.

Quirks a reader must know:
- Token counts are added up unit by unit, because re-counting every candidate chunk would
  tokenize a long section once per unit. The sum is exact (see LINE_BREAK), and chunk_section
  re-counts each finished chunk to prove it.
- Some units are only a number, "(a)", whose words start in the next unit, "(1) ...". A chunk
  never ends with one: it moves to the next chunk with the unit it introduces.
- A unit too long for any chunk is cut after sentence and clause ends, then between words. A
  lead-in so long that it would leave a chunk little room for its own text is trimmed from the
  front.
"""

import bisect
import re
from dataclasses import replace

from app.ai.embeddings import MAX_CHUNK_TOKENS, count_tokens
from app.ingestion.statutes.records import StatuteChunk, StatuteSection, Unit

# count_tokens includes the model's two special tokens, [CLS] and [SEP]; an embedded text has them
# once however many lines it joins.
SPECIAL_TOKENS = 2
# Joins the lines of an embedding text, and the units of a chunk. The tokenizer splits text on
# whitespace before it splits words into pieces, so a line break never merges the tokens on either
# side of it: count_tokens(a + "\n" + b) == count_tokens(a) + count_tokens(b) - SPECIAL_TOKENS.
LINE_BREAK = "\n"
# A unit that is only its number, such as subsection "(a)" directly followed by "(1) ...".
NUMBER_ONLY_UNIT = re.compile(r"\(\w+\)")
# Where a unit too long for a chunk is cut first: after a sentence or clause that ends in . ; or :
SENTENCE_BOUNDARY = re.compile(r"(?<=[.;:])\s+")
WHITESPACE_RUN = re.compile(r"\s+")
# A chunk keeps room for at least this many tokens of its own units; a longer lead-in is trimmed
# from the front. A lead-in repeats the text of every enclosing unit, so it can outgrow a whole
# chunk and leave no room for the unit at all: 4 U.S.C. § 7(m)(1) has a 610-token lead-in and
# 42 U.S.C. § 2155(a)(1)(A) a 664-token one.
MIN_OWN_TEXT_TOKENS = 100
# Starts a lead-in whose beginning was trimmed off.
TRIM_MARK = "… "


def chunk_section(section: StatuteSection) -> list[StatuteChunk]:
    """Split a section into chunks, in reading order, that the model can each embed in full.

    Raises ValueError if the section has no units, if a unit holds a run of text without
    whitespace that is too long for a chunk, or if a finished chunk is over the limit after all,
    which would mean the per-unit token arithmetic is wrong.
    """
    if not section.units:
        raise ValueError(f"{section.citation} has no units to chunk")
    heading_tokens = token_cost(heading_line(section))
    lead_in_limit = MAX_CHUNK_TOKENS - SPECIAL_TOKENS - heading_tokens - MIN_OWN_TEXT_TOKENS
    # The paragraphs of a subsection share one lead-in, so each distinct lead-in is trimmed once.
    distinct_lead_ins = {unit.lead_in for unit in section.units}
    trimmed = {lead_in: trim_lead_in(lead_in, lead_in_limit) for lead_in in distinct_lead_ins}
    units = [replace(unit, lead_in=trimmed[unit.lead_in]) for unit in section.units]
    chunks = [
        StatuteChunk(
            section=section,
            chunk_index=index,
            text=LINE_BREAK.join(unit.text for unit in group),
            lead_in=group[0].lead_in,
        )
        for index, group in enumerate(pack_units(units, heading_tokens, section.citation))
    ]
    for chunk in chunks:
        tokens = count_tokens(embedding_text(chunk))
        if tokens > MAX_CHUNK_TOKENS:
            raise ValueError(
                f"{section.citation} chunk {chunk.chunk_index} has {tokens} tokens, over the limit "
                f"of {MAX_CHUNK_TOKENS}: its per-unit token counts did not add up"
            )
    return chunks


def embedding_text(chunk: StatuteChunk) -> str:
    """The exact text to embed for a chunk: heading line, lead-in line if any, then the units."""
    lines = [heading_line(chunk.section)]
    if chunk.lead_in:
        lines.append(chunk.lead_in)
    lines.append(chunk.text)
    return LINE_BREAK.join(lines)


def heading_line(section: StatuteSection) -> str:
    """'4 U.S.C. § 113 Residence of Members ...', the first line of each of its chunks."""
    return f"{section.citation} {section.heading}".rstrip()


def token_cost(text: str) -> int:
    """Tokens that `text` adds to an embedded text: its count without the special tokens."""
    return count_tokens(text) - SPECIAL_TOKENS


def trim_lead_in(lead_in: str, limit: int) -> str:
    """`lead_in` if it costs at most `limit` tokens; otherwise its longest ending that does, after
    TRIM_MARK, or "" if not even its last word does.

    The ending is kept because its words lead into the unit ("... As used in this subsection—").
    """
    if token_cost(lead_in) <= limit:
        return lead_in
    word_starts = [match.end() for match in WHITESPACE_RUN.finditer(lead_in)]

    def ending_fits(start: int) -> bool:
        return token_cost(TRIM_MARK + lead_in[start:]) <= limit

    # Dropping words never adds tokens, so once an ending fits, every shorter one does too, and
    # bisection finds the first word start whose ending fits.
    first_fit = bisect.bisect_left(word_starts, True, key=ending_fits)
    if first_fit == len(word_starts):
        return ""
    return TRIM_MARK + lead_in[word_starts[first_fit] :]


def pack_units(units: list[Unit], heading_tokens: int, citation: str) -> list[list[Unit]]:
    """Group consecutive units into chunks of at most MAX_CHUNK_TOKENS, in reading order.

    A unit that does not fit in the current chunk starts the next one, taking along the
    number-only units that end the current chunk. A unit too long to start a chunk is replaced
    by its pieces (split_oversized_unit), which are packed like units.
    """
    chunks: list[list[Unit]] = []
    current: list[Unit] = []
    current_tokens = 0  # tokens in the embedding text of `current`, kept as a sum (see LINE_BREAK)
    pending = units[::-1]  # a stack with the next unit on top, so that a unit's pieces come next
    while pending:
        unit = pending.pop()
        unit_tokens = token_cost(unit.text)
        if current and current_tokens + unit_tokens <= MAX_CHUNK_TOKENS:
            current.append(unit)
            current_tokens += unit_tokens
            continue
        # The unit starts the next chunk, with any number-only units that end the current one.
        closed, carried = separate_number_only_tail(current)
        first = carried[0] if carried else unit
        next_tokens = (
            SPECIAL_TOKENS
            + heading_tokens
            + token_cost(first.lead_in)
            + sum(token_cost(number.text) for number in carried)
            + unit_tokens
        )
        if next_tokens > MAX_CHUNK_TOKENS:
            # Too long even there: pack its pieces instead. The first pieces may still fit in the
            # current chunk, so that chunk is not closed yet.
            pending.extend(reversed(split_oversized_unit(unit, citation)))
            continue
        if closed:
            chunks.append(closed)
        current, current_tokens = [*carried, unit], next_tokens
    chunks.append(current)
    return chunks


def separate_number_only_tail(units: list[Unit]) -> tuple[list[Unit], list[Unit]]:
    """(the units before the number-only units that end `units`, those number-only units)."""
    end = len(units)
    while end > 0 and is_number_only(units[end - 1]):
        end -= 1
    return units[:end], units[end:]


def is_number_only(unit: Unit) -> bool:
    """True for a unit that is just its number, such as "(a)" directly before "(1) ..."."""
    return NUMBER_ONLY_UNIT.fullmatch(unit.text.strip()) is not None


def split_oversized_unit(unit: Unit, citation: str) -> list[Unit]:
    """Two or more pieces of a unit too long for a chunk, each with the unit's label and lead-in.

    Cuts after every sentence or clause end if the unit has one, otherwise at the whitespace in
    the middle of its words. pack_units cuts a piece again while it is still too long.
    """
    text = unit.text.strip()
    pieces = SENTENCE_BOUNDARY.split(text)
    if len(pieces) == 1:
        gaps = list(WHITESPACE_RUN.finditer(text))
        if not gaps:
            raise ValueError(
                f"{citation}: unit {unit.label or '(section text)'} holds a run of {len(text)} "
                f"characters without whitespace, too many tokens for a chunk: {text[:40]!r}"
            )
        middle = gaps[len(gaps) // 2]
        pieces = [text[: middle.start()], text[middle.end() :]]
    return [replace(unit, text=piece) for piece in pieces]

# Splits opinions into chunks small enough for the embedding model (MAX_CHUNK_TOKENS = 500).
#
# Every chunk starts with a heading line naming the case, so a chunk still says which case it's
# from when it's pulled up on its own in search. After the heading we fit as many whole
# paragraphs as we can. A paragraph that's too long on its own gets cut at sentence ends.
#
# Token counts just add up: count_tokens(a + "\n" + b) == count_tokens(a) + count_tokens(b) - 2,
# because every count includes the model's 2 special tokens once. So we count each paragraph
# once and add, instead of re-counting the whole chunk every time something is added.

import re

from app.ai.embeddings import MAX_CHUNK_TOKENS, count_tokens
from app.ingestion.case_law.records import CaseLawChunk, Opinion

# the [CLS] and [SEP] tokens included in every count_tokens result
SPECIAL_TOKENS = 2

# if the heading leaves less room than this for the opinion's text, something's wrong with it
MIN_TEXT_TOKENS = 100

# where to cut a paragraph that's too long: after . ; : ? or !
SENTENCE_END = re.compile(r"(?<=[.;:?!])\s+")


# Splits one opinion into chunks, in reading order.
# Input: opinion (from courtlistener.py)
# Output: list of CaseLawChunks, each one fitting in MAX_CHUNK_TOKENS when embedded
#         with its heading. Raises ValueError if the heading alone is too long.
# Used in: ingest.py
def chunk_opinion(opinion: Opinion) -> list[CaseLawChunk]:
    budget = MAX_CHUNK_TOKENS - count_tokens(heading_line(opinion))
    if budget < MIN_TEXT_TOKENS:
        raise ValueError(f"heading for {opinion.citation} is too long to leave room for text")

    pieces = []
    for paragraph_number, paragraph in enumerate(opinion.paragraphs):
        for text, tokens in split_to_fit(paragraph, budget):
            pieces.append((text, tokens, paragraph_number))

    chunks = [
        CaseLawChunk(opinion=opinion, chunk_index=i, text=join_pieces(group))
        for i, group in enumerate(pack(pieces, budget))
    ]

    # double-check the math above with a real count
    for chunk in chunks:
        tokens = count_tokens(embedding_text(chunk))
        if tokens > MAX_CHUNK_TOKENS:
            raise ValueError(f"{opinion.citation} chunk {chunk.chunk_index} has {tokens} tokens")
    return chunks


# The first line of every chunk of an opinion. Docket citations already have the case name,
# court, and date in them, so those are used as-is.
# Input: opinion
# Output: e.g. "Lisa Livingston v. State of Indiana, 113 N.E.3d 611 (Indiana Supreme Court, 2018)"
#         or "Aegean LLC v. ..., No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)"
# Used in: chunk_opinion, embedding_text
def heading_line(opinion: Opinion) -> str:
    if opinion.citation.startswith(opinion.case_name):
        return opinion.citation
    year = opinion.decision_date.year
    return f"{opinion.case_name}, {opinion.citation} ({opinion.court.name}, {year})"


# The exact text we send to the embedding model for a chunk: its heading, then its text.
# Input: chunk
# Output: the text to embed
# Used in: chunk_opinion, ingest.py
def embedding_text(chunk: CaseLawChunk) -> str:
    return f"{heading_line(chunk.opinion)}\n{chunk.text}"


# Token cost of some text once it's inside a chunk (its count minus the special tokens).
# Input: text
# Output: number of tokens
# Used in: split_to_fit
def token_cost(text: str) -> int:
    return count_tokens(text) - SPECIAL_TOKENS


# Cuts a paragraph into pieces that each fit in the budget. Most paragraphs already fit and
# come back whole. A long one is cut after sentence ends, and a sentence that's still too
# long gets cut between words.
# Input: text (one paragraph), budget (max tokens per piece)
# Output: list of (piece, its token cost)
# Used in: chunk_opinion
def split_to_fit(text: str, budget: int) -> list[tuple[str, int]]:
    tokens = token_cost(text)
    if tokens <= budget:
        return [(text, tokens)]

    parts = SENTENCE_END.split(text)
    if len(parts) == 1:
        words = text.split()
        if len(words) == 1:
            raise ValueError(f"can't split {text[:40]!r}..., it has no spaces")
        middle = len(words) // 2
        parts = [" ".join(words[:middle]), " ".join(words[middle:])]

    pieces = []
    for part in parts:
        pieces.extend(split_to_fit(part, budget))
    return pieces


# Groups pieces into chunks in order, starting a new chunk when the next piece won't fit.
# Input: pieces (list of (text, tokens, paragraph_number)), budget (max tokens per chunk)
# Output: list of groups, one group of pieces per chunk
# Used in: chunk_opinion
def pack(pieces: list[tuple[str, int, int]], budget: int) -> list[list[tuple[str, int, int]]]:
    groups = []
    current = []
    used = 0
    for piece in pieces:
        tokens = piece[1]
        if current and used + tokens > budget:
            groups.append(current)
            current = []
            used = 0
        current.append(piece)
        used += tokens
    if current:
        groups.append(current)
    return groups


# Joins one chunk's pieces into its text. Pieces from the same paragraph are joined with a
# space, and different paragraphs with a blank line.
# Input: group (list of (text, tokens, paragraph_number))
# Output: the chunk's text
# Used in: chunk_opinion
def join_pieces(group: list[tuple[str, int, int]]) -> str:
    text = group[0][0]
    for (piece, _, paragraph), (_, _, previous) in zip(group[1:], group, strict=False):
        text += (" " if paragraph == previous else "\n\n") + piece
    return text

# Tests for app/ingestion/case_law/chunker.py.
#
# Most tests chunk the two opinions in courtlistener_opinions_sample.json (parsed with the real
# parser) and check the rules every chunk must follow. The rest use small made-up opinions for
# cases the fixtures don't have, like a single huge paragraph. Token counts come from the real
# embedding tokenizer, the same one the ingestion uses.

import json
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.ai.embeddings import MAX_CHUNK_TOKENS, count_tokens
from app.ingestion.case_law import courtlistener
from app.ingestion.case_law.chunker import chunk_opinion, embedding_text, heading_line
from app.ingestion.case_law.records import COURTS, Opinion

FIXTURE = Path(__file__).parent / "fixtures" / "courtlistener_opinions_sample.json"


# Parses both fixture opinions: [Livingston (HTML, reporter citation), Aegean (PDF, docket)].
def fixture_opinions() -> list[Opinion]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [
        courtlistener.parse_opinion(
            result, data["opinions"][str(result["opinions"][0]["id"])], Counter()
        )
        for result in data["search_page"]["results"]
    ]


LIVINGSTON, AEGEAN = fixture_opinions()


# A small made-up opinion with the given paragraphs.
def make_opinion(paragraphs: list[str]) -> Opinion:
    return Opinion(
        external_id="1",
        court=COURTS["ind"],
        case_name="Doe v. Roe",
        citation="1 N.E.3d 1",
        docket_number="20S-CV-1",
        decision_date=date(2020, 1, 2),
        source_url="https://www.courtlistener.com/opinion/1/doe-v-roe/",
        paragraphs=paragraphs,
    )


# All the words of an opinion (or of its chunks), ignoring how they're spaced out.
def words(texts: list[str]) -> list[str]:
    return " ".join(texts).split()


@pytest.mark.parametrize("opinion", [LIVINGSTON, AEGEAN], ids=["html", "pdf"])
def test_every_chunk_fits_the_embedding_model(opinion):
    for chunk in chunk_opinion(opinion):
        assert count_tokens(embedding_text(chunk)) <= MAX_CHUNK_TOKENS


@pytest.mark.parametrize("opinion", [LIVINGSTON, AEGEAN], ids=["html", "pdf"])
def test_chunks_keep_all_the_text_in_reading_order(opinion):
    chunks = chunk_opinion(opinion)

    assert words([c.text for c in chunks]) == words(opinion.paragraphs)


@pytest.mark.parametrize("opinion", [LIVINGSTON, AEGEAN], ids=["html", "pdf"])
def test_chunk_indexes_count_up_from_zero(opinion):
    chunks = chunk_opinion(opinion)

    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


# The Livingston paragraphs all fit on their own, so none should be cut in half.
def test_paragraphs_that_fit_are_never_cut():
    chunk_texts = [c.text for c in chunk_opinion(LIVINGSTON)]

    for paragraph in LIVINGSTON.paragraphs:
        assert any(paragraph in text.split("\n\n") for text in chunk_texts)


def test_chunks_are_filled_before_starting_a_new_one():
    chunks = chunk_opinion(LIVINGSTON)

    assert len(chunks) > 1
    # every chunk but the last should be most of the way full
    for chunk in chunks[:-1]:
        assert count_tokens(embedding_text(chunk)) > MAX_CHUNK_TOKENS * 0.6


def test_every_chunk_points_back_to_its_opinion():
    for chunk in chunk_opinion(AEGEAN):
        assert chunk.opinion is AEGEAN
        assert chunk.opinion.citation.endswith("(Ind. Ct. App. May 30, 2025)")


def test_short_opinion_is_one_chunk():
    opinion = make_opinion(["The judgment is affirmed.", "Rush, C.J., concurs."])

    chunks = chunk_opinion(opinion)

    assert len(chunks) == 1
    assert chunks[0].text == "The judgment is affirmed.\n\nRush, C.J., concurs."


# ---- Headings ----------------------------------------------------------------------------


def test_heading_for_reporter_citation_names_case_court_and_year():
    assert heading_line(LIVINGSTON) == (
        "Lisa Livingston v. State of Indiana, 113 N.E.3d 611 (Indiana Supreme Court, 2018)"
    )


# Docket citations already include the case name, court, and date, so they aren't repeated.
def test_heading_for_docket_citation_is_the_citation_itself():
    assert heading_line(AEGEAN) == AEGEAN.citation


def test_embedding_text_is_heading_then_chunk_text():
    chunk = chunk_opinion(LIVINGSTON)[0]

    assert embedding_text(chunk) == f"{heading_line(LIVINGSTON)}\n{chunk.text}"


def test_heading_too_long_to_leave_room_for_text_is_an_error():
    opinion = replace(make_opinion(["Some text."]), case_name="Party " * 450)

    with pytest.raises(ValueError, match="heading"):
        chunk_opinion(opinion)


# ---- Paragraphs that are too long --------------------------------------------------------


def test_long_paragraph_is_cut_at_sentence_ends():
    sentences = [f"Sentence number {i} explains a part of the holding." for i in range(150)]
    opinion = make_opinion([" ".join(sentences)])

    chunks = chunk_opinion(opinion)

    assert len(chunks) > 1
    for chunk in chunks:
        assert count_tokens(embedding_text(chunk)) <= MAX_CHUNK_TOKENS
        # cut after a sentence, so every chunk ends with a full stop
        assert chunk.text.endswith(".")
    assert words([c.text for c in chunks]) == words(opinion.paragraphs)


def test_long_paragraph_with_no_sentence_ends_is_cut_between_words():
    opinion = make_opinion(["word " * 1500])

    chunks = chunk_opinion(opinion)

    assert len(chunks) > 1
    for chunk in chunks:
        assert count_tokens(embedding_text(chunk)) <= MAX_CHUNK_TOKENS
    assert words([c.text for c in chunks]) == words(opinion.paragraphs)


# Pieces of one long paragraph that land in the same chunk are joined with a space,
# and only separate paragraphs get a blank line between them.
def test_pieces_of_one_paragraph_are_not_split_by_blank_lines():
    long_paragraph = " ".join(f"Point {i} of the analysis." for i in range(200))
    opinion = make_opinion(["Short intro.", long_paragraph])

    chunks = chunk_opinion(opinion)

    assert chunks[0].text.startswith("Short intro.\n\nPoint 0 of the analysis. Point 1")
    for chunk in chunks[1:]:
        assert "\n\n" not in chunk.text


def test_text_with_no_spaces_that_cannot_fit_is_an_error():
    opinion = make_opinion(["x." * 1000])  # "x.x.x." is 2,000 tokens with no spaces

    with pytest.raises(ValueError, match="no spaces"):
        chunk_opinion(opinion)

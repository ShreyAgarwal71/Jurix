"""Specification of the statute chunker in app/ingestion/statutes/chunker.py.

Most tests chunk small sections built by make_section from units that are real excerpts where a
comment says so, and synthetic otherwise. One test chunks 4 U.S.C. § 113 as parsed from
fixtures/uslm_sample.xml. Token counts always come from the real embedding tokenizer, never a mock,
because the chunker's promise is about exactly what the model sees.
"""

import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from app.ai.embeddings import MAX_CHUNK_TOKENS, count_tokens
from app.ingestion.statutes.chunker import chunk_section, embedding_text
from app.ingestion.statutes.records import StatuteChunk, StatuteSection, Unit
from app.ingestion.statutes.uscode import parse_uslm

FIXTURE = Path(__file__).parent / "fixtures" / "uslm_sample.xml"
CITATION = "4 U.S.C. § 113"
HEADING = "Residence of Members of Congress for State income tax laws"
HEADING_LINE = f"{CITATION} {HEADING}"
NUMBER_ONLY = re.compile(r"\(\w+\)")

# The first two units of 4 U.S.C. § 113, as the parser yields them from fixtures/uslm_sample.xml.
SUBSECTION_113_A = Unit(
    label="(a)",
    text=(
        "(a) No State, or political subdivision thereof, in which a Member of Congress maintains a "
        "place of abode for purposes of attending sessions of Congress may, for purposes of any "
        "income tax (as defined in section 110(c) of this title) levied by such State or political "
        "subdivision thereof—"
    ),
    lead_in="",
)
PARAGRAPH_113_A1 = Unit(
    label="(a)(1)",
    text=(
        "(1) treat such Member as a resident or domiciliary of such State or political "
        "subdivision thereof; or"
    ),
    lead_in=SUBSECTION_113_A.text,
)

# Synthetic, shaped like 42 U.S.C. § 410(a): a subsection whose chapeau ends in a dash, followed
# by many short paragraphs.
CHAPEAU_A = "(a) The requirements of this section shall not apply with respect to—"


def make_section(units: list[Unit]) -> StatuteSection:
    """A section holding `units`; every other field is a fixed value from 4 U.S.C. § 113."""
    return StatuteSection(
        jurisdiction="US",
        external_id="/us/usc/t4/s113",
        code_title="4",
        title_name="FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES",
        section="113",
        citation=CITATION,
        heading=HEADING,
        units=units,
        history="(Added Pub. L. 95–67, § 1(a), July 19, 1977, 91 Stat. 271.)",
        effective_date=None,
        source_url=(
            "https://uscode.house.gov/view.xhtml"
            "?req=granuleid:USC-prelim-title4-section113&num=0&edition=prelim"
        ),
    )


def provision(number: str, part: int) -> str:
    """Synthetic provision text of 42 tokens, starting with `number`, e.g. "(12)"."""
    return (
        f"{number} any employee of a State or local agency who performs services under a "
        f"contract entered into before January 1, 1990, for the administration of a program "
        f"under part {part} of this subchapter, or"
    )


def sentences(count: int) -> str:
    """`count` different synthetic sentences of 24 tokens each."""
    return " ".join(
        f"The Secretary shall publish report number {number} in the Federal Register not later "
        f"than 90 days after the end of each fiscal year."
        for number in range(1, count + 1)
    )


def long_section() -> StatuteSection:
    """Subsection (a) and 60 paragraphs of 42 tokens, about 2,500 tokens in all."""
    paragraphs = [Unit(f"(a)({n})", provision(f"({n})", n), CHAPEAU_A) for n in range(1, 61)]
    return make_section([Unit("(a)", CHAPEAU_A, ""), *paragraphs])


def tokens(chunk: StatuteChunk) -> int:
    """Tokens the model sees for `chunk`."""
    return count_tokens(embedding_text(chunk))


def normalised(text: str) -> str:
    """`text` with every run of whitespace replaced by one space."""
    return " ".join(text.split())


def all_text(chunks: list[StatuteChunk]) -> str:
    """The chunks' texts in order, whitespace-normalised, for comparison with the source text."""
    return normalised(" ".join(chunk.text for chunk in chunks))


# --- Sections that fit in one chunk --------------------------------------------------------------


def test_short_section_is_one_chunk_led_by_its_heading_line():
    section = make_section([SUBSECTION_113_A, PARAGRAPH_113_A1])

    [chunk] = chunk_section(section)

    assert chunk.chunk_index == 0
    # The lead-in of the chunk's first unit; (a)(1)'s lead-in is (a), already in the chunk.
    assert chunk.lead_in == ""
    assert embedding_text(chunk) == f"{HEADING_LINE}\n{section.text}"


def test_heading_line_is_just_the_citation_when_the_heading_is_empty():
    section = replace(make_section([SUBSECTION_113_A]), heading="")

    [chunk] = chunk_section(section)

    # No space is left after the citation where the heading would have gone.
    assert embedding_text(chunk).startswith(f"{CITATION}\n")


def test_section_parsed_from_the_fixture_is_one_chunk_with_its_whole_text():
    with FIXTURE.open("rb") as xml:
        sections = {section.citation: section for section in parse_uslm(xml, Counter())}
    section = sections["4 U.S.C. § 113"]

    [chunk] = chunk_section(section)

    assert embedding_text(chunk).startswith(
        "4 U.S.C. § 113 Residence of Members of Congress for State income tax laws\n(a) No State"
    )
    assert chunk.text == section.text


# --- Long sections -------------------------------------------------------------------------------


def test_long_section_is_split_into_chunks_within_the_token_limit():
    chunks = chunk_section(long_section())

    assert len(chunks) > 1
    assert all(tokens(chunk) <= MAX_CHUNK_TOKENS for chunk in chunks)


def test_chunks_are_numbered_from_zero_in_reading_order():
    chunks = chunk_section(long_section())

    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


def test_chunks_together_hold_the_section_text_once():
    section = long_section()

    assert all_text(chunk_section(section)) == normalised(section.text)


def test_first_chunk_has_no_lead_in_line_when_its_first_unit_has_no_lead_in():
    first = chunk_section(long_section())[0]

    assert first.lead_in == ""
    assert embedding_text(first) == f"{HEADING_LINE}\n{first.text}"


def test_later_chunks_have_the_lead_in_of_their_first_unit_as_second_line():
    later = chunk_section(long_section())[1:]

    assert all(chunk.lead_in == CHAPEAU_A for chunk in later)
    assert all(
        embedding_text(chunk) == f"{HEADING_LINE}\n{CHAPEAU_A}\n{chunk.text}" for chunk in later
    )


def test_lead_in_counts_against_the_token_limit():
    # A 291-token lead-in and units of 147 tokens: one unit per chunk fits (2 + 19 + 291 + 147 =
    # 459 tokens), two do not. Were the lead-in not counted, three units would share a chunk.
    lead_in = f"(a) {sentences(12)}"
    units = [Unit(f"(a)({n})", f"({n}) {sentences(6)}", lead_in) for n in range(1, 5)]

    chunks = chunk_section(make_section(units))

    assert all(tokens(chunk) <= MAX_CHUNK_TOKENS for chunk in chunks)
    assert [chunk.text for chunk in chunks] == [unit.text for unit in units]


# --- Number-only units ---------------------------------------------------------------------------


def test_no_chunk_ends_with_a_number_only_unit():
    # Each paragraph is only its number and its words are in its subparagraph (A), as with
    # 42 U.S.C. § 410(a)(3): "(3)", then "(A) Service performed by a child ...".
    units = [Unit("(a)", CHAPEAU_A, "")]
    for n in range(1, 61):
        units.append(Unit(f"(a)({n})", f"({n})", CHAPEAU_A))
        units.append(Unit(f"(a)({n})(A)", provision("(A)", n), f"{CHAPEAU_A} ({n})"))

    chunks = chunk_section(make_section(units))

    assert len(chunks) > 1
    assert not any(NUMBER_ONLY.fullmatch(chunk.text.split("\n")[-1]) for chunk in chunks)


def test_number_only_unit_moves_to_the_next_chunk_with_the_unit_it_introduces():
    # (a) and the number "(b)" fit in one chunk, but paragraph (b)(1) does not fit after them.
    subsection_a = Unit("(a)", f"(a) {sentences(11)}", "")
    subsection_b = Unit("(b)", "(b)", "")
    paragraph_b1 = Unit("(b)(1)", f"(1) {sentences(10)}", "(b)")

    chunks = chunk_section(make_section([subsection_a, subsection_b, paragraph_b1]))

    assert [chunk.text for chunk in chunks] == [subsection_a.text, f"(b)\n{paragraph_b1.text}"]
    assert chunks[1].lead_in == ""  # the lead-in of "(b)", which now starts the chunk


def test_number_only_unit_stays_with_the_start_of_an_oversized_unit():
    # (a)(1) has 483 tokens, too many for a chunk together with the heading line and "(a)".
    number = Unit("(a)", "(a)", "")
    paragraph = Unit("(a)(1)", f"(1) {sentences(20)}", "(a)")

    chunks = chunk_section(make_section([number, paragraph]))

    assert len(chunks) > 1
    assert chunks[0].text.startswith("(a)\n(1) The Secretary")
    assert all(tokens(chunk) <= MAX_CHUNK_TOKENS for chunk in chunks)


# --- Units too long for a chunk ------------------------------------------------------------------


def test_oversized_unit_is_split_after_sentence_ends_into_chunks_that_fit():
    lead_in = "(a) For purposes of this section—"
    unit = Unit("(a)(1)", f"(1) {sentences(38)}", lead_in)  # 915 tokens

    chunks = chunk_section(make_section([unit]))

    assert len(chunks) >= 2
    assert all(tokens(chunk) <= MAX_CHUNK_TOKENS for chunk in chunks)
    assert all(chunk.text.endswith("fiscal year.") for chunk in chunks)
    assert all_text(chunks) == normalised(unit.text)
    assert all(chunk.lead_in == lead_in for chunk in chunks)


def test_oversized_unit_without_sentence_ends_is_split_between_words():
    words = " ".join(["the amount paid to the employee under the plan"] * 100)  # 900 tokens
    unit = Unit("(a)", f"(a) {words}", "")

    chunks = chunk_section(make_section([unit]))

    assert len(chunks) >= 2
    assert all(tokens(chunk) <= MAX_CHUNK_TOKENS for chunk in chunks)
    assert all_text(chunks) == normalised(unit.text)


def test_text_without_whitespace_too_long_for_a_chunk_is_rejected():
    # 3,000 characters and 1,200 tokens. The hyphens make it that many tokens: the tokenizer
    # reads a run of more than 100 letters as one unknown token, which would fit in a chunk.
    unbreakable = "word-" * 600

    with pytest.raises(ValueError, match=re.escape(CITATION)):
        chunk_section(make_section([Unit("(a)", f"(a) {unbreakable}", "")]))


# 4 U.S.C. § 7(m), from usc04.xml (119-102not101) as the parser yields it, lines wrapped. It is the
# lead-in of paragraphs (m)(1) to (m)(4), and at 558 tokens it is longer than a whole chunk.
SUBSECTION_7_M = (
    "(m) The flag, when flown at half-staff, should be first hoisted to the peak for an instant and "
    "then lowered to the half-staff position. The flag should be again raised to the peak before "
    "it is lowered for the day. On Memorial Day the flag should be displayed at half-staff until "
    "noon only, then raised to the top of the staff. By order of the President, the flag shall be "
    "flown at half-staff upon the death of principal figures of the United States Government and "
    "the Governor of a State, territory, or possession, as a mark of respect to their memory. In "
    "the event of the death of other officials or foreign dignitaries, the flag is to be displayed "
    "at half-staff according to Presidential instructions or orders, or in accordance with "
    "recognized customs or practices not inconsistent with law. In the event of the death of a "
    "present or former official of the government of any State, territory, or possession of the "
    "United States, the death of a member of the Armed Forces from any State, territory, or "
    "possession who dies while serving on active duty, or the death of a first responder working "
    "in any State, territory, or possession who dies while serving in the line of duty, the "
    "Governor of that State, territory, or possession may proclaim that the National flag shall "
    "be flown at half-staff, and the same authority is provided to the Mayor of the District of "
    "Columbia with respect to present or former officials of the District of Columbia, members of "
    "the Armed Forces from the District of Columbia, and first responders working in the District "
    "of Columbia. When the Governor of a State, territory, or possession, or the Mayor of the "
    "District of Columbia, issues a proclamation under the preceding sentence that the National "
    "flag be flown at half-staff in that State, territory, or possession or in the District of "
    "Columbia because of the death of a member of the Armed Forces, the National flag flown at any "
    "Federal installation or facility in the area covered by that proclamation shall be flown at "
    "half-staff consistent with that proclamation. The flag shall be flown at half-staff 30 days "
    "from the death of the President or a former President; 10 days from the day of death of the "
    "Vice President, the Chief Justice or a retired Chief Justice of the United States, or the "
    "Speaker of the House of Representatives; from the day of death until interment of an "
    "Associate Justice of the Supreme Court, a Secretary of an executive or military department, "
    "a former Vice President, or the Governor of a State, territory, or possession; and on the day "
    "of death and the following day for a Member of Congress. The flag shall be flown at "
    "half-staff on Peace Officers Memorial Day, unless that day is also Armed Forces Day. As used "
    "in this subsection—"
)


def test_lead_in_too_long_for_a_chunk_is_trimmed_from_the_front():
    paragraph_m1 = Unit(
        label="(m)(1)",
        text=(
            "(1) the term “half-staff” means the position of the flag when it is one-half the "
            "distance between the top and bottom of the staff;"
        ),
        lead_in=SUBSECTION_7_M,
    )

    [chunk] = chunk_section(make_section([paragraph_m1]))

    assert tokens(chunk) <= MAX_CHUNK_TOKENS
    assert chunk.text == paragraph_m1.text
    # Only the front is cut, so the words that lead into the paragraph are kept.
    assert chunk.lead_in.startswith("… ")
    assert SUBSECTION_7_M.endswith(chunk.lead_in.removeprefix("… "))
    assert chunk.lead_in.endswith("As used in this subsection—")


# --- Errors and assumptions ----------------------------------------------------------------------


def test_section_without_units_is_rejected():
    with pytest.raises(ValueError, match=re.escape(CITATION)):
        chunk_section(make_section([]))


def test_token_counts_add_up_across_line_breaks():
    # The chunker sums per-line counts instead of re-counting whole chunks; this is why it may.
    # count_tokens adds the two special tokens once per call.
    lines = [HEADING_LINE, f"… {SUBSECTION_113_A.text}", PARAGRAPH_113_A1.text, "1996 | 150,000"]

    assert count_tokens("\n".join(lines)) == sum(count_tokens(line) - 2 for line in lines) + 2

"""Specification of the Indiana Code parser in app/ingestion/statutes/indiana.py.

Most tests parse fixtures/indiana_title_sample.html, assembled byte for byte from the official
2026 Indiana Code HTML; its header comment lists each excerpt and how it was trimmed. A few tests
use smaller excerpts, inline below, for structures the fixture does not contain; each says where it
comes from, and those that are made up are marked synthetic. No test uses the network: the ones
that download replace download.fetch with a fake, and every file is written to pytest's tmp_path.
"""

import logging
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from app.ingestion.statutes.indiana import (
    MIN_ZIP_BYTES,
    VersionWindow,
    code_titles,
    code_zip_url,
    download_code,
    is_in_force,
    parse_code_zip,
    parse_title_html,
    parse_version_note,
)
from app.ingestion.statutes.records import StatuteSection, Unit
from tests.ingestion.helpers import forbid_fetch, stub_fetch, zip_bytes

FIXTURE = Path(__file__).parent / "fixtures" / "indiana_title_sample.html"
YEAR = 2026
AS_OF = date(2026, 10, 2)
# After IC 24-5-0.5-3-c and article 24-16 took effect on 1-1-2027.
LATER = date(2027, 2, 1)
# Where the title files sit in the real zip.
CODE_DIR = "2026-Indiana-Code-html/2026_Indiana_Code_HTML"
PDF_MEMBER = "2026-Indiana-Code-html/2026_Additional_Documents_PDF/Indiana_Constitution.pdf"
# A stand-in for the 691-byte JavaScript page that iga.in.gov sends with status 200 in place of a
# file it does not have, or of any file for a client whose User-Agent it rejects.
APP_SHELL = (
    b'<!doctype html><html lang="en"><head><script type="module" src="/assets/index.js">'
    b'</script></head><body><div id="root"></div></body></html>'
)


def parse_fixture(
    as_of: date = AS_OF, titles: list[str] | None = None
) -> tuple[list[StatuteSection], Counter[str]]:
    skipped: Counter[str] = Counter()
    sections = list(parse_title_html(FIXTURE.read_bytes(), YEAR, as_of, skipped, titles))
    return sections, skipped


def external_ids(sections: list[StatuteSection]) -> list[str]:
    return [section.external_id for section in sections]


@pytest.fixture(scope="module")
def sections() -> dict[str, StatuteSection]:
    """The sections the fixture yields on AS_OF, keyed by external id."""
    parsed, _ = parse_fixture()
    return {section.external_id: section for section in parsed}


def title_file(body: str) -> bytes:
    """A title file holding `body` (section headers and paragraphs) after a title header shaped
    like the real ones; the title number and name are placeholders."""
    header = (
        '<div class="title" id="0"><span id="ic_number">IC 0</span>'
        '<span id="shortdescription">TITLE 0. PLACEHOLDER</span></div>'
    )
    return f"<html><body>{header}{body}</body></html>".encode()


def units_of(section: str) -> list[Unit]:
    """The units of the one section in `section`, an excerpt from its header to its history."""
    [parsed] = parse_title_html(title_file(section), YEAR, AS_OF, Counter())
    return parsed.units


def fixture_title(number: str) -> bytes:
    """One title of the fixture as a title file of its own: the fixture's head, which declares
    UTF-8 like a real file's, then that title's blocks up to the next title header."""
    html = FIXTURE.read_bytes()
    head_end = html.index(b'<div class="title"')
    start = html.index(f'<div class="title" id="{number}"'.encode())
    end = html.find(b'<div class="title"', start + 1)
    if end == -1:
        end = html.index(b"</body>")
    return html[:head_end] + html[start:end] + b"</body></html>"


# --- Which sections are yielded ------------------------------------------------------------------


def test_sections_in_force_are_yielded_in_document_order():
    parsed, skipped = parse_fixture()

    assert external_ids(parsed) == [
        "1-1-5-6",
        "6-2.5-15-5.7",
        "12-7-2.1-127",
        "12-7-2.1-127-b",
        "15-19-7-27.5",
        "24-5-0.5-3-b",
        "32-31-3-3",
        "32-31-3-12",
    ]
    # non_operative: the stubs IC 12-8-1.5-9.1 and IC 12-8-6.5-3.
    # future_version: IC 12-7-2-34-b, IC 24-5-0.5-3-c and IC 24-16-1-1.
    # expired_version: IC 24-5-0.5-3 and IC 31-9-2-84.8-b.
    assert skipped == Counter({"non_operative": 2, "future_version": 3, "expired_version": 2})


def test_repealed_and_expired_stubs_are_skipped_as_non_operative(sections):
    _, skipped = parse_fixture()

    assert "12-8-6.5-3" not in sections  # heading "Repealed"
    assert "12-8-1.5-9.1" not in sections  # heading "Expired"
    assert skipped["non_operative"] == 2


def test_section_whose_heading_only_starts_with_expired_is_law(sections):
    assert sections["1-1-5-6"].heading == "Expired statutes"


# Synthetic: a section header without an id, and a section with an ordinary heading but no text,
# only a history line. Both are shaped like IC 32-31-3-17.
MALFORMED_EXCERPTS = """
<div class="section"><span id="ic_number">IC 32-31-3-17</span>
<span id="shortdescription">Waiver of chapter</span></div>
<p style="">Sec. 17. A waiver of this chapter by a landlord or tenant is void.</p>
<div class="section" id="32-31-3-18"><span id="ic_number">IC 32-31-3-18</span>
<span id="shortdescription">Waiver of chapter</span></div>
<p><i>As added by P.L.2-2002, SEC.16.</i></p>
"""


def test_malformed_sections_are_skipped_and_logged_with_their_id_and_reason(caplog):
    skipped: Counter[str] = Counter()

    with caplog.at_level(logging.WARNING, logger="app.ingestion.statutes.indiana"):
        parsed = list(parse_title_html(title_file(MALFORMED_EXCERPTS), YEAR, AS_OF, skipped))

    assert parsed == []
    assert skipped == Counter({"malformed": 2})
    assert caplog.messages == [
        "Skipping section <no id> (IC 32-31-3-17): no id",
        "Skipping section 32-31-3-18: empty body",
    ]


def test_document_without_a_title_header_is_rejected():
    with pytest.raises(ValueError, match="no title header"):
        list(parse_title_html(APP_SHELL, YEAR, AS_OF, Counter()))


# --- Section metadata ----------------------------------------------------------------------------


def test_section_metadata_is_read_exactly(sections):
    section = sections["32-31-3-12"]

    assert section.jurisdiction == "US-IN"
    assert section.external_id == "32-31-3-12"
    assert section.section == "32-31-3-12"
    assert section.citation == "Ind. Code § 32-31-3-12"
    assert section.code_title == "32"
    assert section.title_name == "PROPERTY"
    assert section.heading == "Return of deposits; deductions; liability"
    assert section.history == "As added by P.L.2-2002, SEC.16."
    assert section.effective_date is None
    assert section.source_url == "https://iga.in.gov/laws/2026/ic/titles/32#32-31-3-12"


def test_each_section_takes_the_number_and_name_of_its_own_title(sections):
    section = sections["15-19-7-27.5"]

    assert (section.code_title, section.title_name) == ("15", "AGRICULTURE AND ANIMALS")


# --- Units ---------------------------------------------------------------------------------------


def test_units_are_in_document_order_with_full_labels(sections):
    labels = [unit.label for unit in sections["32-31-3-12"].units]

    assert labels == ["(a)", "(a)(1)", "(a)(2)", "(a)(3)", "(a)", "(b)", "(c)", "(d)"]


def test_first_unit_starts_with_its_number_after_the_section_marker(sections):
    # The paragraph reads "Sec. 12. (a) Upon termination of a rental agreement,\r\na landlord".
    subsection_a = sections["32-31-3-12"].units[0]

    assert subsection_a.text.startswith(
        "(a) Upon termination of a rental agreement, a landlord shall return"
    )


# Synthetic: IC 32-31-3-17 from 32.html (2026), layout removed, followed by a made-up paragraph
# that starts with a section marker of its own, as a quoted law would.
SECOND_MARKER_EXCERPT = """
<div class="section" id="32-31-3-17"><span id="ic_number">IC 32-31-3-17</span>
<span id="shortdescription">Waiver of chapter</span></div>
<p style="">Sec. 17. A waiver of this chapter by a landlord or tenant is void.</p>
<p style="">Sec. 2. A later paragraph that starts like a section keeps its marker.</p>
<p><i>As added by P.L.2-2002, SEC.16.</i></p>
"""


def test_section_marker_is_stripped_from_the_first_paragraph_only():
    units = units_of(SECOND_MARKER_EXCERPT)

    assert [unit.text for unit in units] == [
        "A waiver of this chapter by a landlord or tenant is void.",
        "Sec. 2. A later paragraph that starts like a section keeps its marker.",
    ]


def test_lead_in_of_a_numbered_paragraph_is_the_text_of_its_subsection(sections):
    subsection_a, paragraph_a1 = sections["32-31-3-12"].units[:2]

    assert paragraph_a1.label == "(a)(1)"
    assert paragraph_a1.lead_in == subsection_a.text


def test_unnumbered_paragraph_after_a_list_continues_its_subsection(sections):
    units = sections["32-31-3-12"].units

    assert units[3].label == "(a)(3)"
    assert units[4] == Unit(
        label="(a)",
        text=(
            "all as itemized by the landlord with the amount due in a written notice that is "
            "delivered to the tenant not more than forty-five (45) days after termination of the "
            "rental agreement and delivery of possession. The landlord is not liable under this "
            "chapter until the tenant supplies the landlord in writing with a mailing address to "
            "which to deliver the notice and amount prescribed by this subsection. Unless "
            "otherwise agreed, a tenant is not entitled to apply a security deposit to rent."
        ),
        lead_in=units[0].text,
    )


def test_derivation_line_is_not_text(sections):
    section = sections["32-31-3-12"]
    # "[Pre-2002 Recodification Citation: 32-7-5-12.]" follows subsection (d).
    every_text = [unit.text for unit in section.units] + [unit.lead_in for unit in section.units]

    assert not any("Recodification" in text or "32-7-5-12" in text for text in every_text)


def test_line_breaks_and_no_break_spaces_become_single_spaces(sections):
    every_text = [
        text
        for section in sections.values()
        for unit in section.units
        for text in (unit.text, unit.lead_in)
    ]

    assert not any("\r" in text or "\n" in text or "\xa0" in text for text in every_text)
    assert not any("  " in text for text in every_text)


def test_chapeau_is_an_unlabelled_unit_and_the_lead_in_of_the_units_after_it(sections):
    chapeau, paragraph_1, paragraph_2, subparagraph_2a, _ = sections["32-31-3-3"].units

    assert chapeau == Unit(label="", text='As used in this chapter, "landlord" means:', lead_in="")
    assert (paragraph_1.label, paragraph_1.lead_in) == ("(1)", chapeau.text)
    assert (paragraph_2.label, paragraph_2.lead_in) == ("(2)", chapeau.text)
    assert subparagraph_2a.label == "(2)(A)"
    assert subparagraph_2a.lead_in == f"{chapeau.text} {paragraph_2.text}"


def test_table_row_is_a_unit_of_the_paragraph_above_the_table(sections):
    # The table follows subsection (c), which ends "... no greater size than:".
    subsection_a, subsection_c, header_row, first_row = sections["15-19-7-27.5"].units

    assert subsection_a.label == "(a)"
    assert header_row == Unit(
        label="(c)", text='Panel Size | Max "with claim" Type Size', lead_in=subsection_c.text
    )
    assert first_row.text == '< 5 sq. in. | 1/8"'


# IC 6-1.1-24-5.4 from 6.html (2026), trimmed to subsection (a); layout attributes and spans
# removed, lines wrapped. Its levels are indented 0.2475in and 0.3725in instead of the usual
# 0.31in and 0.4375in, and 0.3725in is nearer to 0.31in than to 0.4375in.
RANKED_INDENTS_EXCERPT = """
<div class="section" id="6-1.1-24-5.4"><span id="ic_number">IC 6-1.1-24-5.4</span>
<span id="shortdescription">Foreign business associations</span></div>
<p style="">Sec. 5.4. (a) This section applies to the following:</p>
<p style=" margin-left: 0.2475in">(1) A foreign business association that:</p>
<p style=" margin-left: 0.3725in">(A) has not obtained a certificate of authority from, or
registered with, the secretary of state in accordance with the procedures described in
<a class="crossref" href="#23">IC 23</a>, as applicable; or</p>
<p style=" margin-left: 0.3725in">(B) has obtained a certificate of authority from, or
registered with, the secretary of state in accordance with the procedures described in
<a class="crossref" href="#23">IC 23</a>, as applicable, but is not in good standing in Indiana
as determined by the secretary of state.</p>
<p style=" margin-left: 0.2475in">(2) A person who is an agent of a person described in this
subsection.</p>
<p><i>As added by P.L.66-2014, SEC.10. Amended by P.L.66-2021, SEC.3.</i></p>
"""


def test_nesting_levels_are_the_ranks_of_a_sections_own_indents():
    labels = [unit.label for unit in units_of(RANKED_INDENTS_EXCERPT)]

    assert labels == ["(a)", "(a)(1)", "(a)(1)(A)", "(a)(1)(B)", "(a)(2)"]


def test_indents_that_are_not_standard_levels_are_logged_at_debug(caplog):
    with caplog.at_level(logging.DEBUG, logger="app.ingestion.statutes.indiana"):
        units_of(RANKED_INDENTS_EXCERPT)

    assert caplog.messages == [
        "Title 0: paragraphs indented 0.2475in, a non-standard level",
        "Title 0: paragraphs indented 0.3725in, a non-standard level",
    ]


# IC 27-8-13-8 from 27.html (2026), verbatim but for removed layout attributes and spans and
# wrapped lines. Subsection (b) is indented 0.185in, the indent of editorial lines.
EDITORIAL_INDENT_EXCERPT = """
<div class="section" id="27-8-13-8"><span id="ic_number">IC 27-8-13-8</span>
<span id="shortdescription">Application of chapter</span></div>
<p style="">Sec. 8. (a) Except as otherwise specifically provided, this chapter applies to the
following:</p>
<p style=" margin-left: 0.31in">(1) All Medicare supplement policies delivered or issued for
delivery in Indiana on or after June 1, 1989.</p>
<p style=" margin-left: 0.31in">(2) All certificates issued under group Medicare supplement
policies that have been delivered or issued for delivery in Indiana.</p>
<p style=" margin-left: 0.185in">(b) This chapter does not apply to insurance policies or health
care benefit plans, including group conversion policies, provided to Medicare eligible persons
that are not marketed or held to be Medicare supplement policies or benefit plans.</p>
<p><i>As added by P.L.255-1989, SEC.5. Amended by P.L.126-1992, SEC.6.</i></p>
"""


def test_editorial_indent_on_a_line_of_law_is_not_a_nesting_level():
    labels = [unit.label for unit in units_of(EDITORIAL_INDENT_EXCERPT)]

    assert labels == ["(a)", "(a)(1)", "(a)(2)", "(b)"]


# --- Versions ------------------------------------------------------------------------------------


def test_only_the_version_in_force_on_as_of_is_yielded():
    parsed, _ = parse_fixture()

    versions = [section for section in parsed if section.section == "24-5-0.5-3"]

    # 24-5-0.5-3 is in force until 7-1-2026, -b from 7-1-2026 and -c from 1-1-2027.
    assert external_ids(versions) == ["24-5-0.5-3-b"]


def test_version_is_cited_by_its_section_number_and_linked_by_its_id(sections):
    version = sections["24-5-0.5-3-b"]

    assert version.section == "24-5-0.5-3"
    assert version.citation == "Ind. Code § 24-5-0.5-3"
    assert version.source_url.endswith("#24-5-0.5-3-b")


def test_effective_date_of_a_version_is_the_start_its_note_states(sections):
    assert sections["24-5-0.5-3-b"].effective_date == date(2026, 7, 1)


def test_version_note_is_kept_in_the_history_and_not_in_the_text(sections):
    version = sections["24-5-0.5-3-b"]
    note = (
        "Note: This version of section amended by P.L.145-2026, SEC.294, effective 7-1-2026. See "
        "also preceding version of this section amended by P.L.143-2026, SEC.1, effective until "
        "7-1-2026, and following version of this section amended by P.L.100-2026, SEC.13, "
        "effective 1-1-2027."
    )

    assert version.history.startswith("Formerly: Acts 1971, P.L.367, SEC.1. As amended by")
    assert version.history.endswith(f"P.L.145-2026, SEC.294. {note}")
    assert not any("Note:" in unit.text for unit in version.units)


def test_a_later_as_of_yields_the_version_in_force_then():
    parsed, _ = parse_fixture(as_of=LATER)

    versions = [section for section in parsed if section.section == "24-5-0.5-3"]

    assert external_ids(versions) == ["24-5-0.5-3-c"]


# Synthetic: two versions of IC 32-31-3-17 whose notes name when they start but not when they
# end. The 2026 Code always names the end as well; a later edition might not.
OPEN_ENDED_VERSIONS = """
<div class="section" id="32-31-3-17"><span id="ic_number">IC 32-31-3-17</span>
<span id="shortdescription">Waiver of chapter</span></div>
<p style=""><i>Note: This version of section effective 7-1-2026.</i></p>
<p style="">Sec. 17. A waiver of this chapter by a landlord or tenant is void.</p>
<div class="section" id="32-31-3-17-b"><span id="ic_number">IC 32-31-3-17</span>
<span id="shortdescription">Waiver of chapter</span></div>
<p style=""><i>Note: This version of section effective 1-1-2027.</i></p>
<p style="">Sec. 17. A waiver of this chapter by a landlord, a tenant, or an agent is void.</p>
"""


def test_of_two_dated_versions_in_force_only_the_later_start_is_law():
    skipped: Counter[str] = Counter()

    parsed = list(parse_title_html(title_file(OPEN_ENDED_VERSIONS), YEAR, LATER, skipped))

    assert external_ids(parsed) == ["32-31-3-17-b"]
    assert skipped == Counter({"expired_version": 1})


def test_undated_versions_with_one_number_are_all_yielded(sections):
    # Two different definitions were given the number 12-7-2.1-127.
    assert sections["12-7-2.1-127"].heading == '"Division"'
    assert sections["12-7-2.1-127-b"].heading == '"Drug"'
    assert sections["12-7-2.1-127-b"].section == "12-7-2.1-127"


def test_section_amended_for_a_later_date_is_a_future_version():
    # IC 12-7-2-34-b ("effective 7-1-2027") sits under chapter 12-7-2, whose note repeals it.
    parsed, skipped = parse_fixture(titles=["12"])

    assert "12-7-2-34-b" not in external_ids(parsed)
    assert skipped == Counter({"future_version": 1, "non_operative": 2})


def test_section_under_a_repealed_chapter_is_an_expired_version():
    # IC 31-9-2-84.8-b is in force by its own note ("effective 7-1-2026"), but chapter 31-9-2 has
    # been repealed.
    parsed, skipped = parse_fixture(titles=["31"])

    assert parsed == []
    assert skipped == Counter({"expired_version": 1})


def test_effective_line_postpones_a_section_until_its_date():
    # IC 24-16-1-1, its chapter and its article each open with "Effective 1-1-2027.".
    now, _ = parse_fixture(titles=["24"])
    later, _ = parse_fixture(as_of=LATER, titles=["24"])

    assert "24-16-1-1" not in external_ids(now)
    [section] = [section for section in later if section.external_id == "24-16-1-1"]
    assert section.effective_date == date(2027, 1, 1)
    assert section.history == "As added by P.L.100-2026, SEC.14. Effective 1-1-2027."


# IC 35-33-1-6 from 35.html (2026) without its 77 KB chart; layout attributes and spans removed,
# lines wrapped. The paragraph after the chart starts "Note:" but is law, not an italic note.
PLAIN_NOTE_EXCERPT = """
<div class="section" id="35-33-1-6"><span id="ic_number">IC 35-33-1-6</span>
<span id="shortdescription">Chart to determine detention time before release pending
trial</span></div>
<p style="">Sec. 6. A law enforcement agency may use the following chart to determine the minimum
number of hours that a person arrested for an alcohol-related offense should be detained before
his release pending trial:</p>
<p style="">Note: In order to find when a person will reach the legal blood or breath alcohol
level, find the blood or breath alcohol level reading in the left hand column, go across and find
where the blood or breath alcohol level reading is an alcohol concentration equivalent (as defined
in <a class="crossref" href="#9-13-2-2.4">IC 9-13-2-2.4</a>) to below eight-hundredths (0.08) gram
of alcohol per one hundred (100) milliliters of the person's blood or per two hundred ten (210)
liters of the person's breath, then read up that column to find the minimum number of hours
before the person can be released.</p>
<p><i>As added by P.L.77-1984, SEC.15. Amended by P.L.33-1997, SEC.21; P.L.1-2000, SEC.18;
P.L.175-2001, SEC.17.</i></p>
"""


def test_paragraph_that_starts_with_note_but_is_not_italic_is_text():
    units = units_of(PLAIN_NOTE_EXCERPT)

    assert units[1].text.startswith("Note: In order to find when a person will reach the legal")


def test_revisors_note_is_history_and_states_no_effective_date(sections):
    section = sections["6-2.5-15-5.7"]

    assert section.history == (
        "As added by P.L.178-2025, SEC.5. Revisor's Note: The effective date of IC 6-2.5-15-5.7 "
        "was changed to 1-1-2026 by P.L.213-2025, SEC.337."
    )
    assert section.units == [
        Unit(
            label="",
            text='As used in this chapter, "I-Light" has the meaning set forth in IC 8-1-32.7-3.',
            lead_in="",
        )
    ]
    assert section.effective_date is None


# --- Version notes -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("note", "window"),
    [
        pytest.param(
            "Note: This version of section effective until 7-1-2027. See also following version "
            "of this section, effective 7-1-2027.",
            VersionWindow(end=date(2027, 7, 1)),
            id="until-then-following",
        ),
        pytest.param(
            "Note: This version of section effective 7-1-2027. See also preceding version of this "
            "section, effective until 7-1-2027.",
            VersionWindow(start=date(2027, 7, 1)),
            id="from-then-preceding",
        ),
        pytest.param(
            "Note: This version of section effective until 7-1-2027. See also following repeal of "
            "this section, effective 7-1-2027.",
            VersionWindow(end=date(2027, 7, 1)),
            id="until-then-repeal",
        ),
        pytest.param(
            "Note: This repeal of section effective 7-1-2027. See also preceding version of this "
            "section, effective until 7-1-2027.",
            VersionWindow(start=date(2027, 7, 1), repealed=True),
            id="repeal-of-section",
        ),
        pytest.param(
            "Note: This version of section amended by P.L.143-2026, SEC.1, effective until "
            "7-1-2026. See also following version of this section amended by P.L.145-2026, "
            "SEC.294, effective 7-1-2026, and following version of this section amended by "
            "P.L.100-2026, SEC.13, effective 1-1-2027.",
            VersionWindow(end=date(2026, 7, 1)),
            id="amended-until",
        ),
        pytest.param(
            "Note: This version of section amended by P.L.145-2026, SEC.294, effective 7-1-2026. "
            "See also preceding version of this section amended by P.L.143-2026, SEC.1, effective "
            "until 7-1-2026, and following version of this section amended by P.L.100-2026, "
            "SEC.13, effective 1-1-2027.",
            VersionWindow(start=date(2026, 7, 1), end=date(2027, 1, 1)),
            id="amended-from-with-following",
        ),
        pytest.param(
            "Note: This version of section amended by P.L.100-2026, SEC.13, effective 1-1-2027. "
            "See also preceding version of this section amended by P.L.143-2026, SEC.1, effective "
            "until 7-1-2026, and preceding version of this section amended by P.L.145-2026, "
            "SEC.294, effective 7-1-2026.",
            VersionWindow(start=date(2027, 1, 1)),
            id="amended-from-last",
        ),
        pytest.param(
            "Note: This version of section added by P.L.145-2026, SEC.63. See also following "
            "version of this section added by P.L.145-2026, SEC.63.",
            VersionWindow(),
            id="undated",
        ),
        pytest.param(
            "Note: This version of section amended by P.L.230-2025, SEC.82. See also following "
            "repeal of this section by P.L.145-2026, SEC.28, effective 7-1-2027, and following "
            "repeal of this section by P.L.68-2025, SEC.136, effective 7-1-2028.",
            VersionWindow(end=date(2027, 7, 1)),
            id="first-following-ends-it",
        ),
        pytest.param(
            "Note: This version of section effective 7-1-2026. See also previous version of this "
            "section, effective until 7-1-2026.",
            VersionWindow(start=date(2026, 7, 1)),
            id="previous",
        ),
        pytest.param(
            "Note: This version of chapter repealed by P.L.145-2026, SEC.62. See also following "
            "version of this chapter, effective 7-1-2027.",
            VersionWindow(end=date(2027, 7, 1), repealed=True),
            id="chapter-repealed",
        ),
        pytest.param(
            "Note: This version of chapter repealed by P.L.14-2026, SEC.10. See also preceding "
            "version of this chapter amended by P.L.152-2026, SEC.212.",
            VersionWindow(repealed=True),
            id="chapter-repealed-undated",
        ),
        pytest.param(
            "Note: This version of chapter effective until 1-1-2027. See also following repeal of "
            "this chapter, effective 1-1-2027.",
            VersionWindow(end=date(2027, 1, 1)),
            id="chapter-until",
        ),
        pytest.param(
            "Effective 1-1-2027.",
            VersionWindow(start=date(2027, 1, 1)),
            id="effective-line",
        ),
    ],
)
def test_version_note_states_a_window(note, window):
    # Each note is a real one from the 2026 Code, with its line breaks made spaces.
    assert parse_version_note(note) == window


@pytest.mark.parametrize(
    ("window", "as_of", "in_force"),
    [
        pytest.param(VersionWindow(start=date(2026, 7, 1)), date(2026, 7, 1), True, id="start"),
        pytest.param(VersionWindow(start=date(2026, 7, 1)), date(2026, 6, 30), False, id="before"),
        pytest.param(VersionWindow(end=date(2026, 7, 1)), date(2026, 6, 30), True, id="last-day"),
        pytest.param(VersionWindow(end=date(2026, 7, 1)), date(2026, 7, 1), False, id="end"),
        pytest.param(VersionWindow(), AS_OF, True, id="undated"),
        pytest.param(VersionWindow(repealed=True), AS_OF, False, id="repealed"),
    ],
)
def test_version_is_in_force_from_its_start_day_until_before_its_end_day(window, as_of, in_force):
    assert is_in_force(window, as_of) is in_force


# --- Downloading and reading the zip -------------------------------------------------------------


@pytest.fixture(scope="module")
def code_zip() -> bytes:
    """A zip shaped like the Code's: the fixture as a title file, a PDF, and enough padding to be
    as big as a real download must be."""
    return zip_bytes(
        {
            f"{CODE_DIR}/32.html": FIXTURE.read_bytes(),
            PDF_MEMBER: b"%PDF-1.7",
            "padding.bin": bytes(MIN_ZIP_BYTES),
        }
    )


def test_code_zip_url_follows_the_published_pattern():
    assert code_zip_url(2026) == "https://iga.in.gov/ic/2026/2026-Indiana-Code-html.zip"


def test_download_code_saves_the_zip_in_the_data_dir(tmp_path, monkeypatch, code_zip):
    requested = stub_fetch(monkeypatch, code_zip)

    path = download_code(2026, data_dir=tmp_path)

    assert path == tmp_path / "2026-Indiana-Code-html.zip"
    assert zipfile.is_zipfile(path)
    assert requested == [code_zip_url(2026)]
    # The download goes to the .zip.part file first and is then renamed; no .part file remains.
    assert list(tmp_path.iterdir()) == [path]


def test_download_code_reuses_a_valid_zip_already_on_disk(tmp_path, monkeypatch, code_zip):
    on_disk = tmp_path / "2026-Indiana-Code-html.zip"
    on_disk.write_bytes(code_zip)
    forbid_fetch(monkeypatch)

    assert download_code(2026, data_dir=tmp_path) == on_disk


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(APP_SHELL, id="app-shell"),
        pytest.param(zip_bytes({f"{CODE_DIR}/32.html": b"<html></html>"}), id="small-zip"),
    ],
)
def test_download_code_rejects_a_download_that_is_not_the_code(tmp_path, monkeypatch, body):
    stub_fetch(monkeypatch, body)

    with pytest.raises(ValueError, match="User-Agent") as error:
        download_code(2026, data_dir=tmp_path)

    assert code_zip_url(2026) in str(error.value)
    # Nothing is left for a later run to trust: no zip and no .part file.
    assert list(tmp_path.iterdir()) == []


def test_parse_code_zip_selects_titles_by_their_header_not_their_file_name(tmp_path):
    # The fixture holds Titles 1, 6, 12, 15, 24, 31 and 32 but is stored as 32.html.
    zip_path = tmp_path / "code.zip"
    zip_path.write_bytes(zip_bytes({f"{CODE_DIR}/32.html": FIXTURE.read_bytes()}))

    title_32 = list(parse_code_zip(zip_path, YEAR, AS_OF, Counter(), titles=["32"]))
    title_1 = list(parse_code_zip(zip_path, YEAR, AS_OF, Counter(), titles=["1"]))

    assert external_ids(title_32) == ["32-31-3-3", "32-31-3-12"]
    assert external_ids(title_1) == ["1-1-5-6"]


def test_parse_code_zip_reads_title_files_in_numeric_order(tmp_path):
    # By name, "10.html" sorts before "9.html"; by number, 9 comes first.
    zip_path = tmp_path / "code.zip"
    members = {
        f"{CODE_DIR}/10.html": fixture_title("1"),
        f"{CODE_DIR}/9.html": fixture_title("32"),
        PDF_MEMBER: b"%PDF-1.7",
    }
    zip_path.write_bytes(zip_bytes(members))

    parsed = list(parse_code_zip(zip_path, YEAR, AS_OF, Counter()))

    assert external_ids(parsed) == ["32-31-3-3", "32-31-3-12", "1-1-5-6"]


def test_parse_code_zip_requires_title_files(tmp_path):
    zip_path = tmp_path / "code.zip"
    zip_path.write_bytes(zip_bytes({PDF_MEMBER: b"%PDF-1.7"}))

    with pytest.raises(ValueError, match="no title files"):
        list(parse_code_zip(zip_path, YEAR, AS_OF, Counter()))


def test_code_titles_lists_every_title_header_in_file_order(tmp_path):
    # 9.html is the whole fixture, seven titles in one file; real files hold one title each.
    zip_path = tmp_path / "code.zip"
    members = {
        f"{CODE_DIR}/10.html": fixture_title("6"),
        f"{CODE_DIR}/9.html": FIXTURE.read_bytes(),
        PDF_MEMBER: b"%PDF-1.7",
    }
    zip_path.write_bytes(zip_bytes(members))

    assert code_titles(zip_path) == ["1", "6", "12", "15", "24", "31", "32", "6"]

"""Specification of the U.S. Code parser in app/ingestion/statutes/uscode.py.

Most tests parse fixtures/uslm_sample.xml, trimmed from the official USLM files of release point
119-102not101; its header comment lists each excerpt and marks the synthetic sections. A few
tests use smaller real excerpts, inline below, for structures the fixture does not contain.
No test uses the network: the ones that download replace download.fetch with a fake, and every
zip is written to pytest's tmp_path.
"""

import io
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from app.ingestion.statutes.records import StatuteSection, Unit
from app.ingestion.statutes.uscode import (
    USLM_NAMESPACE,
    ReleasePoint,
    discover_release_point,
    download_title,
    find_release_point_in_page,
    flatten_text,
    parse_release_point,
    parse_title_zip,
    parse_uslm,
    release_date_in_page,
    title_zip_url,
)
from tests.ingestion.helpers import forbid_fetch, stub_fetch, zip_bytes

FIXTURE = Path(__file__).parent / "fixtures" / "uslm_sample.xml"
EN_DASH = "\u2013"
FRACTION_SLASH = "\u2044"
RELEASE_POINT = ReleasePoint(congress="119", token="102not101")
# .test is a reserved domain that never resolves, so even a request that got past the fake fetch
# could not reach a real server.
EXAMPLE_BASE_URL = "https://example.test/download/"


def parse_fixture() -> tuple[list[StatuteSection], Counter[str]]:
    skipped: Counter[str] = Counter()
    with FIXTURE.open("rb") as xml:
        sections = list(parse_uslm(xml, skipped))
    return sections, skipped


@pytest.fixture(scope="module")
def sections() -> dict[str, StatuteSection]:
    """The sections the fixture yields, keyed by section number."""
    parsed, _ = parse_fixture()
    return {section.section: section for section in parsed}


def uslm_document(main: str) -> io.BytesIO:
    """A minimal USLM document whose <main> element holds `main`."""
    document = f'<uscDoc xmlns="{USLM_NAMESPACE}"><main>{main}</main></uscDoc>'
    return io.BytesIO(document.encode("utf-8"))


def units_of(body: str) -> list[Unit]:
    """The units parse_uslm yields for a section whose body is `body`.

    The body is wrapped in a minimal one-section document; its title and section numbers are
    placeholders.
    """
    document = uslm_document(
        '<title identifier="/us/usc/t0">'
        f'<section identifier="/us/usc/t0/s0">{body}</section></title>'
    )
    [section] = parse_uslm(document, Counter())
    return section.units


# --- Which sections are yielded ------------------------------------------------------------------


def test_only_operative_sections_are_yielded_in_document_order():
    parsed, skipped = parse_fixture()

    assert [section.section for section in parsed] == ["113", "116", "7589", "210-1"]
    assert skipped == Counter({"non_operative": 1, "malformed": 2})


def test_malformed_sections_are_logged_with_their_identifier(caplog):
    with caplog.at_level(logging.WARNING, logger="app.ingestion.statutes.uscode"):
        parse_fixture()

    assert caplog.messages == [
        "Skipping section <no identifier>: no identifier",
        "Skipping section /us/usc/t4/s9999: empty body",
    ]


def test_unknown_status_is_logged_and_skipped_as_non_operative(caplog):
    # "superseded" is not one of NON_OPERATIVE_STATUSES. The section has a body, so its status
    # alone is the reason it is skipped.
    document = uslm_document(
        '<title identifier="/us/usc/t4">'
        '<section identifier="/us/usc/t4/s1" status="superseded">'
        "<content>Text of a section.</content></section></title>"
    )
    skipped: Counter[str] = Counter()

    with caplog.at_level(logging.WARNING, logger="app.ingestion.statutes.uscode"):
        parsed = list(parse_uslm(document, skipped))

    assert parsed == []
    assert skipped == Counter({"non_operative": 1})
    [record] = caplog.records
    assert record.name == "app.ingestion.statutes.uscode"
    assert record.levelno == logging.WARNING
    assert "unrecognised status" in record.getMessage()
    assert "/us/usc/t4/s1" in record.getMessage()


def test_sections_quoted_in_notes_are_not_yielded():
    parsed, _ = parse_fixture()

    assert all(section.external_id for section in parsed)
    # Only the quoted 1985 Act in the notes of 4 U.S.C. § 113 mentions a personal property tax.
    assert not any("personal property tax" in section.text for section in parsed)


def test_document_that_is_not_uslm_is_rejected():
    with pytest.raises(ValueError, match="Not a USLM document"):
        list(parse_uslm(io.BytesIO(b"<html><body>Under Maintenance</body></html>"), Counter()))


def test_section_outside_a_code_title_is_rejected():
    # Without a title element there is no title number to build the section's citation from.
    document = uslm_document(
        '<section identifier="/us/usc/t4/s1"><content>Text of a section.</content></section>'
    )

    with pytest.raises(ValueError, match="outside a Code title"):
        list(parse_uslm(document, Counter()))


# --- Section metadata ----------------------------------------------------------------------------


def test_section_metadata_is_read_exactly(sections):
    section = sections["113"]

    assert section.external_id == "/us/usc/t4/s113"
    assert section.jurisdiction == "US-FED"
    assert section.code_title == "4"
    assert section.title_name == "FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES"
    assert section.section == "113"
    assert section.citation == "4 U.S.C. § 113"
    assert section.heading == "Residence of Members of Congress for State income tax laws"
    assert section.history == "(Added Pub. L. 95–67, § 1(a), July 19, 1977, 91 Stat. 271.)"
    assert section.effective_date is None
    assert section.source_url == (
        "https://uscode.house.gov/view.xhtml"
        "?req=granuleid:USC-prelim-title4-section113&num=0&edition=prelim"
    )


def test_each_section_takes_the_number_and_name_of_its_own_title(sections):
    section = sections["7589"]

    assert (section.code_title, section.title_name) == ("42", "THE PUBLIC HEALTH AND WELFARE")


def test_en_dash_in_section_number_becomes_an_ascii_hyphen(sections):
    section = sections["210-1"]

    assert section.section == "210-1"
    assert section.citation == "42 U.S.C. § 210-1"
    assert section.source_url == (
        "https://uscode.house.gov/view.xhtml"
        "?req=granuleid:USC-prelim-title42-section210-1&num=0&edition=prelim"
    )
    assert section.external_id == f"/us/usc/t42/s210{EN_DASH}1"  # verbatim, as in the file


# --- Units ---------------------------------------------------------------------------------------


def test_units_are_in_document_order_with_full_labels(sections):
    labels = [unit.label for unit in sections["113"].units]

    assert labels == ["(a)", "(a)(1)", "(a)(2)", "(a)", "(b)", "(b)(1)", "(b)(2)"]


def test_unit_text_starts_with_its_own_number_only(sections):
    paragraph_a1 = sections["113"].units[1]

    assert paragraph_a1.label == "(a)(1)"
    assert paragraph_a1.text == (
        "(1) treat such Member as a resident or domiciliary of such State or political "
        "subdivision thereof; or"
    )


def test_continuation_is_a_separate_unit_after_the_paragraphs_it_closes(sections):
    units = sections["113"].units

    assert units[2].label == "(a)(2)"
    assert units[3] == Unit(
        label="(a)",
        text="unless such Member represents such State or a district in such State.",
        lead_in=units[0].text,
    )


def test_lead_in_is_the_text_of_the_enclosing_unit(sections):
    subsection_a, paragraph_a1 = sections["113"].units[:2]

    assert paragraph_a1.lead_in == subsection_a.text


def test_top_level_units_have_no_lead_in(sections):
    units = sections["113"].units
    subsection_a, subsection_b = units[0], units[4]

    assert (subsection_a.label, subsection_a.lead_in) == ("(a)", "")
    assert (subsection_b.label, subsection_b.lead_in) == ("(b)", "")


def test_notes_and_source_credit_are_not_body_text(sections):
    text = sections["113"].text

    assert "Statutory Notes" not in text
    assert "91 Stat. 271" not in text


# 4 U.S.C. § 118 from usc04.xml (119-102not101); layout attributes removed, lines wrapped.
SECTION_CHAPEAU_EXCERPT = """
<num value="118">§ 118.</num><heading> Limitations</heading>
<chapeau>Sections 116 through 126 of this title do not—</chapeau>
<paragraph><num value="1">(1)</num><content> provide authority to a taxing jurisdiction to
impose a tax, charge, or fee that the laws of such jurisdiction do not authorize such
jurisdiction to impose; or</content></paragraph>
<paragraph><num value="2">(2)</num><content> modify, impair, supersede, or authorize the
modification, impairment, or supersession of the law of any taxing jurisdiction pertaining to
taxation except as expressly provided in sections 116 through 126 of this title.</content>
</paragraph>
"""


def test_text_directly_under_a_section_is_an_unlabelled_unit():
    units = units_of(SECTION_CHAPEAU_EXCERPT)

    assert units[0] == Unit(
        label="", text="Sections 116 through 126 of this title do not—", lead_in=""
    )
    assert [unit.label for unit in units[1:]] == ["(1)", "(2)"]


def test_section_chapeau_is_the_lead_in_of_the_numbered_units_after_it():
    chapeau, paragraph_1, paragraph_2 = units_of(SECTION_CHAPEAU_EXCERPT)

    assert chapeau.lead_in == ""
    assert paragraph_1.lead_in == chapeau.text
    assert paragraph_2.lead_in == chapeau.text


# 42 U.S.C. § 1395i–3(f)(2)(B)(iii) from usc42.xml (119-102not101), trimmed to subclause (I)
# and its first two levels; enclosing elements and layout attributes removed, lines wrapped.
LEVEL_EXCERPT = """
<clause><num value="iii">(iii)</num><chapeau> subject to subparagraphs (C) and (D), shall
prohibit approval of such a program—</chapeau><subclause><num value="I">(I)</num><chapeau>
offered by or in a skilled nursing facility which, within the previous 2 years—</chapeau>
<level><num value="a">(a)</num><content> has operated under a waiver under subsection
(b)(4)(C)(ii)(II);</content></level>
<level><num value="b">(b)</num><content> has been subject to an extended (or partial extended)
survey under subsection (g)(2)(B)(i) or <ref href="/us/usc/t42/s1396r/g/2/B/i">section
1396r(g)(2)(B)(i) of this title</ref>, unless the survey shows that the facility is in
compliance with the requirements of subsections (b), (c), and (d) of this section; or</content>
</level>
</subclause></clause>
"""


def test_generic_level_elements_below_subitem_become_units():
    units = units_of(LEVEL_EXCERPT)

    assert [unit.label for unit in units] == ["(iii)", "(iii)(I)", "(iii)(I)(a)", "(iii)(I)(b)"]
    assert units[2].text == "(a) has operated under a waiver under subsection (b)(4)(C)(ii)(II);"


def test_lead_in_joins_the_text_of_every_enclosing_unit():
    clause, subclause, level_a, _ = units_of(LEVEL_EXCERPT)

    assert level_a.lead_in == f"{clause.text} {subclause.text}"


# 42 U.S.C. § 6928(f)(2) from usc42.xml (119-102not101); layout attributes removed, lines wrapped.
PROVISO_EXCERPT = """
<paragraph><num value="2">(2)</num><chapeau> In determining whether a defendant who is a
natural person knew that his conduct placed another person in imminent danger of death or
serious bodily injury—</chapeau>
<subparagraph><num value="A">(A)</num><content> the person is responsible only for actual
awareness or actual belief that he possessed; and</content></subparagraph>
<subparagraph><num value="B">(B)</num><content> knowledge possessed by a person other than the
defendant but not by the defendant himself may not be attributed to the defendant;</content>
</subparagraph>
<proviso><i>Provided</i>, That in proving the defendant’s possession of actual knowledge,
circumstantial evidence may be used, including evidence that the defendant took affirmative
steps to shield himself from relevant information.</proviso>
</paragraph>
"""


def test_proviso_is_a_unit_after_the_children_it_qualifies():
    units = units_of(PROVISO_EXCERPT)

    assert [unit.label for unit in units] == ["(2)", "(2)(A)", "(2)(B)", "(2)"]
    assert units[3].text.startswith("Provided, That in proving the defendant’s possession")


# --- Text flattening -----------------------------------------------------------------------------


def test_subsection_heading_with_inline_markup_is_flattened(sections):
    # Subsection (b) of 4 U.S.C. § 116, whose source heading is
    # <heading> <inline class="small-caps">General Exceptions</inline>.—</heading>.
    # The markup must add no space: "Exceptions" and the period after it stay together.
    subsection_b = sections["116"].units[1]

    assert subsection_b.label == "(b)"
    assert subsection_b.text.startswith("(b) General Exceptions.—")


def test_inline_footnote_is_dropped_and_its_sentence_kept(sections):
    text = sections["116"].units[0].text

    assert "This section through 126 of this title" in text
    assert "1 126" not in text
    assert "So in original" not in text


def test_repeated_footnote_markers_are_dropped(sections):
    # Subsection (b) refers to the footnote of subsection (a) again, with a bare <sup>1</sup>.
    subsection_b = sections["116"].units[1]

    assert subsection_b.label == "(b)"
    assert "This section through 126 of this title do not apply to—" in subsection_b.text
    assert "1 126" not in subsection_b.text


# One sentence of 42 U.S.C. § 2297h–10 from usc42.xml (119-102not101); lines wrapped.
SUPERSCRIPT_EXCERPT = """
<content>The quantity of such uranium hexafluoride delivered to the Secretary shall be based on
a tails assay of 0.30 U<sup>235</sup>.</content>
"""


def test_genuine_superscripts_are_kept():
    [unit] = units_of(SUPERSCRIPT_EXCERPT)

    assert unit.text.endswith("shall be based on a tails assay of 0.30 U235.")


# Two pieces of 42 U.S.C. § 402 from usc42.xml (119-102not101): the end of the sentence that
# defines footnote 1, and subparagraph (w)(6)(A), whose fraction 1/12 has 1 as its numerator.
# Enclosing elements and layout attributes removed, lines wrapped.
FRACTION_EXCERPT = f"""
<content>pursuant to his conviction of an offense (committed after the effective date of this
sentence <ref class="footnoteRef" idref="fn002555">1</ref><note type="footnote"
id="fn002555"><num>1</num> See References in Text note below.</note> ) which constituted a
felony under applicable law.</content>
<subparagraph><num value="A">(A)</num><content> <sup>1</sup>{FRACTION_SLASH}<sub>12</sub> of 1
percent in the case of an individual who first becomes eligible for an old-age insurance benefit
in any calendar year before 1979;</content></subparagraph>
"""


def test_fraction_numerator_that_shares_a_footnote_number_is_kept():
    fraction = units_of(FRACTION_EXCERPT)[-1]

    assert fraction.text.startswith(f"(A) 1{FRACTION_SLASH}12 of 1 percent in the case of")


def test_table_cells_are_joined_with_pipes_and_rows_with_newlines(sections):
    # In the source, adjacent cells have no space between them, and the second header cell
    # holds two <p> elements ("Number of Clean-Fuel", "Vehicles") with no space between them.
    assert (
        "meet or exceed the following schedule:\n"
        "Model Years | Number of Clean-Fuel Vehicles\n"
        "1996, 1997, 1998 | 150,000 vehicles\n"
        "1999 and thereafter | 300,000 vehicles"
    ) in sections["7589"].text


# The table in 42 U.S.C. § 6313(c)(2) from usc42.xml (119-102not101), trimmed to its blank
# header row and first two rows; layout attributes removed.
SPACER_ROW_TABLE = """<table xmlns="http://www.w3.org/1999/xhtml">
<thead><tr><th><p> </p></th><th><p> </p></th></tr></thead>
<tbody>
<tr><td><p><span>Refrigerators with solid doors</span></p></td><td><p>0.10 V + 2.04</p></td></tr>
<tr><td><p>Refrigerators with transparent doors</p></td><td><p>0.12 V + 3.34</p></td></tr>
</tbody></table>"""


def test_table_rows_with_only_blank_cells_are_dropped():
    assert flatten_text(ET.fromstring(SPACER_ROW_TABLE)) == (
        "Refrigerators with solid doors | 0.10 V + 2.04\n"
        "Refrigerators with transparent doors | 0.12 V + 3.34"
    )


# --- Release points ------------------------------------------------------------------------------


def test_release_point_name_round_trips():
    release_point = parse_release_point("119-102not101")

    assert release_point == ReleasePoint(congress="119", token="102not101")
    assert release_point.name == "119-102not101"
    assert release_point.path == "us/pl/119/102not101"


def test_malformed_release_point_name_is_rejected():
    with pytest.raises(ValueError, match="Not a release point name"):
        parse_release_point("119/102not101")


def test_release_point_is_read_from_the_all_titles_link():
    page = '<a href="releasepoints/us/pl/119/102not101/xml_uscAll@119-102not101.zip">XML</a>'

    assert find_release_point_in_page(page) == ReleasePoint(congress="119", token="102not101")


def test_page_without_the_all_titles_link_is_rejected():
    maintenance_page = "<html><body><h1>Under Maintenance</h1></body></html>"

    with pytest.raises(ValueError, match="no xml_uscAll release point link"):
        find_release_point_in_page(maintenance_page)


def test_release_date_is_read_from_todays_download_page():
    # The sentence of the page as served on 2026-11-11, in its written-out format.
    page = (Path(__file__).parent / "fixtures" / "uscode_download_page_excerpt.html").read_text()

    assert release_date_in_page(page, ReleasePoint("119", "138")) == date(2026, 11, 3)


def test_release_date_is_read_in_the_numeric_format_and_by_the_law_a_token_names():
    # The page archived in August 2026 wrote month/day/year, and named the law, not the token.
    page = "<p>All files are current through Public Law 119-102 (07/12/2026).</p>"

    assert release_date_in_page(page, ReleasePoint("119", "102not101")) == date(2026, 7, 12)


@pytest.mark.parametrize(
    "page",
    [
        pytest.param("<h3>Public Law 119-138</h3>", id="no-date"),
        pytest.param("current through Public Law 119-13 (May 1, 2026)", id="another-law"),
        pytest.param("current through Public Law 119-138 (02/30/2026)", id="no-such-day"),
        pytest.param("current through Public Law 119-138 (Smarch 3, 2026)", id="no-such-month"),
    ],
)
def test_page_without_a_date_for_the_release_point_gives_none(page):
    assert release_date_in_page(page, ReleasePoint("119", "138")) is None


def test_title_zip_url_follows_the_release_point_layout():
    url = title_zip_url(4, ReleasePoint(congress="119", token="102not101"))

    assert url == (
        "https://uscode.house.gov/download/"
        "releasepoints/us/pl/119/102not101/xml_usc04@119-102not101.zip"
    )


# --- Fetching and zips ---------------------------------------------------------------------------


def test_discover_release_point_reads_the_page_at_its_new_address_first(monkeypatch):
    page = b'<a href="releasepoints/us/pl/119/102not101/xml_uscAll@119-102not101.zip">XML</a>'
    requested = stub_fetch(monkeypatch, page)

    assert discover_release_point(EXAMPLE_BASE_URL) == RELEASE_POINT
    # Since 2026-11-11 the page lives beside the download area, not inside it.
    assert requested == ["https://example.test/download.html"]


def test_discover_release_point_names_both_pages_in_its_error(monkeypatch):
    stub_fetch(monkeypatch, b"<html><body><h1>Under Maintenance</h1></body></html>")

    with pytest.raises(ValueError, match="no xml_uscAll release point link") as error:
        discover_release_point(EXAMPLE_BASE_URL)

    assert "https://example.test/download.html" in str(error.value)
    assert "https://example.test/download/download.shtml" in str(error.value)


def test_download_title_saves_the_fetched_zip_under_the_release_point(tmp_path, monkeypatch):
    requested = stub_fetch(monkeypatch, zip_bytes({"usc04.xml": b"<uscDoc/>"}))

    path = download_title(4, RELEASE_POINT, base_url=EXAMPLE_BASE_URL, data_dir=tmp_path)

    assert path == tmp_path / "119-102not101" / "usc04.zip"
    assert zipfile.is_zipfile(path)
    assert requested == [title_zip_url(4, RELEASE_POINT, EXAMPLE_BASE_URL)]
    # The download goes to usc04.zip.part first and is then renamed; no .part file may remain.
    assert list(path.parent.iterdir()) == [path]


def test_download_title_reuses_a_valid_zip_already_on_disk(tmp_path, monkeypatch):
    on_disk = tmp_path / "119-102not101" / "usc04.zip"
    on_disk.parent.mkdir()
    on_disk.write_bytes(zip_bytes({"usc04.xml": b"<uscDoc/>"}))
    forbid_fetch(monkeypatch)

    assert download_title(4, RELEASE_POINT, data_dir=tmp_path) == on_disk


def test_download_title_rejects_a_download_that_is_not_a_zip(tmp_path, monkeypatch):
    # While it is under maintenance the site answers with an HTML page, not an error status.
    stub_fetch(monkeypatch, b"<html>Under Maintenance</html>")
    url = title_zip_url(4, RELEASE_POINT, EXAMPLE_BASE_URL)

    with pytest.raises(ValueError, match="not a zip file") as error:
        download_title(4, RELEASE_POINT, base_url=EXAMPLE_BASE_URL, data_dir=tmp_path)

    assert url in str(error.value)
    # Nothing is left for a later run to trust: no usc04.zip and no usc04.zip.part.
    assert list((tmp_path / "119-102not101").glob("usc04.zip*")) == []


def test_parse_title_zip_yields_the_sections_of_its_single_xml_member(tmp_path):
    # The fixture stands in for the one XML file of a title's zip.
    zip_path = tmp_path / "usc04.zip"
    zip_path.write_bytes(zip_bytes({"usc04.xml": FIXTURE.read_bytes()}))
    skipped: Counter[str] = Counter()

    parsed = list(parse_title_zip(zip_path, skipped))

    assert [section.section for section in parsed] == ["113", "116", "7589", "210-1"]
    assert skipped == Counter({"non_operative": 1, "malformed": 2})


@pytest.mark.parametrize(
    "members",
    [
        pytest.param({"usc04.xml": b"<uscDoc/>", "usc05.xml": b"<uscDoc/>"}, id="two-xml-files"),
        pytest.param({"readme.txt": b"No XML in this zip."}, id="no-xml-file"),
    ],
)
def test_parse_title_zip_requires_exactly_one_xml_member(tmp_path, members):
    zip_path = tmp_path / "usc04.zip"
    zip_path.write_bytes(zip_bytes(members))

    with pytest.raises(ValueError, match=re.escape("exactly one .xml file")):
        list(parse_title_zip(zip_path, Counter()))

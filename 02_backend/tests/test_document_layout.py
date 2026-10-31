"""Reviewed synthetic geometry cases; no private PDFs are copied into the repo."""

import pytest

from app.services.document_layout import DocumentLayout, LayoutLine, split_layout_clauses


def fixture(lines):
    text = ""
    geometry = []
    for value, size, bold, top, page in lines:
        if text:
            text += "\n\n"
        start = len(text)
        text += value
        geometry.append(
            LayoutLine(
                start=start,
                end=len(text),
                page=page,
                x0=40,
                top=top,
                x1=540,
                bottom=top + size,
                page_width=600,
                page_height=800,
                size=size,
                bold=bold,
            )
        )
    return text, DocumentLayout(lines=geometry)


BODY = "This is ordinary body text that explains the terms without adding another heading. " * 4


def test_hierarchy_attaches_parent_headings_to_child_content():
    text, layout = fixture(
        [
            ("Terms", 24, True, 40, 1),
            (BODY, 12, False, 90, 1),
            ("Interpretation and Definitions", 18, True, 180, 1),
            ("Definitions", 14, True, 220, 1),
            (BODY, 12, False, 260, 1),
            ("Termination", 18, True, 340, 1),
            (BODY, 12, False, 390, 1),
        ]
    )
    clauses = split_layout_clauses(text, layout)
    assert [c.heading for c in clauses] == ["Terms", "Definitions", "Termination"]
    assert clauses[1].heading_path == ("Terms", "Interpretation and Definitions", "Definitions")
    assert clauses[1].text.startswith("Interpretation and Definitions")
    assert "Interpretation and Definitions" not in clauses[0].text
    assert "".join(c.text for c in clauses) == text


def test_bold_prose_and_plain_titlecase_are_not_enough_to_make_headings():
    text, layout = fixture(
        [
            ("User Accounts", 18, True, 40, 1),
            (BODY, 12, False, 90, 1),
            ("Therefore, keep the account details accurate", 12, True, 180, 1),
            ("An Ordinary Title Case Line", 12, False, 220, 1),
            (BODY, 12, False, 260, 1),
        ]
    )
    clauses = split_layout_clauses(text, layout)
    assert [c.heading for c in clauses] == ["User Accounts"]
    assert "".join(c.text for c in clauses) == text


def test_uncertain_structure_falls_back_to_unlabeled_paragraphs():
    text, layout = fixture([("Possibly A Heading", 12, False, 40, 1), (BODY, 12, False, 80, 1)])
    clauses = split_layout_clauses(text, layout)
    assert all(c.heading is None for c in clauses)
    assert "".join(c.text for c in clauses) == text


def test_contents_and_years_do_not_become_section_headings():
    text, layout = fixture(
        [
            ("Contents", 18, True, 40, 1),
            ("1. Accounts", 12, False, 90, 1),
            ("2. Termination", 12, False, 120, 1),
            ("3. Notices", 12, False, 150, 1),
            ("Accounts", 18, True, 220, 1),
            (BODY, 12, False, 260, 1),
            ("1986. The station was built that year.", 12, False, 330, 1),
        ]
    )
    clauses = split_layout_clauses(text, layout)
    assert [c.heading for c in clauses] == ["Accounts"]
    assert "".join(c.text for c in clauses) == text


def test_repeated_margin_headers_are_preserved_but_not_promoted():
    text, layout = fixture(
        [
            (value, size, bold, top, page)
            for page in range(1, 4)
            for value, size, bold, top in [
                ("Company Template", 16, True, 10),
                (f"Section {page} Accounts", 16, True, 150),
                (BODY, 12, False, 200),
            ]
        ]
    )
    clauses = split_layout_clauses(text, layout)
    assert not any(c.heading == "Company Template" for c in clauses)
    assert "".join(c.text for c in clauses) == text


def test_long_section_continuations_keep_same_parent_and_section_number():
    lines = [("Accounts", 18, True, 40, 1)]
    lines += [(BODY * 8, 12, False, 100 + i * 50, 1) for i in range(4)]
    text, layout = fixture(lines)
    clauses = split_layout_clauses(text, layout)
    assert len(clauses) > 1
    assert not clauses[0].is_continuation
    assert all(c.is_continuation for c in clauses[1:])
    assert {c.section_position for c in clauses} == {1}
    assert all(c.heading_path == ("Accounts",) for c in clauses)
    assert "".join(c.text for c in clauses) == text


def test_geometry_ranges_must_match_stored_text():
    text, layout = fixture([("Accounts", 18, True, 40, 1)])
    layout.lines[0].end = len(text) + 1
    with pytest.raises(ValueError, match="layout ranges"):
        split_layout_clauses(text, layout)


def test_byline_is_not_a_section_when_followed_by_an_affiliation():
    text, layout = fixture(
        [
            ("Document Title", 30, True, 40, 1),
            ("Alice Smith and Bob Jones", 18, False, 90, 1),
            ("Department of Computing", 12, False, 120, 1),
            (BODY, 12, False, 160, 1),
            ("Introduction", 18, True, 240, 1),
            (BODY, 12, False, 280, 1),
        ]
    )
    clauses = split_layout_clauses(text, layout)
    assert all(c.heading != "Alice Smith and Bob Jones" for c in clauses)
    assert "".join(c.text for c in clauses) == text

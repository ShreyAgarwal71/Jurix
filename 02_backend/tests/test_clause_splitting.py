from itertools import pairwise

import pytest

from app.services.clause_splitting import split_clauses


@pytest.mark.parametrize(
    "text,headings",
    [
        ("1. Rent\nMonthly.\n2. Term\nOne year.", ["1. Rent", "2. Term"]),
        ("Intro\n\n1.1 Rent\nMonthly.\n(a) Term\nOne year.", ["1.1 Rent", "(a) Term"]),
        (
            "ARTICLE IV Rent\nMonthly.\nSection 2 Term\nOne year.",
            ["ARTICLE IV Rent", "Section 2 Term"],
        ),
        ("\n\nFirst 🏠 paragraph.\n\n\n\nSecond.\n\n", [None, None]),
        ("Single paragraph.", [None]),
        ("Pay within\n60 days after signing.", [None]),
        ("  1. Rent\nMonthly.\n\t2. Term\nOne year.\n", ["1. Rent", "2. Term"]),
    ],
)
def test_split_preserves_document_partition(text, headings):
    clauses = split_clauses(text)
    assert [clause.heading for clause in clauses] == headings
    assert [clause.position for clause in clauses] == list(range(1, len(clauses) + 1))
    assert "".join(clause.text for clause in clauses) == text
    assert clauses[0].start_char == 0
    assert clauses[-1].end_char == len(text)
    assert all(c.text == text[c.start_char : c.end_char] for c in clauses)
    assert all(a.end_char == b.start_char for a, b in pairwise(clauses))


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_blank_text_has_no_clauses(text):
    assert split_clauses(text) == []


def assert_coverage(text, clauses):
    assert "".join(c.text for c in clauses) == text
    assert all(c.text == text[c.start_char : c.end_char] for c in clauses)
    assert all(a.end_char == b.start_char for a, b in pairwise(clauses))


def test_unnumbered_terms_headings_group_their_paragraphs():
    text = "Terms of Service\n\nRead this agreement.\n\nUser Accounts\n\nProvide accurate details.\n\nKeep the password safe.\n\nTermination\n\nAccess may end."
    clauses = split_clauses(text)
    assert [c.heading for c in clauses] == ["Terms of Service", "User Accounts", "Termination"]
    assert "Keep the password safe." in clauses[1].text
    assert_coverage(text, clauses)


def test_contents_entries_are_not_treated_as_the_body_sections():
    text = "Contents\n\n1. Abstract\n2. Introduction\n3. References\n\nAbstract\n\nThis paper describes architecture.\n\nIntroduction\n\nSystems evolve over time.\n\nReferences\n\nSee the original works."
    clauses = split_clauses(text)
    assert not any(c.heading and c.heading.startswith(("1.", "2.", "3.")) for c in clauses)
    assert any(c.heading == "Introduction" and "Systems evolve" in c.text for c in clauses)
    assert_coverage(text, clauses)


def test_contents_detection_does_not_discard_real_adjacent_numbered_clauses():
    text = "1. Pay rent.\n2. Maintain the premises.\n3. Give notice."
    assert len(split_clauses(text)) == 3
    assert_coverage(text, split_clauses(text))


def test_year_at_start_of_wrapped_line_is_not_a_heading():
    text = "History\n\nThe station was built in\n1986. Its final module arrived later.\n\nConclusion\n\nThe example illustrates change."
    clauses = split_clauses(text)
    assert [c.heading for c in clauses] == ["History", "Conclusion"]
    assert_coverage(text, clauses)


def test_heading_and_immediate_subheading_are_not_separate_empty_sections():
    text = "Interpretation and Definitions\n\nInterpretation\n\nCapitalized words have defined meanings.\n\nDefinitions\n\nCompany means the provider."
    clauses = split_clauses(text)
    assert len(clauses) == 2
    assert "Interpretation\n" in clauses[0].text
    assert "Capitalized words" in clauses[0].text
    assert_coverage(text, clauses)


def test_centered_heading_after_wrapped_prose_is_recognized():
    text = "Abstract\n\nThis paragraph ends here.\n                         Introduction\n\nThis is the body."
    clauses = split_clauses(text)
    assert [c.heading for c in clauses] == ["Abstract", "Introduction"]
    assert_coverage(text, clauses)


def test_long_section_is_broken_only_at_paragraph_boundaries():
    paragraph = "A complete sentence. " * 100
    text = "User Accounts\n\n" + "\n\n".join([paragraph] * 8)
    clauses = split_clauses(text)
    assert len(clauses) > 1
    assert all(len(c.text) <= 6000 for c in clauses)
    assert all(c.text.endswith("\n\n") for c in clauses[:-1])
    assert_coverage(text, clauses)


def test_one_long_paragraph_is_not_truncated_to_meet_soft_size_target():
    text = "1. Obligations\n" + "Text " * 2000
    clauses = split_clauses(text)
    assert len(clauses) == 1
    assert_coverage(text, clauses)

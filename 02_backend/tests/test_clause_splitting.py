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

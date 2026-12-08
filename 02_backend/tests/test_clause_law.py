from types import SimpleNamespace
from typing import get_args
from unittest.mock import Mock

import pytest

from app.services import clause_law
from app.services.clause_law import (
    CATEGORY_SEARCH_TEXT,
    FlaggedCategory,
    law_search_text,
)


def candidate(source_type, citation):
    # A fake search result: find_clause_law reads the source from fused.candidate.row.
    row = SimpleNamespace(source_type=source_type, citation=citation)
    return SimpleNamespace(candidate=SimpleNamespace(row=row))


def built_hit(db, fused, rank, cache):
    # Stands in for hit_for: the built hit keeps its candidate's source and its rank.
    row = fused.candidate.row
    return SimpleNamespace(
        fused=fused, rank=rank, source_type=row.source_type, citation=row.citation
    )


@pytest.mark.parametrize("scope", ["US-IN", "US-FED"])
def test_lookup_uses_scope_and_limits_sources(monkeypatch, scope):
    db = Mock()
    ranked = [candidate("case", f"Case {n}") for n in range(5)]
    search = Mock(return_value=ranked)
    formatter = Mock(side_effect=built_hit)
    monkeypatch.setattr(clause_law, "search", search)
    monkeypatch.setattr(clause_law, "hit_for", formatter)
    result = clause_law.find_clause_law(db, "auto_renewal", "Renews annually.", scope)
    search.assert_called_once_with(db, law_search_text("auto_renewal", "Renews annually."), scope)
    assert [(hit.fused, hit.rank) for hit in result] == list(zip(ranked[:3], [1, 2, 3]))
    assert formatter.call_count == 3
    caches = [call.args[3] for call in formatter.call_args_list]
    assert all(cache is caches[0] for cache in caches)


def test_two_hits_under_one_case_citation_are_listed_once(monkeypatch):
    first_chunk = candidate("case", "Smith v. Jones, 1 N.E.3d 1")
    ranked = [
        first_chunk,
        candidate("case", "Smith v. Jones, 1 N.E.3d 1"),
        candidate("statute", "Ind. Code 24-5-0.5-3"),
        candidate("case", "Doe v. Roe, 2 N.E.3d 2"),
        candidate("case", "Lee v. Park, 3 N.E.3d 3"),
    ]
    monkeypatch.setattr(clause_law, "search", Mock(return_value=ranked))
    formatter = Mock(side_effect=built_hit)
    monkeypatch.setattr(clause_law, "hit_for", formatter)
    result = clause_law.find_clause_law(Mock(), "auto_renewal", "Renews annually.", "US-IN")
    assert [hit.citation for hit in result] == [
        "Smith v. Jones, 1 N.E.3d 1",
        "Ind. Code 24-5-0.5-3",
        "Doe v. Roe, 2 N.E.3d 2",
    ]
    assert [hit.rank for hit in result] == [1, 2, 3]
    assert result[0].fused is first_chunk
    # Only kept hits are built: the duplicate is skipped before hit_for.
    assert formatter.call_count == 3


def test_two_hits_under_one_citation_give_one_hit(monkeypatch):
    ranked = [candidate("statute", "Ind. Code 24-5-0.5-3")] * 2
    monkeypatch.setattr(clause_law, "search", Mock(return_value=ranked))
    monkeypatch.setattr(clause_law, "hit_for", Mock(side_effect=built_hit))
    result = clause_law.find_clause_law(Mock(), "auto_renewal", "Renews annually.", "US-IN")
    assert [(hit.citation, hit.rank) for hit in result] == [("Ind. Code 24-5-0.5-3", 1)]


def test_no_sources_returns_empty_list(monkeypatch):
    monkeypatch.setattr(clause_law, "search", Mock(return_value=[]))
    formatter = Mock()
    monkeypatch.setattr(clause_law, "hit_for", formatter)
    assert clause_law.find_clause_law(Mock(), "non_compete", "No competing work.", "US-IN") == []
    formatter.assert_not_called()


def test_search_failure_remains_an_error(monkeypatch):
    monkeypatch.setattr(clause_law, "search", Mock(side_effect=RuntimeError("Search failed")))
    with pytest.raises(RuntimeError, match="Search failed"):
        clause_law.find_clause_law(Mock(), "non_compete", "No competing work.", "US-IN")


def test_invalid_scope_is_rejected_before_search(monkeypatch):
    search = Mock()
    monkeypatch.setattr(clause_law, "search", search)
    with pytest.raises(ValueError, match="Unsupported jurisdiction"):
        clause_law.find_clause_law(Mock(), "non_compete", "No competing work.", "US-XX")
    search.assert_not_called()


def test_every_flagged_category_has_search_terms():
    assert set(CATEGORY_SEARCH_TEXT) == set(get_args(FlaggedCategory))
    assert "none" not in CATEGORY_SEARCH_TEXT
    assert all(text.strip() for text in CATEGORY_SEARCH_TEXT.values())


@pytest.mark.parametrize("category", get_args(FlaggedCategory))
def test_search_includes_category_and_preserves_clause_wording(category):
    clause = 'The tenant "must not compete".\nExceptions apply.'
    text = law_search_text(category, f"  {clause}\n")
    assert text == f"{CATEGORY_SEARCH_TEXT[category]}\n\nContract clause:\n{clause}"


@pytest.mark.parametrize("clause", ["", " \n\t "])
def test_blank_clause_is_rejected(clause):
    with pytest.raises(ValueError, match="Clause text is required"):
        law_search_text("auto_renewal", clause)

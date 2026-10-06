"""Specification of answer drafting in app/services/generation.py.

The facts and passages come from fixtures/retrieval_security_deposit.json, the mock retrieval
fixture: the contract's confirmed-facts and retrieval responses for the security-deposit
example, with real Indiana Code text. No test needs the database or the network.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.services.generation import (
    REPLY_EXAMPLE,
    REPLY_FORMAT,
    RULES,
    TARGET_WORDS,
    TASK,
    Passage,
    build_prompt,
    facts_block,
    passage_block,
)

FIXTURE = Path(__file__).parent / "fixtures" / "retrieval_security_deposit.json"
# The keys of a hit in the contract's retrieval response (section 4). The fixture must not drift
# from the contract: Rachel builds the real response from the same document.
HIT_FIELDS = {
    "rank",
    "source_id",
    "source_type",
    "title",
    "citation",
    "jurisdiction",
    "source_name",
    "source_url",
    "excerpt",
    "court",
    "decision_date",
    "code_title",
    "section",
    "effective_date",
    "corpus_refreshed_at",
    "score",
}
RETRIEVAL_FIELDS = {
    "retrieval_id",
    "query_id",
    "facts_revision",
    "status",
    "jurisdiction",
    "issue_category",
    "hits",
    "disclaimer",
    "case_treatment_notice",
}
CONFIRMED_FACTS_FIELDS = {"query_id", "facts_status", "facts_revision", "facts", "disclaimer"}


def load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def facts() -> list[str]:
    return [fact["text"] for fact in load_fixture()["confirmed_facts"]["facts"]]


@pytest.fixture
def passages() -> list[Passage]:
    return [Passage.model_validate(hit) for hit in load_fixture()["retrieval"]["hits"]]


# --- The fixture and the types -------------------------------------------------------------------


def test_fixture_follows_the_contracts_shapes():
    fixture = load_fixture()
    retrieval, confirmed = fixture["retrieval"], fixture["confirmed_facts"]

    assert set(retrieval) == RETRIEVAL_FIELDS
    assert set(confirmed) == CONFIRMED_FACTS_FIELDS
    assert all(set(hit) == HIT_FIELDS for hit in retrieval["hits"])
    assert all(set(fact) == {"fact_id", "text"} for fact in confirmed["facts"])
    assert [hit["rank"] for hit in retrieval["hits"]] == [1, 2, 3, 4, 5]
    assert retrieval["status"] == "results_found"
    assert retrieval["query_id"] == confirmed["query_id"]
    assert retrieval["facts_revision"] == confirmed["facts_revision"]


def test_passage_reads_only_the_fields_generation_needs():
    hit = load_fixture()["retrieval"]["hits"][0]

    passage = Passage.model_validate(hit)

    assert passage.model_dump() == {
        "source_id": "1637",
        "source_type": "statute",
        "citation": "Ind. Code § 32-31-3-12",
        "title": "Return of deposits; deductions; liability",
        "excerpt": hit["excerpt"],
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"excerpt": None},
        {"source_type": "case_law"},  # the contract says "case"; the case-law table's old value
        {"source_id": None},
    ],
)
def test_passage_rejects_a_hit_generation_cannot_use(changes):
    hit = {**load_fixture()["retrieval"]["hits"][0], **changes}
    with pytest.raises(ValidationError):
        Passage.model_validate(hit)


# --- The prompt ----------------------------------------------------------------------------------


def test_prompt_holds_every_fact_and_every_passage_in_rank_order(facts, passages):
    prompt = build_prompt(facts, passages)

    assert prompt.startswith(TASK)
    assert prompt.endswith(REPLY_FORMAT)
    assert prompt.index("<facts>") < prompt.index("<passages>") < prompt.index(RULES)
    for fact in facts:
        assert f"- {fact}\n" in prompt
    positions = [prompt.index(f"source_id: {passage.source_id}\n") for passage in passages]
    assert positions == sorted(positions)
    for passage in passages:
        assert f"citation: {passage.citation}\n" in prompt
        assert f"title: {passage.title}\n" in prompt
        assert f"text:\n{passage.excerpt}\n</passage>" in prompt


def test_prompt_carries_the_word_target_and_the_reply_example():
    # The wording of the rules will be tuned against a real model, so only these two are pinned.
    assert f"at most {TARGET_WORDS} words" in RULES
    assert REPLY_EXAMPLE in REPLY_FORMAT


def test_a_fact_typed_with_line_breaks_becomes_one_line():
    assert facts_block(["kept my\n deposit", "no  explanation"]) == (
        "<facts>\n- kept my deposit\n- no explanation\n</facts>"
    )


def test_passage_block_keeps_the_text_as_stored():
    passage = Passage(
        source_id="1641",
        source_type="statute",
        citation="Ind. Code § 32-31-3-15",
        title="Remittance of full deposit",
        excerpt="Line one.\n(1) line two.",
    )

    assert passage_block(passage) == (
        "<passage>\n"
        "source_id: 1641\n"
        "type: statute\n"
        "citation: Ind. Code § 32-31-3-15\n"
        "title: Remittance of full deposit\n"
        "text:\nLine one.\n(1) line two.\n"
        "</passage>"
    )


def test_braces_in_a_fact_do_not_break_the_prompt(passages):
    prompt = build_prompt(['My lease says {"deposit": 900}.'], passages)
    assert '- My lease says {"deposit": 900}.' in prompt
    assert REPLY_FORMAT in prompt

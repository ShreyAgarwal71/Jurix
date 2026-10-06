"""Specification of answer drafting in app/services/generation.py.

The facts and passages come from fixtures/retrieval_security_deposit.json, the mock retrieval
fixture: the contract's confirmed-facts and retrieval responses for the security-deposit
example, with real Indiana Code text. No test needs the database or the network. The model is
always FakeAiClient below, which hands out canned replies; no test calls a real model.
"""

import json
import logging
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.ai.client import ModelTimeoutError
from app.services.generation import (
    INVALID_JSON,
    MAX_ATTEMPTS,
    NO_JSON_OBJECT,
    REPLY_EXAMPLE,
    REPLY_FORMAT,
    RETRY_NOTE,
    RULES,
    TARGET_WORDS,
    TASK,
    WRONG_SHAPE,
    DraftSentence,
    GenerationOutputError,
    MalformedReplyError,
    Passage,
    build_prompt,
    draft_answer,
    facts_block,
    parse_reply,
    passage_block,
    strip_id_markers,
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


class FakeAiClient:
    """Stands in for the model: hands out `replies` in order and remembers every prompt.

    A reply that is an exception is raised instead of returned, as a client would raise on a
    timeout. Asking for more replies than given fails the test.
    """

    def __init__(self, replies: list[str | Exception]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        assert self.replies, "the model was asked for more replies than the test allows"
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def classify(self, text: str, labels: list[str]) -> str:
        raise AssertionError("drafting an answer never classifies")


# A well-formed answer from the fixture: each sentence cites the passages that state it, limits
# included (the mailing-address condition of § 32-31-3-12 reaches §§ 14 and 15).
GOOD_DRAFT = [
    DraftSentence(
        sentence="A landlord must return a security deposit, minus any deductions listed in a "
        "written notice, within 45 days after the rental agreement ends and the tenant gives "
        "back the unit.",
        source_ids=["1637"],
    ),
    DraftSentence(
        sentence="A landlord who has the tenant's mailing address in writing but mails no "
        "itemized list of damages within 45 days after the tenant moves out must return the "
        "full deposit right away.",
        source_ids=["1640", "1641", "1637"],
    ),
]
# The same answer as the model would write it.
GOOD_REPLY = json.dumps({"sentences": [sentence.model_dump() for sentence in GOOD_DRAFT]})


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


# --- Reading the reply ---------------------------------------------------------------------------


def test_parse_reply_reads_sentences_and_their_source_ids():
    assert parse_reply(GOOD_REPLY) == GOOD_DRAFT


@pytest.mark.parametrize(
    "wrapping",
    [
        "```json\n{}\n```",
        "Here is the explanation:\n{}\nI hope this helps.",
        "  {}\n",
    ],
)
def test_parse_reply_finds_the_object_inside_fences_and_prose(wrapping):
    assert parse_reply(wrapping.format(GOOD_REPLY)) == GOOD_DRAFT


def test_parse_reply_drops_a_reasoning_models_thinking():
    thinking = '<think>\nThe first passage sets a deadline, so maybe {"sentences": []}?\n</think>\n'
    assert parse_reply(thinking + GOOD_REPLY) == GOOD_DRAFT


def test_the_reply_example_in_the_prompt_parses():
    # Keeps the prompt and the parser in step: the example the model is shown is a valid reply.
    assert parse_reply(REPLY_EXAMPLE) == [
        DraftSentence(sentence="<one sentence>", source_ids=["<source_id of a passage above>"])
    ]


def test_parse_reply_accepts_an_empty_answer():
    assert parse_reply('{"sentences": []}') == []


@pytest.mark.parametrize(
    "item",
    [
        '{"sentence": "Deposits are regulated.", "source_ids": []}',
        '{"sentence": "Deposits are regulated."}',
    ],
)
def test_parse_reply_keeps_a_sentence_without_source_ids(item):
    # T-36 drops it; the draft reports what the model wrote.
    assert parse_reply('{"sentences": [' + item + "]}") == [
        DraftSentence(sentence="Deposits are regulated.", source_ids=[])
    ]


def test_parse_reply_reads_a_number_as_a_source_id():
    reply = '{"sentences": [{"sentence": "A landlord must give notice.", "source_ids": [1640]}]}'
    assert parse_reply(reply)[0].source_ids == ["1640"]


def test_parse_reply_ignores_extra_keys():
    reply = (
        '{"sentences": [{"sentence": "A landlord must give notice.", "source_ids": ["1640"], '
        '"confidence": 0.9}], "note": "done"}'
    )
    assert parse_reply(reply) == [
        DraftSentence(sentence="A landlord must give notice.", source_ids=["1640"])
    ]


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        ("", NO_JSON_OBJECT),
        ("The passages do not address this situation.", NO_JSON_OBJECT),
        ('{"sentences": [}', INVALID_JSON),
        ('{"sentences": [{"sentence": "A.", "source_ids": ["1637"],}]}', INVALID_JSON),
        ('{"answer": []}', WRONG_SHAPE),
        ('{"sentences": "none"}', WRONG_SHAPE),
        ('{"sentences": [{"sentence": "   ", "source_ids": ["1637"]}]}', WRONG_SHAPE),
        ('{"sentences": [{"sentence": "A.", "source_ids": "1637"}]}', WRONG_SHAPE),
        ('[{"sentence": "A.", "source_ids": ["1637"]}]', WRONG_SHAPE),
    ],
)
def test_parse_reply_rejects_a_malformed_reply_with_a_fixed_reason(reply, reason):
    with pytest.raises(MalformedReplyError) as caught:
        parse_reply(reply)
    assert str(caught.value) == reason


def test_malformed_reply_error_never_quotes_the_reply():
    # Pydantic's own message for this reply quotes "PRIVATE WORDS"; ours must not.
    with pytest.raises(MalformedReplyError) as caught:
        parse_reply('{"sentences": "PRIVATE WORDS"}')
    assert "PRIVATE WORDS" not in str(caught.value)
    # `raise ... from None` keeps Pydantic's error out of tracebacks.
    assert caught.value.__suppress_context__ is True


@pytest.mark.parametrize(
    ("marked", "source_ids"),
    [
        ("A landlord must give notice (source_id: 1640).", ["1637", "1640"]),
        ("A landlord must give notice (Source_ID:1640).", ["1637", "1640"]),
        ("A landlord must give notice [source ids: 1640].", ["1637", "1640"]),
        # An id that names no passage is kept too: existence is T-39's check, as for the list.
        ("A landlord must give notice (source_id: 1640, 9999).", ["1637", "1640", "9999"]),
    ],
)
def test_strip_id_markers_removes_a_labelled_marker_and_keeps_its_ids(marked, source_ids):
    [sentence] = strip_id_markers([DraftSentence(sentence=marked, source_ids=["1637"])])

    assert sentence == DraftSentence(sentence="A landlord must give notice.", source_ids=source_ids)


def test_strip_id_markers_leaves_unlabelled_numbers_alone():
    # A bare number and bracketed numbers are the text's own, whether or not an id matches.
    sentence = DraftSentence(sentence="Within 1640 days, see (45), [1989] and (1640).")

    assert strip_id_markers([sentence]) == [sentence]


def test_strip_id_markers_drops_a_sentence_that_was_only_a_marker():
    sentences = [DraftSentence(sentence="(source_id: 1640)."), DraftSentence(sentence="A rule.")]

    assert strip_id_markers(sentences) == [DraftSentence(sentence="A rule.")]


# --- Calling the model ---------------------------------------------------------------------------


def test_draft_answer_returns_the_sentences_of_a_good_reply(facts, passages):
    client = FakeAiClient([GOOD_REPLY])

    assert draft_answer(client, facts, passages) == GOOD_DRAFT
    assert client.prompts == [build_prompt(facts, passages)]


def test_draft_answer_retries_once_with_a_note_and_logs_no_reply_text(facts, passages, caplog):
    client = FakeAiClient(["Sorry, I cannot help with that.", GOOD_REPLY])
    prompt = build_prompt(facts, passages)

    with caplog.at_level(logging.WARNING, logger="app.services.generation"):
        assert draft_answer(client, facts, passages) == GOOD_DRAFT

    assert client.prompts == [prompt, prompt + RETRY_NOTE]
    assert caplog.messages == [f"Model reply 1 of {MAX_ATTEMPTS} is malformed: {NO_JSON_OBJECT}"]
    assert "Sorry" not in caplog.text


def test_draft_answer_strips_id_markers_without_a_retry(facts, passages):
    marked = {"sentence": "A landlord must give notice (source_id: 1640).", "source_ids": []}
    client = FakeAiClient([json.dumps({"sentences": [marked]})])

    assert draft_answer(client, facts, passages) == [
        DraftSentence(sentence="A landlord must give notice.", source_ids=["1640"])
    ]
    assert client.prompts == [build_prompt(facts, passages)]  # no retry, no retry note


def test_draft_answer_gives_up_after_the_retry(facts, passages):
    client = FakeAiClient(["not json", "still not json"])

    with pytest.raises(GenerationOutputError):
        draft_answer(client, facts, passages)
    assert len(client.prompts) == MAX_ATTEMPTS


def test_draft_answer_passes_a_client_error_through_without_a_retry(facts, passages):
    client = FakeAiClient([ModelTimeoutError("the model took too long")])

    with pytest.raises(ModelTimeoutError):
        draft_answer(client, facts, passages)
    assert len(client.prompts) == 1


def test_draft_answer_refuses_to_run_without_passages(facts):
    client = FakeAiClient([GOOD_REPLY])

    # MalformedReplyError is a ValueError too, so the message is matched.
    with pytest.raises(ValueError, match="at least one passage"):
        draft_answer(client, facts, [])
    assert client.prompts == []

"""Specification of answer drafting in app/services/generation.py.

The facts and passages come from fixtures/retrieval_security_deposit.json, the mock retrieval
fixture: the contract's confirmed-facts and retrieval responses for the security-deposit
example, with real Indiana Code text. No test needs the database or the network. The model is
always FakeAiClient below, which hands out canned replies and verdicts, or ApprovingJudge; no
test calls a real model.
"""

import json
import logging
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.ai.client import ModelTimeoutError
from app.schemas.generation import Citation
from app.services.generation import (
    CITATION_QUESTION,
    CITATION_TASK,
    INVALID_JSON,
    MAX_ATTEMPTS,
    MAX_WORDS,
    NO_JSON_OBJECT,
    NOT_SUPPORTED,
    REPLY_EXAMPLE,
    REPLY_FORMAT,
    RETRY_NOTE,
    RULES,
    STATES_NONE,
    STATES_PART,
    SUPPORT_QUESTION,
    SUPPORT_TASK,
    SUPPORTED,
    TARGET_WORDS,
    TASK,
    WRONG_SHAPE,
    DraftSentence,
    GenerationOutputError,
    MalformedReplyError,
    NoVerdictError,
    Passage,
    build_prompt,
    citation_text,
    draft_answer,
    facts_block,
    finish_answer,
    parse_reply,
    passage_block,
    passages_block,
    strip_id_markers,
    support_text,
    word_count,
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
    """Stands in for the model: hands out `replies` to generate and `verdicts` to classify, in
    order, and remembers every prompt and every text it judged.

    A reply or verdict that is an exception is raised instead of returned, as a client would
    raise on a timeout, or classify would raise ValueError when the model picks no label.
    Asking for more replies or verdicts than given fails the test.
    """

    def __init__(
        self, replies: list[str | Exception], verdicts: list[str | Exception] | None = None
    ) -> None:
        self.replies = list(replies)
        self.verdicts = list(verdicts or [])
        self.prompts: list[str] = []
        self.judged: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        assert self.replies, "the model was asked for more replies than the test allows"
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def classify(self, text: str, labels: list[str]) -> str:
        self.judged.append(text)
        assert self.verdicts, "the judge was asked for more verdicts than the test allows"
        verdict = self.verdicts.pop(0)
        if isinstance(verdict, Exception):
            raise verdict
        # A real client returns only one of the labels it was given.
        assert verdict in labels, f"the test gave {verdict!r} to a question with labels {labels}"
        return verdict


class ApprovingJudge:
    """A judge that approves everything: every sentence supported, every citation stating part of
    its sentence, for the tests of the other finishing rules.
    """

    def generate(self, prompt: str) -> str:
        raise AssertionError("finishing an answer never asks for a draft")

    def classify(self, text: str, labels: list[str]) -> str:
        return labels[0]  # the approving label: SUPPORTED, or STATES_PART for a citation


# A well-formed reply for the fixture, as test data: each sentence cites the passages it rests on
# (the mailing-address condition of § 32-31-3-12 reaches §§ 14 and 15). Its verdicts in the tests
# are fakes; the live judge of 2026-10-12 rejected sentence 1, which puts § 12's 45 days on the
# return.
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
# The verdicts that approve GOOD_DRAFT: its first sentence supported; its second, which cites
# three passages, "states part of it" for each of them (T-85), then supported.
GOOD_VERDICTS = [SUPPORTED, STATES_PART, STATES_PART, STATES_PART, SUPPORTED]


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
        # An id that names no passage is kept too: existence is finish_answer's check (T-36),
        # as for the list.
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


# --- Finishing the answer (T-36) -----------------------------------------------------------------


def passage(source_id: str) -> Passage:
    """A statute passage whose citation and title are made from its id."""
    return Passage(
        source_id=source_id,
        source_type="statute",
        citation=f"Cite {source_id}",
        title=f"Title {source_id}",
        excerpt="Text.",
    )


def sentence(number: int, words: int) -> str:
    """A sentence of exactly `words` words that starts with "S<number>": every sentence of a test
    is different, so a function that dropped sentences from the front would fail.
    """
    return f"S{number} " + " ".join(f"w{i}" for i in range(words - 1))


def test_finish_answer_drops_a_sentence_without_citations():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1"]),
        DraftSentence(sentence="B.", source_ids=[]),
    ]

    [kept] = finish_answer(draft, [passage("1"), passage("2")], ApprovingJudge())

    assert kept.text == "A."


def test_finish_answer_drops_a_sentence_citing_an_id_that_is_no_passage():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1", "9"]),
        DraftSentence(sentence="B.", source_ids=["2"]),
    ]

    [kept] = finish_answer(draft, [passage("1"), passage("2")], ApprovingJudge())

    # The whole sentence goes, not only the id that names no passage, and the numbering of
    # sentences and citations starts after the drop.
    assert kept.text == "B."
    assert kept.sentence_id == "sent_1"
    assert [citation.citation_number for citation in kept.citations] == [1]


def test_finish_answer_keeps_exactly_two_hundred_words():
    texts = [sentence(1, 100), sentence(2, 100)]
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge())

    assert [item.text for item in finished] == texts
    assert word_count([item.text for item in finished]) == MAX_WORDS


def test_finish_answer_cuts_whole_sentences_from_the_end_over_the_limit():
    texts = [sentence(number, 60) for number in range(1, 5)]  # 240 words
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge())

    assert [item.text for item in finished] == [sentence(1, 60), sentence(2, 60), sentence(3, 60)]


def test_finish_answer_drops_even_the_first_sentence_when_it_alone_is_too_long():
    draft = [DraftSentence(sentence=sentence(1, 201), source_ids=["1"])]

    assert finish_answer(draft, [passage("1")], ApprovingJudge()) == []


def test_finish_answer_numbers_citations_by_first_appearance_and_reuses_numbers():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1640"]),
        DraftSentence(sentence="B.", source_ids=["1637", "1640"]),
        DraftSentence(sentence="C.", source_ids=["1637"]),
    ]

    # 1637 comes first among the passages, but 1640 is cited first: numbers follow the answer.
    finished = finish_answer(draft, [passage("1637"), passage("1640")], ApprovingJudge())

    numbers = [[citation.citation_number for citation in item.citations] for item in finished]
    assert numbers == [[1], [2, 1], [2]]
    assert [item.sentence_id for item in finished] == ["sent_1", "sent_2", "sent_3"]


def test_finish_answer_cites_a_passage_once_per_sentence_with_its_name():
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1637"])]

    [kept] = finish_answer(draft, [passage("1637")], ApprovingJudge())

    assert kept.citations == [
        Citation(
            citation_number=1,
            source_id="1637",
            validated=True,
            citation="Cite 1637",
            title="Title 1637",
        )
    ]
    # Words are counted as the contract counts them: whitespace-separated tokens.
    assert word_count(["A landlord's $900 deposit.", "a  b\tc"]) == 7


# --- Checking support (T-39) ---------------------------------------------------------------------


def test_support_text_holds_the_task_the_sentence_the_passages_and_the_question():
    text = support_text("A.", [passage("1637"), passage("1640")])

    assert text.startswith(SUPPORT_TASK)
    assert "<sentence>\nA.\n</sentence>" in text
    assert passages_block([passage("1637"), passage("1640")]) in text
    assert text.endswith(SUPPORT_QUESTION)


def test_finish_answer_drops_a_sentence_the_judge_finds_unsupported_and_numbers_the_rest():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1640"]),
        DraftSentence(sentence="B.", source_ids=["1637", "1640"]),
    ]
    # A. is judged unsupported; B. cites two passages, so each is asked about first (T-85).
    judge = FakeAiClient([], verdicts=[NOT_SUPPORTED, STATES_PART, STATES_PART, SUPPORTED])

    [kept] = finish_answer(draft, [passage("1637"), passage("1640")], judge)

    assert kept.text == "B."
    assert kept.sentence_id == "sent_1"
    # 1637 is 1 and 1640 is 2: only kept sentences count (the dropped one cited 1640 first).
    assert [citation.citation_number for citation in kept.citations] == [1, 2]


def test_finish_answer_judges_each_cited_sentence_with_its_passages_once_in_order():
    draft = [DraftSentence(sentence="A.", source_ids=["1640", "1637", "1640"])]
    judge = FakeAiClient([], verdicts=[STATES_PART, STATES_PART, SUPPORTED])

    finish_answer(draft, [passage("1637"), passage("1640")], judge)

    # Its passages each once, in the order it cited them (1640 first), not the retrieval's:
    # each on its own (T-85), then together (T-39).
    assert judge.judged == [
        citation_text("A.", passage("1640")),
        citation_text("A.", passage("1637")),
        support_text("A.", [passage("1640"), passage("1637")]),
    ]


def test_finish_answer_never_judges_a_sentence_with_a_failed_citation():
    draft = [
        DraftSentence(sentence="A.", source_ids=[]),
        DraftSentence(sentence="B.", source_ids=["9"]),
    ]
    judge = FakeAiClient([])  # no verdicts: a call would fail the test

    # Acceptance criterion 2 of US-06-D: a missing source drops the sentence before the judge.
    assert finish_answer(draft, [passage("1")], judge) == []
    assert judge.judged == []


def test_finish_answer_checks_support_before_the_word_limit():
    texts = [sentence(1, 150), sentence(2, 100), sentence(3, 40)]
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]
    judge = FakeAiClient([], verdicts=[SUPPORTED, NOT_SUPPORTED, SUPPORTED])

    finished = finish_answer(draft, [passage("1")], judge)

    # Had the cut come first, the third sentence would have gone for length (150 + 100 + 40 is
    # over the limit) and the answer would be the first sentence alone.
    assert [item.text for item in finished] == [sentence(1, 150), sentence(3, 40)]


def test_a_reply_that_is_neither_label_is_no_verdict():
    draft = [DraftSentence(sentence="A.", source_ids=["1"])]
    # AiClient.classify raises ValueError when the model's reply is neither label.
    judge = FakeAiClient([], verdicts=[ValueError("no label")])

    with pytest.raises(NoVerdictError):
        finish_answer(draft, [passage("1")], judge)


# --- Checking each citation (T-85) ---------------------------------------------------------------


def test_citation_text_holds_the_task_the_sentence_one_passage_and_the_question():
    text = citation_text("A.", passage("1637"))

    assert text.startswith(CITATION_TASK)
    assert "<sentence>\nA.\n</sentence>" in text
    assert passages_block([passage("1637")]) in text
    assert text.endswith(CITATION_QUESTION)


def test_finish_answer_drops_the_padding_citations_and_keeps_the_sentence(caplog):
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1640", "1641"])]
    judge = FakeAiClient([], verdicts=[STATES_NONE, STATES_PART, STATES_NONE, SUPPORTED])

    with caplog.at_level(logging.INFO, logger="app.services.generation"):
        [kept] = finish_answer(draft, [passage("1637"), passage("1640"), passage("1641")], judge)

    # Each citation is asked about on its own, then the sentence against the one citation left.
    assert judge.judged == [
        citation_text("A.", passage("1637")),
        citation_text("A.", passage("1640")),
        citation_text("A.", passage("1641")),
        support_text("A.", [passage("1640")]),
    ]
    [citation] = kept.citations
    assert (citation.source_id, citation.citation_number) == ("1640", 1)
    # The count T-86 will store, in a fixed text that never holds the sentence.
    assert caplog.messages == [
        "The judge found 1 of 1 cited sentences supported; padding citations dropped: 2"
    ]


@pytest.mark.parametrize(
    ("verdicts", "support_question"),
    [
        # No citation left: the support question is never asked.
        ([STATES_NONE, STATES_NONE], []),
        # The one citation left does not carry the sentence.
        ([STATES_PART, STATES_NONE, NOT_SUPPORTED], [support_text("A.", [passage("1637")])]),
    ],
)
def test_finish_answer_drops_a_sentence_its_kept_citations_do_not_support(
    verdicts, support_question
):
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1640"])]
    judge = FakeAiClient([], verdicts=verdicts)

    assert finish_answer(draft, [passage("1637"), passage("1640")], judge) == []
    # Each citation on its own, then the sentence against the citation left, if any.
    assert judge.judged == [
        citation_text("A.", passage("1637")),
        citation_text("A.", passage("1640")),
        *support_question,
    ]


def test_finish_answer_keeps_every_citation_that_states_part_of_the_sentence():
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1640", "1641"])]
    judge = FakeAiClient([], verdicts=[STATES_PART] * 3 + [SUPPORTED])

    [kept] = finish_answer(draft, [passage("1637"), passage("1640"), passage("1641")], judge)

    assert [citation.source_id for citation in kept.citations] == ["1637", "1640", "1641"]
    assert [citation.citation_number for citation in kept.citations] == [1, 2, 3]
    # Three citation questions, then the sentence against all three passages.
    assert judge.judged == [
        citation_text("A.", passage("1637")),
        citation_text("A.", passage("1640")),
        citation_text("A.", passage("1641")),
        support_text("A.", [passage("1637"), passage("1640"), passage("1641")]),
    ]


def test_finish_answer_never_asks_the_citation_question_of_a_single_citation():
    draft = [DraftSentence(sentence="A.", source_ids=["1"])]
    judge = FakeAiClient([], verdicts=[SUPPORTED])

    finished = finish_answer(draft, [passage("1")], judge)

    assert [item.text for item in finished] == ["A."]
    assert judge.judged == [support_text("A.", [passage("1")])]  # the support question alone


def test_a_citation_reply_that_is_neither_label_is_no_verdict():
    draft = [DraftSentence(sentence="A.", source_ids=["1", "2"])]
    # AiClient.classify raises ValueError when the model's reply is neither label.
    judge = FakeAiClient([], verdicts=[ValueError("no label")])

    with pytest.raises(NoVerdictError):
        finish_answer(draft, [passage("1"), passage("2")], judge)
    assert judge.judged == [citation_text("A.", passage("1"))]  # the citation question


# --- The whole path on the fixture (T-37) --------------------------------------------------------


def test_a_long_reply_is_cut_to_the_word_limit_by_whole_sentences(facts, passages):
    texts = [sentence(number, 30) for number in range(1, 9)]
    reply = {"sentences": [{"sentence": text, "source_ids": ["1637"]} for text in texts]}
    client = FakeAiClient([json.dumps(reply)], verdicts=[SUPPORTED] * 8)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client)

    assert word_count(texts) == 240
    assert [item.text for item in finished] == texts[:6]
    assert word_count([item.text for item in finished]) == 180


def test_every_finished_sentence_cites_only_passages_of_this_retrieval(facts, passages):
    reply = {
        "sentences": [
            {"sentence": "A landlord must return a security deposit.", "source_ids": ["1637"]},
            {"sentence": "Deposits are regulated.", "source_ids": []},
            {"sentence": "A landlord must list the damages.", "source_ids": ["1640", "9999"]},
            {"sentence": "Without that list, the full deposit is due (source_id: 1641)."},
        ]
    }
    client = FakeAiClient([json.dumps(reply)], verdicts=[SUPPORTED] * 2)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client)

    assert [item.text for item in finished] == [
        "A landlord must return a security deposit.",
        "Without that list, the full deposit is due.",
    ]
    cited_ids = {citation.source_id for item in finished for citation in item.citations}
    assert cited_ids.issubset({"1637", "1640", "1641", "1638", "54684"})  # the fixture's ids


# The answer gemma4 wrote for the fixture in the live run of 2026-10-05 (the same in all three
# runs), copied exactly, with the ids it cited.
OCTOBER_5_ANSWER = [
    DraftSentence(
        sentence="If a landlord fails to provide a notice of damages, the landlord is considered "
        "to have agreed that no damages are owed and must immediately send the full security "
        "deposit to the tenant.",
        source_ids=["1641"],
    ),
    DraftSentence(
        sentence="A landlord must return a security deposit minus any amounts used for unpaid "
        "rent, damages, or unpaid utility or sewer charges.",
        source_ids=["1637"],
    ),
    DraftSentence(
        sentence="The landlord must provide a written notice that itemizes these amounts and is "
        "delivered to the tenant not more than forty-five days after the rental agreement ends "
        "and possession is delivered.",
        source_ids=["1637"],
    ),
    DraftSentence(
        sentence="The landlord is not liable under this chapter until the tenant provides a "
        "written mailing address for the notice and the amount.",
        source_ids=["1637"],
    ),
    DraftSentence(
        sentence="If a landlord fails to follow these rules, a tenant may recover the full "
        "security deposit and reasonable attorney's fees.",
        source_ids=["1637"],
    ),
]


def test_the_answer_of_october_5_finishes_unchanged(facts, passages):
    reply = {"sentences": [item.model_dump() for item in OCTOBER_5_ANSWER]}
    client = FakeAiClient([json.dumps(reply)], verdicts=[SUPPORTED] * 5)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client)

    assert [item.text for item in finished] == [item.sentence for item in OCTOBER_5_ANSWER]
    assert word_count([item.text for item in finished]) == 127
    numbers = [[citation.citation_number for citation in item.citations] for item in finished]
    assert numbers == [[1], [2], [2], [2], [2]]
    assert finished[0].citations[0].citation == "Ind. Code § 32-31-3-15"


def test_a_malformed_first_reply_is_retried_then_finished(facts, passages):
    client = FakeAiClient(["Sorry.", GOOD_REPLY], verdicts=GOOD_VERDICTS)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client)

    assert finished == finish_answer(GOOD_DRAFT, passages, ApprovingJudge())
    numbers = [[citation.citation_number for citation in item.citations] for item in finished]
    assert numbers == [[1], [2, 3, 1]]
    assert word_count([item.text for item in finished]) == 62
    assert len(client.prompts) == 2

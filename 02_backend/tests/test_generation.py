"""Specification of answer drafting in app/services/generation.py.

The facts and passages come from fixtures/retrieval_security_deposit.json, the mock retrieval
fixture: the contract's confirmed-facts and retrieval responses for the security-deposit
example, with real Indiana Code text. No test needs the database or the network. The model is
always FakeAiClient below, which hands out canned replies and verdicts, or ApprovingJudge; no
test calls a real model.
"""

import hashlib
import json
import logging
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.ai.client import ModelTimeoutError
from app.schemas.generation import (
    Citation,
    RemovalReason,
    RemovedCitation,
    RemovedSentence,
    ValidationReport,
)
from app.services.generation import (
    CITATION_QUESTION,
    CITATION_TASK,
    CLAIM_REPLY_FORMAT,
    CLAIM_RETRY_NOTE,
    CLAIM_TASK,
    DETAILED,
    INVALID_JSON,
    LENGTH_RETRY_NOTE,
    MAX_ATTEMPTS,
    MAX_WORDS,
    NO_JSON_OBJECT,
    NOT_SUPPORTED,
    READING_RULE,
    REASON_MESSAGES,
    REPLY_EXAMPLE,
    REPLY_FORMAT,
    RETRY_NOTE,
    RULES,
    SIMPLE,
    SOURCE_ID_RETRY_NOTE,
    STATES_NONE,
    STATES_PART,
    STYLE_LIMITS,
    SUPPORT_QUESTION,
    SUPPORT_TASK,
    SUPPORTED,
    TARGET_WORDS,
    TASK,
    WRONG_SHAPE,
    DraftSentence,
    FinishedAnswer,
    GenerationOutputError,
    MalformedReplyError,
    NoVerdictError,
    Passage,
    StyleLimits,
    build_prompt,
    citation_text,
    claim_text,
    draft_answer,
    facts_block,
    finish_answer,
    parse_claim_reply,
    parse_reply,
    passage_block,
    passages_block,
    rules,
    strip_id_markers,
    support_text,
    unstated_parts,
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
    its sentence, no part unstated in the second check, for the tests of the other finishing
    rules.
    """

    def generate(self, prompt: str) -> str:
        # Finishing calls generate only for the second check (T-86), never for a draft.
        assert CLAIM_REPLY_FORMAT in prompt, "finishing an answer never asks for a draft"
        return NOTHING_UNSTATED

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
# three passages, "states part of it" for each of them (T-85), then supported. With the second
# check (T-86) the calls run: support of sentence 1, its second check, the citations 1640, 1641
# and 1637, support of sentence 2, its second check.
GOOD_VERDICTS = [SUPPORTED, STATES_PART, STATES_PART, STATES_PART, SUPPORTED]
# Replies to the second check (T-86): nothing unstated, which passes a sentence, or one part
# named, which removes it.
NOTHING_UNSTATED = '{"unstated": []}'
UNSTATED_DEADLINE = '{"unstated": ["the 45-day deadline"]}'
# The second-check replies that pass GOOD_DRAFT's two sentences.
GOOD_CLAIMS = [NOTHING_UNSTATED] * 2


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


def test_the_default_prompt_is_the_research_answers_at_150_words(facts, passages):
    # Research answers keep their prompt (US-07-E made the length a parameter, T-127).
    prompt = build_prompt(facts, passages)

    assert prompt == build_prompt(facts, passages, TARGET_WORDS)
    assert TARGET_WORDS == 150
    assert "Write at most 150 words in total." in prompt
    assert rules(TARGET_WORDS) == RULES


def test_a_target_of_120_words_changes_only_that_number(facts, passages):
    default = build_prompt(facts, passages)

    assert build_prompt(facts, passages, target_words=120) == default.replace(
        "Write at most 150 words in total.", "Write at most 120 words in total."
    )
    assert "at most 150 words" not in build_prompt(facts, passages, target_words=120)


def test_draft_answer_asks_for_the_target_it_is_given(facts, passages):
    model = FakeAiClient([GOOD_REPLY])

    draft_answer(model, facts, passages, target_words=120)

    assert model.prompts == [build_prompt(facts, passages, 120)]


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


# The unbracketed tail the Simple draft of one evaluation case wrote (live run of 11/23).
LOCKS = "A landlord may not change the locks"


def test_parse_reply_moves_an_unbracketed_tail_id_into_the_list_and_ends_the_sentence():
    reply = json.dumps({"sentences": [{"sentence": f"{LOCKS}, source_id: 1657"}]})

    assert parse_reply(reply) == [DraftSentence(sentence=f"{LOCKS}.", source_ids=["1657"])]


def test_strip_id_markers_does_not_list_a_tail_id_twice():
    marked = DraftSentence(sentence=f"{LOCKS}, source_id: 1657", source_ids=["1657"])

    assert strip_id_markers([marked]) == [DraftSentence(sentence=f"{LOCKS}.", source_ids=["1657"])]


def test_strip_id_markers_keeps_every_id_of_a_tail_in_order():
    marked = DraftSentence(sentence=f"{LOCKS}, source_ids: 1657, 1658")

    assert strip_id_markers([marked]) == [
        DraftSentence(sentence=f"{LOCKS}.", source_ids=["1657", "1658"])
    ]


@pytest.mark.parametrize("tail", [" source_id: 1657", " Source id 1657."])
def test_strip_id_markers_keeps_one_period_before_a_tail(tail):
    marked = DraftSentence(sentence=f"{LOCKS}.{tail}")

    assert strip_id_markers([marked]) == [DraftSentence(sentence=f"{LOCKS}.", source_ids=["1657"])]


@pytest.mark.parametrize(
    "text",
    [
        # The label without brackets anywhere but the end: the pattern is anchored to the end.
        "The source_id: 1657 passage says the landlord must wait.",
        # A longer word that ends in "source": the word boundary.
        "The records are kept in the resource_id: 5",
    ],
)
def test_strip_id_markers_leaves_an_unbracketed_label_alone_unless_it_ends_the_sentence(text):
    sentence = DraftSentence(sentence=text, source_ids=["1637"])

    assert strip_id_markers([sentence]) == [sentence]


def test_strip_id_markers_drops_a_sentence_that_was_only_a_tail():
    sentences = [DraftSentence(sentence="source_id: 1657"), DraftSentence(sentence="A rule.")]

    assert strip_id_markers(sentences) == [DraftSentence(sentence="A rule.")]


def test_strip_id_markers_removes_a_bracketed_marker_and_a_tail_together():
    marked = DraftSentence(sentence=f"{LOCKS} (source_id: 1640), source_id: 1657")

    assert strip_id_markers([marked]) == [
        DraftSentence(sentence=f"{LOCKS}.", source_ids=["1640", "1657"])
    ]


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


def counts(report: ValidationReport) -> tuple[int, int, int, int]:
    """The report's four counts: candidate sentences, kept, removed, and removed citations."""
    return (
        report.candidate_sentence_count,
        report.kept_sentence_count,
        report.removed_sentence_count,
        report.removed_citation_count,
    )


def assert_report_invariants(finished: FinishedAnswer) -> None:
    """The contract's invariants of a validation report (section 16): every candidate sentence
    is kept or removed, once, each list in the draft's order, and each count is its list's
    length.
    """
    report = finished.report
    kept = [item.sentence_id for item in finished.sentences]
    removed = [item.sentence_id for item in report.removed_sentences]
    candidates = [f"sent_{number}" for number in range(1, report.candidate_sentence_count + 1)]
    assert sorted(kept + removed) == sorted(candidates)
    assert kept == [sentence_id for sentence_id in candidates if sentence_id in kept]
    assert removed == [sentence_id for sentence_id in candidates if sentence_id in removed]
    assert (report.kept_sentence_count, report.removed_sentence_count) == (len(kept), len(removed))
    assert report.removed_citation_count == len(report.removed_citations)


def test_finish_answer_drops_a_sentence_without_citations():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1"]),
        DraftSentence(sentence="B.", source_ids=[]),
    ]

    [kept] = finish_answer(draft, [passage("1"), passage("2")], ApprovingJudge()).sentences

    assert kept.text == "A."


def test_finish_answer_keeps_exactly_two_hundred_words():
    texts = [sentence(1, 100), sentence(2, 100)]
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge()).sentences

    assert [item.text for item in finished] == texts
    assert word_count([item.text for item in finished]) == MAX_WORDS


def test_finish_answer_cuts_whole_sentences_from_the_end_over_the_limit():
    texts = [sentence(number, 60) for number in range(1, 5)]  # 240 words
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge())

    assert [item.text for item in finished.sentences] == texts[:3]
    # The cut sentence is in the report, with the word limit as its reason (T-86).
    [cut] = finished.report.removed_sentences
    assert (cut.sentence_id, cut.text) == ("sent_4", texts[3])
    assert [reason.code for reason in cut.reasons] == ["word_limit_exceeded"]
    assert counts(finished.report) == (4, 3, 1, 0)
    assert_report_invariants(finished)


def test_finish_answer_drops_even_the_first_sentence_when_it_alone_is_too_long():
    draft = [DraftSentence(sentence=sentence(1, 201), source_ids=["1"])]

    assert finish_answer(draft, [passage("1")], ApprovingJudge()).sentences == []


def test_finish_answer_cuts_at_the_limit_it_is_given_and_its_message_names_it():
    texts = [sentence(1, 100), sentence(2, 50), sentence(3, 1)]  # 151 words
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge(), max_words=150)

    assert [item.text for item in finished.sentences] == texts[:2]
    [cut] = finished.report.removed_sentences
    assert cut.sentence_id == "sent_3"
    [reason] = cut.reasons
    assert reason.code == "word_limit_exceeded"
    assert reason.message == "The answer reached its 150-word limit before this sentence."
    assert_report_invariants(finished)


def test_finish_answer_still_cuts_at_200_words_by_default():
    texts = [sentence(1, 150), sentence(2, 50), sentence(3, 1)]  # 201 words
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge())

    assert [item.text for item in finished.sentences] == texts[:2]
    [cut] = finished.report.removed_sentences
    [reason] = cut.reasons
    assert reason.message == "The answer reached its 200-word limit before this sentence."
    assert reason.message == REASON_MESSAGES["word_limit_exceeded"]


def test_finish_answer_numbers_citations_by_first_appearance_and_reuses_numbers():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1640"]),
        DraftSentence(sentence="B.", source_ids=["1637", "1640"]),
        DraftSentence(sentence="C.", source_ids=["1637"]),
    ]

    # 1637 comes first among the passages, but 1640 is cited first: numbers follow the answer.
    finished = finish_answer(draft, [passage("1637"), passage("1640")], ApprovingJudge()).sentences

    numbers = [[citation.citation_number for citation in item.citations] for item in finished]
    assert numbers == [[1], [2, 1], [2]]
    assert [item.sentence_id for item in finished] == ["sent_1", "sent_2", "sent_3"]


def test_finish_answer_cites_a_passage_once_per_sentence_with_its_name():
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1637"])]

    [kept] = finish_answer(draft, [passage("1637")], ApprovingJudge()).sentences

    assert kept.citations == [
        Citation(
            citation_number=1,
            source_id="1637",
            validated=True,
            support_check="passed",
            independent_check="passed",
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
    # A. is judged unsupported; B. cites two passages, so each is asked about first (T-85), and
    # B. then passes the second check (T-86).
    judge = FakeAiClient(
        [NOTHING_UNSTATED], verdicts=[NOT_SUPPORTED, STATES_PART, STATES_PART, SUPPORTED]
    )

    [kept] = finish_answer(draft, [passage("1637"), passage("1640")], judge).sentences

    assert kept.text == "B."
    # A sentence's id is its place in the draft (T-86): the removed A. was sent_1.
    assert kept.sentence_id == "sent_2"
    # 1637 is 1 and 1640 is 2: only kept sentences count (the dropped one cited 1640 first).
    assert [citation.citation_number for citation in kept.citations] == [1, 2]


def test_finish_answer_judges_each_cited_sentence_with_its_passages_once_in_order():
    draft = [DraftSentence(sentence="A.", source_ids=["1640", "1637", "1640"])]
    judge = FakeAiClient([NOTHING_UNSTATED], verdicts=[STATES_PART, STATES_PART, SUPPORTED])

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
    assert finish_answer(draft, [passage("1")], judge).sentences == []
    assert judge.judged == []
    assert judge.prompts == []  # nor the second check


def test_finish_answer_checks_support_before_the_word_limit():
    texts = [sentence(1, 150), sentence(2, 100), sentence(3, 40)]
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]
    judge = FakeAiClient([NOTHING_UNSTATED] * 2, verdicts=[SUPPORTED, NOT_SUPPORTED, SUPPORTED])

    finished = finish_answer(draft, [passage("1")], judge).sentences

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
    judge = FakeAiClient(
        [NOTHING_UNSTATED], verdicts=[STATES_NONE, STATES_PART, STATES_NONE, SUPPORTED]
    )

    with caplog.at_level(logging.INFO, logger="app.services.generation"):
        finished = finish_answer(draft, [passage("1637"), passage("1640"), passage("1641")], judge)

    # Each citation is asked about on its own, then the sentence against the one citation left.
    assert judge.judged == [
        citation_text("A.", passage("1637")),
        citation_text("A.", passage("1640")),
        citation_text("A.", passage("1641")),
        support_text("A.", [passage("1640")]),
    ]
    [kept] = finished.sentences
    [citation] = kept.citations
    assert (citation.source_id, citation.citation_number) == ("1640", 1)
    # The two padding citations are in the report (T-86), each named by its passage.
    assert finished.report.removed_citations == [
        RemovedCitation(
            sentence_id="sent_1",
            source_id=source_id,
            original_citation_number=None,
            citation=f"Cite {source_id}",
            code="citation_not_supported",
            message="This source states no part of the sentence.",
        )
        for source_id in ["1637", "1641"]
    ]
    # The counts, in a fixed text that never holds the sentence.
    assert caplog.messages == [
        "The checks kept 1 of 1 sentences; sentences removed: 0; citations removed: 2"
    ]


@pytest.mark.parametrize(
    ("verdicts", "support_question", "dropped", "reason"),
    [
        # No citation left: the support question is never asked.
        ([STATES_NONE, STATES_NONE], [], ["1637", "1640"], "no_supported_citation"),
        # The one citation left does not carry the sentence.
        (
            [STATES_PART, STATES_NONE, NOT_SUPPORTED],
            [support_text("A.", [passage("1637")])],
            ["1640"],
            "support_check_failed",
        ),
    ],
)
def test_finish_answer_drops_a_sentence_its_kept_citations_do_not_support(
    verdicts, support_question, dropped, reason
):
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1640"])]
    judge = FakeAiClient([], verdicts=verdicts)

    finished = finish_answer(draft, [passage("1637"), passage("1640")], judge)

    assert finished.sentences == []
    # Each citation on its own, then the sentence against the citation left, if any.
    assert judge.judged == [
        citation_text("A.", passage("1637")),
        citation_text("A.", passage("1640")),
        *support_question,
    ]
    # The report names each citation the judge found states none of it, and the reason.
    removed_citations = finished.report.removed_citations
    assert [item.source_id for item in removed_citations] == dropped
    assert {item.code for item in removed_citations} == {"citation_not_supported"}
    [removed] = finished.report.removed_sentences
    assert [item.code for item in removed.reasons] == [reason]


def test_finish_answer_keeps_every_citation_that_states_part_of_the_sentence():
    draft = [DraftSentence(sentence="A.", source_ids=["1637", "1640", "1641"])]
    judge = FakeAiClient([NOTHING_UNSTATED], verdicts=[STATES_PART] * 3 + [SUPPORTED])

    [kept] = finish_answer(
        draft, [passage("1637"), passage("1640"), passage("1641")], judge
    ).sentences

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
    judge = FakeAiClient([NOTHING_UNSTATED], verdicts=[SUPPORTED])

    finished = finish_answer(draft, [passage("1")], judge).sentences

    assert [item.text for item in finished] == ["A."]
    assert judge.judged == [support_text("A.", [passage("1")])]  # the support question alone


def test_a_citation_reply_that_is_neither_label_is_no_verdict():
    draft = [DraftSentence(sentence="A.", source_ids=["1", "2"])]
    # AiClient.classify raises ValueError when the model's reply is neither label.
    judge = FakeAiClient([], verdicts=[ValueError("no label")])

    with pytest.raises(NoVerdictError):
        finish_answer(draft, [passage("1"), passage("2")], judge)
    assert judge.judged == [citation_text("A.", passage("1"))]  # the citation question


# --- The second check (T-86) ---------------------------------------------------------------------


def test_claim_text_holds_the_task_the_sentence_the_passages_and_the_reply_format():
    text = claim_text("A.", [passage("1637"), passage("1640")])

    assert text.startswith(CLAIM_TASK)
    assert "<sentence>\nA.\n</sentence>" in text
    assert passages_block([passage("1637"), passage("1640")]) in text
    assert text.endswith(CLAIM_REPLY_FORMAT)


@pytest.mark.parametrize(
    "wrapping",
    [
        "```json\n{}\n```",
        "Here are the parts:\n{}\nThat is all.",
    ],
)
def test_parse_claim_reply_reads_the_list_inside_a_fence_or_prose(wrapping):
    reply = '{"unstated": ["the  45-day\\n deadline", " who pays "]}'

    # Each part with its spacing collapsed.
    assert parse_claim_reply(wrapping.format(reply)) == ["the 45-day deadline", "who pays"]


def test_parse_claim_reply_reads_an_empty_list_as_passing_and_none_as_a_named_part():
    assert parse_claim_reply(NOTHING_UNSTATED) == []
    # The reply format forbids "none", but an entry is a named part whatever it says, so such a
    # reply removes the sentence (the probe of 10/27 watches for it).
    assert parse_claim_reply('{"unstated": ["none"]}') == ["none"]


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        ("The passages state every part.", NO_JSON_OBJECT),
        ('{"unstated": [}', INVALID_JSON),
        ('{"unstated": "none"}', WRONG_SHAPE),
        ('{"unstated": [""]}', WRONG_SHAPE),
        ('{"unstated": null}', WRONG_SHAPE),
        ("{}", WRONG_SHAPE),
        ('{"unstated": [1]}', WRONG_SHAPE),
        ('{"unstated": ["' + "x" * 301 + '"]}', WRONG_SHAPE),  # an entry over 300 characters
    ],
)
def test_parse_claim_reply_refuses_a_malformed_reply_with_a_fixed_reason(reply, reason):
    with pytest.raises(MalformedReplyError) as caught:
        parse_claim_reply(reply)

    # One of the fixed reasons: the reply never reaches the error's message, so never a log.
    assert str(caught.value) == reason


def test_unstated_parts_asks_once_more_with_the_retry_note_then_is_no_verdict(caplog):
    text = claim_text("A.", [passage("1637")])
    judge = FakeAiClient(["Every part is stated.", UNSTATED_DEADLINE])

    with caplog.at_level(logging.WARNING, logger="app.services.generation"):
        assert unstated_parts(judge, "A.", [passage("1637")]) == ["the 45-day deadline"]

    assert judge.prompts == [text, text + CLAIM_RETRY_NOTE]
    # A fixed reason only, never the reply.
    assert caplog.messages == [
        f"Second-check reply 1 of {MAX_ATTEMPTS} is malformed: {NO_JSON_OBJECT}"
    ]
    assert "Every part" not in caplog.text

    # Malformed twice: no verdict, which the endpoint reports as 503 validation_unavailable.
    judge = FakeAiClient(["Every part is stated.", '{"unstated": "none"}'])
    with pytest.raises(NoVerdictError):
        unstated_parts(judge, "A.", [passage("1637")])
    assert len(judge.prompts) == MAX_ATTEMPTS


# --- The validation report (T-86) ----------------------------------------------------------------


def test_finish_answer_removes_a_sentence_only_the_second_check_rejects(passages, caplog):
    # GOOD_VERDICTS pass both sentences through the first checks; the second check then names a
    # part of the second sentence that its passages do not state.
    judge = FakeAiClient([NOTHING_UNSTATED, UNSTATED_DEADLINE], verdicts=GOOD_VERDICTS)

    with caplog.at_level(logging.INFO, logger="app.services.generation"):
        finished = finish_answer(GOOD_DRAFT, passages, judge)

    assert [item.sentence_id for item in finished.sentences] == ["sent_1"]
    assert counts(finished.report) == (2, 1, 1, 0)
    assert finished.report.removed_sentences == [
        RemovedSentence(
            sentence_id="sent_2",
            text=GOOD_DRAFT[1].sentence,
            reasons=[
                RemovalReason(
                    code="independent_check_failed",
                    source_id=None,
                    message="The cited sources do not state part of the sentence.",
                    unstated=["the 45-day deadline"],
                )
            ],
        )
    ]
    assert_report_invariants(finished)
    # The counts, in a fixed text that never holds a sentence or a named part.
    assert caplog.messages == [
        "The checks kept 1 of 2 sentences; sentences removed: 1; citations removed: 0"
    ]


def test_finish_answer_drops_an_unknown_citation_and_keeps_the_sentence():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1640", "999"]),
        DraftSentence(sentence="B.", source_ids=["999"]),
    ]
    judge = FakeAiClient([NOTHING_UNSTATED], verdicts=[SUPPORTED])

    finished = finish_answer(draft, [passage("1640")], judge)

    # A. goes on with its citation of this retrieval, numbered 1 (the contract, section 16;
    # T-36 removed the whole sentence).
    [kept] = finished.sentences
    assert (kept.sentence_id, kept.text) == ("sent_1", "A.")
    assert [(item.source_id, item.citation_number) for item in kept.citations] == [("1640", 1)]
    # B. cites nothing of this retrieval: removed before any question to the judge.
    [removed] = finished.report.removed_sentences
    assert removed.sentence_id == "sent_2"
    assert removed.reasons == [
        RemovalReason(
            code="source_not_in_results",
            source_id=None,
            message="The sentence cited only sources that were not among the results.",
        )
    ]
    # The unknown id is reported for each sentence that cited it.
    assert finished.report.removed_citations == [
        RemovedCitation(
            sentence_id=sentence_id,
            source_id="999",
            original_citation_number=None,
            citation=None,  # no passage to name it
            code="source_not_in_results",
            message="This source was not among the search results.",
        )
        for sentence_id in ["sent_1", "sent_2"]
    ]
    assert judge.judged == [support_text("A.", [passage("1640")])]
    assert judge.prompts == [claim_text("A.", [passage("1640")])]
    assert_report_invariants(finished)


# Supported by its passage and stating nothing the passage does not, but advice: the second
# person telling the reader what to do.
ADVICE = "You must sue your landlord to get the deposit back."


@pytest.mark.parametrize(
    ("draft_sentence", "verdicts", "replies", "code", "dropped"),
    [
        (DraftSentence(sentence="A.", source_ids=[]), [], [], "no_citation", []),
        # Both citations state none of it: each is reported, named by its passage.
        (
            DraftSentence(sentence="A.", source_ids=["1", "2"]),
            [STATES_NONE, STATES_NONE],
            [],
            "no_supported_citation",
            [("1", "Cite 1"), ("2", "Cite 2")],
        ),
        (
            DraftSentence(sentence="A.", source_ids=["1"]),
            [NOT_SUPPORTED],
            [],
            "support_check_failed",
            [],
        ),
        # Both checks pass it first; then the advice rules remove it.
        (
            DraftSentence(sentence=ADVICE, source_ids=["1"]),
            [SUPPORTED],
            [NOTHING_UNSTATED],
            "advice_check_flagged",
            [],
        ),
    ],
)
def test_finish_answer_reports_every_disposition(draft_sentence, verdicts, replies, code, dropped):
    judge = FakeAiClient(replies, verdicts=verdicts)

    finished = finish_answer([draft_sentence], [passage("1"), passage("2")], judge)

    assert finished.sentences == []
    assert finished.report.removed_sentences == [
        RemovedSentence(
            sentence_id="sent_1",
            text=draft_sentence.sentence,
            reasons=[RemovalReason(code=code, source_id=None, message=REASON_MESSAGES[code])],
        )
    ]
    removed_citations = [
        (item.source_id, item.citation, item.code) for item in finished.report.removed_citations
    ]
    assert removed_citations == [
        (source_id, citation, "citation_not_supported") for source_id, citation in dropped
    ]
    # Every verdict and reply the case gave was used: the check that removed it came last.
    assert (judge.verdicts, judge.replies) == ([], [])
    assert_report_invariants(finished)


def test_finish_answer_numbers_sentences_by_candidate_position():
    draft = [
        DraftSentence(sentence="A.", source_ids=["1"]),
        DraftSentence(sentence="B.", source_ids=[]),
        DraftSentence(sentence="C.", source_ids=["1"]),
    ]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge())

    # A sentence keeps its place in the draft, so the answer and the report name it alike.
    assert [item.sentence_id for item in finished.sentences] == ["sent_1", "sent_3"]
    assert finished.report.removed_sentences[0].sentence_id == "sent_2"
    assert_report_invariants(finished)


def test_every_kept_citation_carries_both_checks_passed(passages):
    judge = FakeAiClient(GOOD_CLAIMS, verdicts=GOOD_VERDICTS)

    finished = finish_answer(GOOD_DRAFT, passages, judge)

    checks = {
        (citation.validated, citation.support_check, citation.independent_check)
        for item in finished.sentences
        for citation in item.citations
    }
    assert checks == {(True, "passed", "passed")}
    assert_report_invariants(finished)


def test_finish_answer_asks_the_judge_in_order(passages):
    judge = FakeAiClient(GOOD_CLAIMS, verdicts=GOOD_VERDICTS)
    by_id = {hit.source_id: hit for hit in passages}
    first, second = (item.sentence for item in GOOD_DRAFT)
    cited = [by_id["1640"], by_id["1641"], by_id["1637"]]  # the second sentence's citations

    finish_answer(GOOD_DRAFT, passages, judge)

    # The first sentence cites one passage: its support question, then its second check. The
    # second: each citation on its own, its support question, then its second check.
    assert judge.judged == [
        support_text(first, [by_id["1637"]]),
        citation_text(second, by_id["1640"]),
        citation_text(second, by_id["1641"]),
        citation_text(second, by_id["1637"]),
        support_text(second, cited),
    ]
    assert judge.prompts == [claim_text(first, [by_id["1637"]]), claim_text(second, cited)]


# --- The whole path on the fixture (T-37) --------------------------------------------------------


def test_a_long_reply_is_cut_to_the_word_limit_by_whole_sentences(facts, passages):
    texts = [sentence(number, 30) for number in range(1, 9)]
    reply = {"sentences": [{"sentence": text, "source_ids": ["1637"]} for text in texts]}
    client = FakeAiClient([json.dumps(reply)] + [NOTHING_UNSTATED] * 8, verdicts=[SUPPORTED] * 8)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client).sentences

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
    client = FakeAiClient([json.dumps(reply)] + [NOTHING_UNSTATED] * 3, verdicts=[SUPPORTED] * 3)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client)

    # The uncited sentence is removed; the one citing 9999 goes on with 1640 (T-86: the contract
    # drops only the unknown citation, where T-36 dropped the sentence).
    assert [item.text for item in finished.sentences] == [
        "A landlord must return a security deposit.",
        "A landlord must list the damages.",
        "Without that list, the full deposit is due.",
    ]
    cited_ids = {citation.source_id for item in finished.sentences for citation in item.citations}
    assert cited_ids.issubset({"1637", "1640", "1641", "1638", "54684"})  # the fixture's ids
    assert counts(finished.report) == (4, 3, 1, 1)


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
    client = FakeAiClient([json.dumps(reply)] + [NOTHING_UNSTATED] * 5, verdicts=[SUPPORTED] * 5)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client).sentences

    assert [item.text for item in finished] == [item.sentence for item in OCTOBER_5_ANSWER]
    assert word_count([item.text for item in finished]) == 127
    numbers = [[citation.citation_number for citation in item.citations] for item in finished]
    assert numbers == [[1], [2], [2], [2], [2]]
    assert finished[0].citations[0].citation == "Ind. Code § 32-31-3-15"


def test_a_malformed_first_reply_is_retried_then_finished(facts, passages):
    client = FakeAiClient(["Sorry.", GOOD_REPLY, *GOOD_CLAIMS], verdicts=GOOD_VERDICTS)

    finished = finish_answer(draft_answer(client, facts, passages), passages, client)

    assert finished == finish_answer(GOOD_DRAFT, passages, ApprovingJudge())
    sentences = finished.sentences
    numbers = [[citation.citation_number for citation in item.citations] for item in sentences]
    assert numbers == [[1], [2, 3, 1]]
    assert word_count([item.text for item in sentences]) == 62
    # The draft twice (one retry), then the second check of each of its two sentences (T-86).
    assert len(client.prompts) == 4


# --- The styles (T-140) --------------------------------------------------------------------------


def fingerprint(text: str) -> str:
    """The first sixteen hex digits of the text's SHA-256: a change of one character changes it."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ((150,), "eec405764a605d28"),  # the research answer's rules, as before styles existed
        ((120,), "bc84d02b8886a52e"),  # a clause question's rules, as before styles existed
        ((100, SIMPLE), "f031a3d26ccc9fcd"),  # the Simple wording measured on 11/23
    ],
    ids=["detailed 150", "detailed 120", "simple 100"],
)
def test_the_rules_keep_their_pinned_text(arguments, expected):
    # Adding a style must never change a Detailed prompt; the Simple text is the one measured.
    assert fingerprint(rules(*arguments)) == expected


def test_a_prompt_without_a_style_is_the_detailed_prompt(facts, passages):
    assert build_prompt(facts, passages) == build_prompt(facts, passages, style=DETAILED)
    assert build_prompt(facts, passages, 120) == build_prompt(facts, passages, 120, DETAILED)


def test_the_simple_rules_differ_from_the_detailed_ones_in_rule_6_alone():
    simple = rules(100, SIMPLE)

    assert READING_RULE[DETAILED] in rules(100)
    assert simple.replace(READING_RULE[SIMPLE], READING_RULE[DETAILED]) == rules(100)
    assert "Every\n   sentence has at most 22 words" in READING_RULE[SIMPLE]
    assert len(simple) == 2269


def test_the_style_limits_are_todays_numbers_and_the_measured_simple_ones():
    assert STYLE_LIMITS[DETAILED] == StyleLimits(TARGET_WORDS, MAX_WORDS, None, None)
    assert STYLE_LIMITS[SIMPLE] == StyleLimits(100, 120, 22, 25)


def reply_of(*sentences: tuple[int, list[str]]) -> str:
    """A model reply whose sentences have these word counts and these source ids."""
    items = [
        {"sentence": sentence(number, words), "source_ids": source_ids}
        for number, (words, source_ids) in enumerate(sentences, start=1)
    ]
    return json.dumps({"sentences": items})


# Simple drafts for draft_answer's scenarios. 1637 and 1641 are passages of the fixture; 9999 is
# no passage of it.
WITHIN_LIMITS = reply_of((22, ["1637"]), (18, ["1641"]))
SENTENCE_OF_26 = reply_of((26, ["1637"]))
MALFORMED = "not json"


@pytest.mark.parametrize(
    ("style", "replies", "notes", "returned"),
    [
        (SIMPLE, [WITHIN_LIMITS], [""], 0),
        (SIMPLE, [SENTENCE_OF_26, WITHIN_LIMITS], ["", LENGTH_RETRY_NOTE], 1),
        (SIMPLE, [reply_of((25, ["1637"]))], [""], 0),
        (SIMPLE, [reply_of(*[(25, ["1637"])] * 5), WITHIN_LIMITS], ["", LENGTH_RETRY_NOTE], 1),
        (SIMPLE, [reply_of(*[(24, ["1637"])] * 5)], [""], 0),
        (SIMPLE, [reply_of((20, ["9999"])), WITHIN_LIMITS], ["", SOURCE_ID_RETRY_NOTE], 1),
        (SIMPLE, [reply_of((20, [])), WITHIN_LIMITS], ["", SOURCE_ID_RETRY_NOTE], 1),
        (SIMPLE, [reply_of((20, ["9999"]), (20, ["1637"]))], [""], 0),
        (SIMPLE, [reply_of((26, ["9999"])), WITHIN_LIMITS], ["", LENGTH_RETRY_NOTE], 1),
        (SIMPLE, [SENTENCE_OF_26, reply_of(*[(25, ["1637"])] * 5)], ["", LENGTH_RETRY_NOTE], 1),
        (SIMPLE, [SENTENCE_OF_26, MALFORMED], ["", LENGTH_RETRY_NOTE], 0),
        (SIMPLE, [MALFORMED, WITHIN_LIMITS], ["", RETRY_NOTE], 1),
        (SIMPLE, ['{"sentences": []}'], [""], 0),
        (DETAILED, [reply_of((40, ["9999"]))], [""], 0),
    ],
    ids=[
        "simple within its limits costs one call",
        "a 26-word sentence sends the length note",
        "a 25-word sentence costs one call",
        "125 words in all sends the length note",
        "120 words in all costs one call",
        "citing only an id that is no passage sends the id note",
        "citing nothing sends the id note",
        "one sentence citing a passage costs one call",
        "too long and citing no passage sends the length note",
        "still too long after the retry returns the second draft",
        "a readable draft then a malformed reply returns the readable draft",
        "a malformed reply then a good one sends the malformed note",
        "an empty simple draft is valid",
        "a detailed draft with a long sentence costs one call",
    ],
)
def test_draft_answer_in_a_style(facts, passages, style, replies, notes, returned):
    client = FakeAiClient(replies)
    prompt = build_prompt(facts, passages, STYLE_LIMITS[style].target_words, style)

    draft = draft_answer(client, facts, passages, STYLE_LIMITS[style].target_words, style)

    assert draft == parse_reply(replies[returned])
    assert client.prompts == [prompt + note for note in notes]


def test_a_simple_draft_malformed_twice_is_a_generation_error(facts, passages):
    client = FakeAiClient([MALFORMED, MALFORMED])

    with pytest.raises(GenerationOutputError):
        draft_answer(client, facts, passages, 100, SIMPLE)
    assert len(client.prompts) == MAX_ATTEMPTS


def test_the_simple_retry_logs_its_reason_and_never_the_reply(facts, passages, caplog):
    client = FakeAiClient([SENTENCE_OF_26, reply_of((20, ["9999"]))])

    with caplog.at_level(logging.WARNING, logger="app.services.generation"):
        draft_answer(client, facts, passages, 100, SIMPLE)

    assert caplog.messages == [
        f"Simple draft 1 of {MAX_ATTEMPTS} is over its limits",
        f"Simple draft 2 of {MAX_ATTEMPTS} is citing no passage",
    ]
    assert "w1" not in caplog.text  # no word of a drafted sentence


# --- The Simple caps in finish_answer (T-142) ----------------------------------------------------

SENTENCE_LENGTH_MESSAGE = (
    "The sentence had more than 25 words, the limit for one sentence in this style."
)


def test_a_sentence_over_the_cap_is_removed_before_any_judge_call():
    too_long, at_the_cap = sentence(1, 26), sentence(2, 25)
    draft = [
        DraftSentence(sentence=too_long, source_ids=["1"]),
        DraftSentence(sentence=at_the_cap, source_ids=["1"]),
    ]
    # Enough for the 25-word sentence alone: its support check, then its second check.
    judge = FakeAiClient([NOTHING_UNSTATED], verdicts=[SUPPORTED])

    finished = finish_answer(draft, [passage("1")], judge, max_sentence_words=25)

    assert [item.text for item in finished.sentences] == [at_the_cap]
    assert finished.report.removed_sentences == [
        RemovedSentence(
            sentence_id="sent_1",
            text=too_long,
            reasons=[
                RemovalReason(
                    code="sentence_length_exceeded",
                    source_id=None,
                    message=SENTENCE_LENGTH_MESSAGE,
                )
            ],
        )
    ]
    # The judge read the 25-word sentence only: no classify and no generate call for the other.
    assert judge.judged == [support_text(at_the_cap, [passage("1")])]
    assert judge.prompts == [claim_text(at_the_cap, [passage("1")])]
    assert_report_invariants(finished)


def test_without_a_sentence_cap_a_long_sentence_is_not_removed_for_its_length():
    long_sentence = sentence(1, 26)
    draft = [DraftSentence(sentence=long_sentence, source_ids=["1"])]

    finished = finish_answer(draft, [passage("1")], ApprovingJudge())

    assert [item.text for item in finished.sentences] == [long_sentence]
    assert finished.report.removed_sentences == []


def test_the_simple_word_limit_cuts_whole_sentences_from_the_end_and_names_120():
    texts = [sentence(1, 25), sentence(2, 25), sentence(3, 25), sentence(4, 25), sentence(5, 21)]
    draft = [DraftSentence(sentence=text, source_ids=["1"]) for text in texts]  # 121 words

    finished = finish_answer(
        draft, [passage("1")], ApprovingJudge(), max_words=120, max_sentence_words=25
    )

    assert [item.text for item in finished.sentences] == texts[:4]
    [cut] = finished.report.removed_sentences
    assert cut.sentence_id == "sent_5"
    [reason] = cut.reasons
    assert reason.code == "word_limit_exceeded"
    assert reason.message == "The answer reached its 120-word limit before this sentence."
    assert_report_invariants(finished)

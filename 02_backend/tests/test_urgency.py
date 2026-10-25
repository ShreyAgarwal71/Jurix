"""Urgency detection must preserve quotes without turning obvious non-events into flags."""

import pytest

from app.schemas.urgency import ModelUrgencyFlag
from app.services.urgency import combine_urgency_flags, detect_urgency_phrases


@pytest.mark.parametrize(
    "description,kind,evidence",
    [
        ("I have until October 30 to respond.", "deadline", "have until"),
        ("I must respond by Friday.", "deadline", "respond by"),
        ("My court date is tomorrow.", "court_date", "court date"),
        ("My hearing is next Tuesday.", "court_date", "hearing"),
        ("I received an EVICTION NOTICE.", "eviction_notice", "EVICTION NOTICE"),
        ("I received a notice to vacate.", "eviction_notice", "notice to vacate"),
        ("My deadline passed yesterday.", "deadline", "deadline"),
        ("I received an eviction notice last month.", "eviction_notice", "eviction notice"),
    ],
)
def test_explicit_mentions_are_quoted_exactly(description, kind, evidence):
    flags = detect_urgency_phrases(description)
    assert any(flag.kind == kind and flag.evidence == evidence for flag in flags)
    assert all(flag.evidence in description for flag in flags)
    assert all(flag.detected_by == "phrase_fallback" for flag in flags)


@pytest.mark.parametrize(
    "description",
    [
        "I have no court date.",
        "I don't have a court date.",
        "I have not received an eviction notice.",
        "I didn't get an eviction notice.",
        "If I receive an eviction notice, what happens?",
        "My hearing was cancelled.",
        "My hearing finished last year.",
        "My court date was last week.",
        "My hearing loss affects my work.",
        "I need hearing aids at work.",
        "I am hard of hearing.",
        "I am hearing from my landlord.",
        "My landlord kept my deposit and gave no explanation.",
    ],
)
def test_obvious_non_events_do_not_trigger_fallback(description):
    assert detect_urgency_phrases(description) == []


def test_negation_does_not_hide_a_separate_upcoming_event():
    description = "I have no court date, but my deadline is tomorrow."
    assert {flag.kind for flag in detect_urgency_phrases(description)} == {"deadline"}


def test_cancelled_hearing_does_not_hide_a_new_hearing():
    flags = detect_urgency_phrases("My hearing was cancelled, but a new hearing is tomorrow.")
    assert len(flags) == 1
    assert flags[0].kind == "court_date"


def test_rejects_invented_or_whitespace_model_quotes():
    flags = combine_urgency_flags(
        "My landlord kept my deposit.",
        [
            ModelUrgencyFlag(kind="deadline", evidence="Respond by tomorrow"),
            ModelUrgencyFlag(kind="deadline", evidence=" "),
        ],
    )
    assert flags == []


def test_model_and_fallback_exact_duplicate_keeps_model_attribution():
    description = "My hearing is tomorrow."
    flag = ModelUrgencyFlag(kind="court_date", evidence="hearing")
    flags = combine_urgency_flags(description, [flag, flag])
    assert len(flags) == 1
    assert flags[0].detected_by == "model"


def test_model_cannot_reintroduce_obvious_negated_mention():
    flags = combine_urgency_flags(
        "I have no court date.",
        [ModelUrgencyFlag(kind="court_date", evidence="I have no court date")],
    )
    assert flags == []


def test_repeated_quote_can_refer_to_later_affirmative_occurrence():
    flags = combine_urgency_flags(
        "I had no hearing. My deadline is Friday. A new hearing is tomorrow.",
        [ModelUrgencyFlag(kind="court_date", evidence="hearing")],
    )
    assert [flag.kind for flag in flags] == ["deadline", "court_date"]


def test_model_can_detect_semantic_deadline_without_fallback_phrase():
    quote = "The response must arrive tomorrow"
    flags = combine_urgency_flags(
        quote + ".",
        [ModelUrgencyFlag(kind="deadline", evidence=quote)],
    )
    assert len(flags) == 1
    assert flags[0].evidence == quote

import pytest

from app.services.advice_check import check_payload, check_text

DIRECTIVE = [
    ("You should file a claim.", "second_person_directive"),
    ("you must sign the lease before Friday", "second_person_directive"),
    ("You need to contact the landlord.", "second_person_directive"),
    ("You'd be wise to settle.", "second_person_directive"),
    ("I recommend that you stop paying rent.", "recommendation"),
    ("We would suggest talking to the landlord first.", "recommendation"),
    ("The best course of action is to withhold rent.", "best_course"),
    ("It is advisable to document everything.", "best_course"),
    ("File a claim with the county court.", "legal_action_imperative"),
    ("The deposit is overdue. Then file your complaint.", "legal_action_imperative"),
    ("Sue your landlord for the deposit.", "legal_action_imperative"),
    ("Do not sign anything the landlord gives you.", "prohibition_imperative"),
    ("**You should** call a locksmith.", "second_person_directive"),
]

NEUTRAL = [
    "Indiana law gives a landlord 45 days to return a security deposit.",
    "A tenant may file a claim in small claims court.",
    "Courts have held that deposits may be applied to unpaid rent.",
    "The statute says the landlord must return the deposit within 45 days.",
    "Under Ind. Code § 32-31-3-12, a landlord shall return the deposit.",
    "Tenants who do not receive notice can contest the charge.",
    "Courts do not accept late claims.",
    "This summary is research, not legal advice. A licensed attorney can say how it applies to you.",
    "",
]


@pytest.mark.parametrize("text,rule", DIRECTIVE)
def test_directive_phrases_are_flagged(text, rule):
    assert rule in {f.rule for f in check_text(text)}


@pytest.mark.parametrize("text", NEUTRAL)
def test_neutral_text_passes(text):
    assert check_text(text) == []


def test_flag_reports_the_matched_phrase_and_field():
    (flag,) = check_text("Landlords vary. You should file a claim.", field="answer")
    assert (flag.field, flag.rule, flag.phrase.lower()) == (
        "answer",
        "second_person_directive",
        "you should",
    )


def test_check_payload_scans_only_the_named_fields():
    payload = {
        "answer": "The deposit is due in 45 days [1].",
        "excerpt": "You should file a claim.",
    }
    assert check_payload(payload, ("answer",)) == []
    assert check_payload(payload, ("answer", "excerpt")) != []

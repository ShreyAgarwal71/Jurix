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


# --- nested paths, as in the sentences of POST /research/generate ---

PATH = ("sentences[].text",)


def sentences(*texts, **extra):
    return {"sentences": [{"text": t, **extra} for t in texts]}


def test_nested_path_flags_a_directive_sentence():
    payload = sentences("The deposit is due in 45 days.", "You should file a claim.")
    (flag,) = check_payload(payload, PATH)
    assert (flag.field, flag.rule) == ("sentences[].text", "second_person_directive")


def test_nested_path_scans_every_sentence():
    payload = sentences("You should call a locksmith.", "Do not sign anything.")
    rules = {f.rule for f in check_payload(payload, PATH)}
    assert rules == {"second_person_directive", "prohibition_imperative"}


def test_nested_path_passes_explanatory_sentences():
    payload = sentences(
        "Indiana law gives a landlord 45 days to return a security deposit.",
        "A tenant may file a claim in small claims court.",
    )
    assert check_payload(payload, PATH) == []


def test_nested_path_ignores_other_keys_of_a_sentence():
    payload = {
        "sentences": [
            {
                "text": "The deposit is due in 45 days.",
                "citations": [
                    {"title": "You should file a claim", "citation": "Sue your landlord"}
                ],
            }
        ],
        "case_treatment_notice": "You should check whether a case is still good law.",
    }
    assert check_payload(payload, PATH) == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"sentences": None},
        {"sentences": "You should file a claim."},
        {"sentences": []},
        {"sentences": ["You should file a claim.", 3, None]},
        {"sentences": [{"text": None}, {"text": 5}, {"other": "You should"}]},
    ],
)
def test_nested_path_tolerates_missing_or_malformed_values(payload):
    assert check_payload(payload, PATH) == []

"""The readability grade of an evaluated answer (US-07-H, T-90): the Flesch-Kincaid grade level,
reported next to the target of grade 8 to 10 (NFR-08). It is reported, not gated: the answers'
measured grade is about 16 today, and the report says so honestly.
"""

import re

VOWEL_GROUPS = re.compile(r"[aeiouy]+")
# The target of NFR-08: a grade from 8 to 10, inclusive. The comparison and the stored scores
# read it from here.
TARGET_MIN, TARGET_MAX = 8, 10


def syllables(word: str) -> int:
    """Vowel groups, a silent final e dropped, at least one: the usual approximation. It counts
    high on -ed and -es endings and gives digits no syllables; the grade is reported, not gated."""
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    count = len(VOWEL_GROUPS.findall(word))
    if word.endswith("e") and not re.search(r"[^aeiouy]le$|ee$", word) and count > 1:
        count -= 1
    return max(count, 1)


def flesch_kincaid_grade(sentences: list[str]) -> float | None:
    """0.39 * words per sentence + 11.8 * syllables per word - 15.59 over the kept sentences
    (each kept sentence is one sentence: no splitting is guessed). None when empty."""
    words = [word for sentence in sentences for word in sentence.split()]
    if not sentences or not words:
        return None
    grade = (
        0.39 * len(words) / len(sentences) + 11.8 * sum(map(syllables, words)) / len(words) - 15.59
    )
    return round(grade, 1)


def readability_status(grade: float | None) -> str:
    """Where a grade sits against the target of grade 8 to 10; "unavailable" without a grade."""
    if grade is None:
        return "unavailable"
    if grade < TARGET_MIN:
        return "below_target"
    return "within_target" if grade <= TARGET_MAX else "above_target"

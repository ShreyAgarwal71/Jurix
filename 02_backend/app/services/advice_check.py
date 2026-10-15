import re
from dataclasses import dataclass


@dataclass(frozen=True)
class AdviceFlag:
    field: str
    rule: str
    phrase: str


# Start of a sentence, or right after a sequencing word: where an imperative would sit.
# "may file a claim" and "right to file a claim" are descriptions, so they don't match.
_START = r"(?:^|[.!?:;]\s+|\b(?:then|first|next|now|also|please|finally)\b,?\s+)"
_FILING = r"(?:file|bring|submit|serve|send) (?:a|an|your|the) (?:claim|lawsuit|suit|complaint|motion|petition|demand letter|notice of claim)"

RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "second_person_directive",
        re.compile(
            r"\byou(?: (?:should|must|need to|ought to|have to|had better|would be wise to)"
            r"|'d (?:be wise to|better))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "recommendation",
        re.compile(
            r"\b(?:i|we)(?: (?:strongly |would )?|'d )(?:recommend|advise|suggest|urge)\b"
            r"|\bmy (?:advice|recommendation|suggestion) is\b",
            re.IGNORECASE,
        ),
    ),
    (
        "best_course",
        re.compile(
            r"\bthe (?:best|safest|wisest|smartest) (?:course of action|option|move|step|approach) (?:is|would be)\b"
            r"|\bit(?: is|'s| would be) (?:best|advisable|wise|recommended)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "legal_action_imperative",
        re.compile(_START + rf"(?:{_FILING}|sue (?:your|the|him|her|them))\b", re.IGNORECASE),
    ),
    (
        "prohibition_imperative",
        re.compile(
            _START
            + r"(?:do not|don't|never|stop) (?:sign|pay|ignore|admit|withhold|move out|talk|speak)\b",
            re.IGNORECASE,
        ),
    ),
]


def _normalize(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"[*_`]", "", text)  # markdown emphasis
    return re.sub(r"\s+", " ", text).strip()


def check_text(text: str, field: str = "text") -> list[AdviceFlag]:
    clean = _normalize(text)
    flags = []
    for rule, pattern in RULES:
        for match in pattern.finditer(clean):
            flags.append(AdviceFlag(field, rule, match.group(0).lstrip(".!?:; ")))
    return flags


def _values(payload: dict, path: str) -> list:
    """'answer' -> top-level value; 'sentences[].text' -> the text of each list item."""
    nodes = [payload]
    for part in path.split("."):
        many = part.endswith("[]")
        key = part[:-2] if many else part
        nxt = []
        for node in nodes:
            value = node.get(key) if isinstance(node, dict) else None
            if many and isinstance(value, list):
                nxt.extend(value)
            elif not many and value is not None:
                nxt.append(value)
        nodes = nxt
    return nodes


def check_payload(payload: dict, fields: tuple[str, ...]) -> list[AdviceFlag]:
    flags = []
    for field in fields:
        for value in _values(payload, field):
            if isinstance(value, str):
                flags += check_text(value, field)
    return flags

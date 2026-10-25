import re

from app.schemas.urgency import (
    ModelUrgencyFlag,
    UrgencyFlag,
    UrgencyKind,
)

PHRASE_PATTERNS: tuple[tuple[UrgencyKind, str], ...] = (
    (
        "deadline",
        (
            r"\bdeadline\b"
            r"|\bhave\s+until\b"
            r"|\b(?:respond|reply|file|appeal|submit)\s+by\b"
            r"|\bwithin\s+\d+\s+(?:business\s+)?days?\b"
        ),
    ),
    (
        "court_date",
        (
            r"\bcourt\s+date\b"
            r"|\b(?:court\s+)?hearing\b"
            r"|\bappear\s+in\s+court\b"
            r"|\btrial\s+(?:date|on)\b"
        ),
    ),
    (
        "eviction_notice",
        (
            r"\beviction\s+notice\b"
            r"|\bnotice\s+(?:to|of)\s+evict(?:ion)?\b"
            r"|\bnotice\s+to\s+(?:vacate|quit)\b"
        ),
    ),
)


def _excluded_mention(description: str, start: int, end: int, kind: UrgencyKind) -> bool:
    """Reject a few explicit non-events; this is not a general language classifier."""
    before = re.split(r"[.!?;\n]|\b(?:but|however)\b", description[:start], flags=re.IGNORECASE)[-1]
    after = re.split(r"[.!?;\n]|\b(?:but|however)\b", description[end:], flags=re.IGNORECASE)[0]
    optional_words = r"\s+(?:(?:a|an|any|the|scheduled|upcoming|new)\s+)*"
    negation = (
        r"\b(?:no|without|never received|never had|have no|has no|"
        r"have not received|has not received|haven't received|hasn't received|"
        r"did not receive|didn't receive|did not get|didn't get|"
        r"do not have|don't have|does not have|doesn't have|no longer have)"
    )
    if re.search(negation + optional_words + r"$", before, flags=re.IGNORECASE):
        return True
    if re.search(
        r"\b(?:if|suppose|assuming)\s+(?:I|we|you|they)\s+"
        r"(?:receive|get|have|had|received|got)" + optional_words + r"$",
        before,
        flags=re.IGNORECASE,
    ):
        return True
    if re.match(
        r"\s+(?:(?:has been|was|is|got)\s+)?(?:cancelled|canceled)\b", after, flags=re.IGNORECASE
    ):
        return True
    if kind == "court_date":
        if re.match(
            r"\s+(?:(?:was|finished|ended|concluded)\s+)?"
            r"(?:last\s+(?:year|month|week)|yesterday|already over)\b",
            after,
            flags=re.IGNORECASE,
        ):
            return True
        if description[start:end].lower() == "hearing":
            if re.search(r"\bhard\s+of\s+$", before, flags=re.IGNORECASE):
                return True
            if re.match(
                r"\s+(?:loss|aids?|impairment|impaired|from)\b", after, flags=re.IGNORECASE
            ):
                return True
    # A passed deadline or an old eviction notice may still need attention. Keep them.
    return False


def _evidence_position(description: str, evidence: str, kind: UrgencyKind) -> int | None:
    """Find an occurrence whose recognizable mentions are not all explicitly excluded."""
    pattern = dict(PHRASE_PATTERNS)[kind]
    for occurrence in re.finditer(re.escape(evidence), description):
        mentions = list(re.finditer(pattern, evidence, flags=re.IGNORECASE))
        if not mentions:
            # Semantic cases without a fallback phrase remain the model's responsibility.
            return occurrence.start()
        if any(
            not _excluded_mention(
                description,
                occurrence.start() + mention.start(),
                occurrence.start() + mention.end(),
                kind,
            )
            for mention in mentions
        ):
            return occurrence.start()
    return None


def detect_urgency_phrases(description: str) -> list[UrgencyFlag]:
    """Find known urgency phrases while preserving their original text."""
    matches: list[tuple[int, UrgencyFlag]] = []

    for kind, pattern in PHRASE_PATTERNS:
        for match in re.finditer(
            pattern,
            description,
            flags=re.IGNORECASE,
        ):
            if _excluded_mention(description, match.start(), match.end(), kind):
                continue
            matches.append(
                (
                    match.start(),
                    UrgencyFlag(
                        kind=kind,
                        evidence=match.group(0),
                        detected_by="phrase_fallback",
                    ),
                )
            )

    matches.sort(key=lambda item: (item[0], item[1].kind))

    return [flag for _, flag in matches]


def combine_urgency_flags(
    description: str,
    model_flags: list[ModelUrgencyFlag],
) -> list[UrgencyFlag]:
    """Validate model quotes, merge fallback matches, and deduplicate."""
    combined: dict[tuple[UrgencyKind, str], UrgencyFlag] = {}
    positions: dict[tuple[UrgencyKind, str], int] = {}

    for proposed in model_flags:
        if not proposed.evidence.strip():
            continue

        position = _evidence_position(description, proposed.evidence, proposed.kind)
        if position is None:
            continue

        flag = UrgencyFlag(
            kind=proposed.kind,
            evidence=proposed.evidence,
            detected_by="model",
        )

        combined[(flag.kind, flag.evidence)] = flag
        positions[(flag.kind, flag.evidence)] = position

    for flag in detect_urgency_phrases(description):
        key = (flag.kind, flag.evidence)
        combined.setdefault(key, flag)
        position = _evidence_position(description, flag.evidence, flag.kind)
        if position is not None:
            positions.setdefault(key, position)

    return sorted(
        combined.values(),
        key=lambda flag: (
            positions[(flag.kind, flag.evidence)],
            flag.kind,
        ),
    )

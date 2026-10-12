# Which stored jurisdictions a research query searches (US-04-D).
#
# The API contract's "Supported scope" rule: an Indiana query searches Indiana AND federal law,
# a federal query searches federal law only. An unsupported code is an error; it must never
# quietly widen the search to everything.

from app.schemas.intake import Jurisdiction

# The codes come from Shrey's Jurisdiction enum (the contract's spelling), so a typo can't slip
# in. They're stored as plain strings (.value) because they go straight into SQL, and the
# database driver may treat an enum member differently from the string it stands for.
INDIANA, FEDERAL = Jurisdiction.INDIANA.value, Jurisdiction.FEDERAL.value
SEARCH_JURISDICTIONS: dict[str, tuple[str, ...]] = {
    INDIANA: (INDIANA, FEDERAL),
    FEDERAL: (FEDERAL,),
}


# Turns a query's jurisdiction into the jurisdictions whose sources it may use.
# Input: code, the query's jurisdiction ("US-IN" or "US-FED")
# Output: the stored jurisdictions to search, the query's own first
# Used in: vector.py, keyword.py
def jurisdictions_for(code: str) -> tuple[str, ...]:
    try:
        return SEARCH_JURISDICTIONS[code]
    except KeyError:
        raise ValueError(f"unsupported jurisdiction: {code!r}") from None

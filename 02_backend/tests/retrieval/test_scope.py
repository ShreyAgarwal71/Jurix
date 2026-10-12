# Tests for app/retrieval/scope.py: which jurisdictions a query searches (no database needed).

import pytest

from app.retrieval.scope import jurisdictions_for
from app.schemas.intake import Jurisdiction


def test_an_indiana_query_searches_indiana_and_federal_law():
    assert jurisdictions_for("US-IN") == ("US-IN", "US-FED")


def test_a_federal_query_searches_federal_law_only():
    assert jurisdictions_for("US-FED") == ("US-FED",)


# The codes go straight into SQL, so they must be plain strings, not Jurisdiction enum members.
# The enum works as input, since a ResearchQuery may hand one over.
def test_codes_come_back_as_plain_strings_even_from_an_enum():
    codes = jurisdictions_for(Jurisdiction.INDIANA)

    assert codes == ("US-IN", "US-FED")
    assert all(type(code) is str for code in codes)


# The contract: an unsupported value is rejected, never silently widened. "IN" is the code case
# law used before migration 0007, so it must not be accepted either.
@pytest.mark.parametrize("code", ["US-CA", "IN", "US", ""])
def test_an_unsupported_jurisdiction_is_rejected(code):
    with pytest.raises(ValueError, match="unsupported jurisdiction"):
        jurisdictions_for(code)

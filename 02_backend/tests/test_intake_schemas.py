from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.intake import IntakeRequest, IntakeResponse, IssueCategory, Jurisdiction


def valid_request(**changes):
    return {
        "jurisdiction": "US-IN",
        "issue_category": "housing",
        "description": "My landlord kept my security deposit after I moved out.",
        **changes,
    }


def test_valid_request_trims_description_and_parses_choices():
    request = IntakeRequest.model_validate(valid_request(description="  " + "a" * 20 + "  "))

    assert request.description == "a" * 20
    assert request.jurisdiction is Jurisdiction.INDIANA
    assert request.issue_category is IssueCategory.HOUSING


@pytest.mark.parametrize("length", [20, 2000])
def test_description_accepts_inclusive_boundaries(length):
    assert len(IntakeRequest(**valid_request(description="a" * length)).description) == length


@pytest.mark.parametrize("description", ["a" * 19, "a" * 2001, " " * 20, 123, None])
def test_invalid_description_is_rejected(description):
    with pytest.raises(ValidationError):
        IntakeRequest(**valid_request(description=description))


def test_unicode_length_counts_code_points_not_encoded_bytes():
    request = IntakeRequest(**valid_request(description="🙂" * 20))
    assert len(request.description) == 20


@pytest.mark.parametrize("field", ["jurisdiction", "issue_category", "description"])
def test_required_fields_cannot_be_omitted(field):
    payload = valid_request()
    del payload[field]
    with pytest.raises(ValidationError):
        IntakeRequest(**payload)


@pytest.mark.parametrize(
    "changes",
    [
        {"jurisdiction": "US-CA"},
        {"issue_category": "criminal"},
        {"user_id": "another-user"},
        {"facts_status": "confirmed"},
    ],
)
def test_unsupported_choices_and_server_managed_fields_are_rejected(changes):
    with pytest.raises(ValidationError):
        IntakeRequest(**valid_request(**changes))


@pytest.mark.parametrize("jurisdiction", list(Jurisdiction))
@pytest.mark.parametrize("category", list(IssueCategory))
def test_all_supported_scope_choices(jurisdiction, category):
    IntakeRequest(**valid_request(jurisdiction=jurisdiction, issue_category=category))


def test_response_serializes_public_fields_and_utc_timestamp():
    response = IntakeResponse(
        **valid_request(),
        query_id="qry_demo_01",
        created_at=datetime(2026, 10, 3, 14, tzinfo=timezone(timedelta(hours=-4))),
    )

    assert response.model_dump(mode="json") == {
        **valid_request(),
        "query_id": "qry_demo_01",
        "facts_status": "not_extracted",
        "created_at": "2026-10-03T18:00:00Z",
        "disclaimer": "Research, not legal advice.",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"created_at": "2026-10-03T00:00:00"},
        {"query_id": ""},
        {"facts_status": "confirmed"},
        {"disclaimer": "No disclaimer"},
    ],
)
def test_response_rejects_invalid_server_output(changes):
    with pytest.raises(ValidationError):
        IntakeResponse(
            **{
                **valid_request(),
                "query_id": "qry_demo_01",
                "created_at": datetime(2026, 10, 3, tzinfo=UTC),
                **changes,
            }
        )

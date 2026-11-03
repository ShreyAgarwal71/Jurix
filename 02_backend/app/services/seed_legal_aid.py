"""Seed the curated legal-aid directory from verified public sources."""

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models.legal_aid import LegalAidOrganization
from app.schemas.legal_aid import LegalAidOrganizationResponse

# Public source pages checked on 2026-11-03.
# Website fields point to the pages used to verify each entry.
ENTRIES = [
    {
        "organization_id": "aid_indiana_legal_services",
        "name": "Indiana Legal Services",
        "jurisdiction": "US-IN",
        "phone": "1-844-243-8570",
        "website": "https://www.indianalegalservices.org/applyonline/",
        "notes": (
            "Civil legal assistance for eligible Indiana residents. "
            "Eligibility and availability apply; see the application page."
        ),
    },
    {
        "organization_id": "aid_indiana_legal_help",
        "name": "Indiana Legal Help",
        "jurisdiction": "US-IN",
        "phone": None,
        "website": "https://indianalegalhelp.org/get-help/",
        "notes": (
            "Directory of free and low-cost legal help in Indiana. "
            "Use the website to find local providers and their contact details."
        ),
    },
    {
        "organization_id": "aid_legal_services_corporation",
        "name": "Legal Services Corporation",
        "jurisdiction": "US-FED",
        "phone": None,
        "website": "https://www.lsc.gov/about-lsc/what-legal-aid/i-need-legal-help",
        "notes": (
            "National locator for local civil legal-aid organizations. "
            "Search by address or city; eligibility and services vary by provider."
        ),
    },
]


def seed_legal_aid(db: Session) -> int:
    """Insert or update maintained entries; the caller owns the transaction."""
    for entry in ENTRIES:
        validated = LegalAidOrganizationResponse.model_validate(entry)
        values = validated.model_dump(mode="json")
        values["id"] = values.pop("organization_id")

        statement = insert(LegalAidOrganization).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=["id"],
            set_={key: value for key, value in values.items() if key != "id"},
        )
        db.execute(statement)

    return len(ENTRIES)


def main() -> None:
    with SessionLocal.begin() as db:
        count = seed_legal_aid(db)

    print(f"Seeded {count} legal-aid directory entries.")


if __name__ == "__main__":
    main()

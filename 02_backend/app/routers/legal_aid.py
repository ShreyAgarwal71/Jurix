from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import HttpUrl, TypeAdapter
from sqlalchemy import select

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.models.legal_aid import LegalAidOrganization
from app.schemas.intake import Jurisdiction
from app.schemas.legal_aid import (
    LegalAidDirectoryResponse,
    LegalAidOrganizationResponse,
)

router = APIRouter(prefix="/legal-aid", tags=["legal-aid"])


@router.get("", response_model=LegalAidDirectoryResponse)
def get_legal_aid(
    jurisdiction: Annotated[Jurisdiction, Query()],
    user_id: ResearchUser,
    db: DbSession,
) -> LegalAidDirectoryResponse:
    organizations = db.scalars(
        select(LegalAidOrganization)
        .where(LegalAidOrganization.jurisdiction == jurisdiction.value)
        .order_by(
            LegalAidOrganization.name,
            LegalAidOrganization.id,
        )
    ).all()

    return LegalAidDirectoryResponse(
        jurisdiction=jurisdiction,
        organizations=[
            LegalAidOrganizationResponse(
                organization_id=organization.id,
                name=organization.name,
                jurisdiction=Jurisdiction(organization.jurisdiction),
                phone=organization.phone,
                website=TypeAdapter(HttpUrl).validate_python(organization.website),
                notes=organization.notes,
            )
            for organization in organizations
        ],
    )

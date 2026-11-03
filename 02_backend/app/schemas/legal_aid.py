from typing import Literal

from pydantic import BaseModel, ConfigDict, HttpUrl

from app.schemas.intake import Jurisdiction


class LegalAidOrganizationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: str
    name: str
    jurisdiction: Jurisdiction
    phone: str | None
    website: HttpUrl
    notes: str | None


class LegalAidDirectoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jurisdiction: Jurisdiction
    organizations: list[LegalAidOrganizationResponse]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

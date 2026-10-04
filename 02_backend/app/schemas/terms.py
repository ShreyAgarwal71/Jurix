from pydantic import BaseModel, ConfigDict, StrictBool, field_validator


class AcceptTermsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    accepted: StrictBool

    @field_validator("accepted")
    @classmethod
    def require_acceptance(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the research terms to continue.")
        return value

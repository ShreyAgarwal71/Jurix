from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, field_validator

PageAddress = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=2048)]
Browser = Annotated[str, StringConstraints(strict=True, max_length=500)]
Description = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=10, max_length=2000)
]
Code = Annotated[str, StringConstraints(strict=True, max_length=128)]
RequestId = Annotated[str, StringConstraints(strict=True, max_length=255)]
ReportStatus = Literal["open", "resolved"]


class LastFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Code | None = None
    request_id: RequestId | None = None
    occurred_at: AwareDatetime

    @field_validator("code", "request_id")
    @classmethod
    def without_nul(cls, value):
        if value is not None and "\x00" in value:
            raise ValueError("NUL characters are not allowed.")
        return value


class ProblemReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_address: PageAddress
    occurred_at: AwareDatetime
    browser: Browser
    last_failure: LastFailure | None = None
    description: Description

    @field_validator("page_address")
    @classmethod
    def app_path_only(cls, value):
        if (
            not value.startswith("/")
            or value.startswith("//")
            or any(char in value for char in "?#\\")
            or any(ord(char) < 33 or ord(char) == 127 for char in value)
        ):
            raise ValueError(
                "Page address must be an app path without an origin, query or fragment."
            )
        return value

    @field_validator("browser", "description")
    @classmethod
    def without_nul(cls, value):
        if "\x00" in value:
            raise ValueError("NUL characters are not allowed.")
        return value


class ResolveProblemReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["resolved"]


class ReportCreated(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str
    reference: str
    status: ReportStatus
    received_at: datetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


class ReportSummary(ReportCreated):
    description: str
    resolved_at: datetime | None


class ReportDetail(ReportSummary):
    page_address: str
    occurred_at: datetime
    browser: str
    last_failure: LastFailure | None


class MyReportsResponse(BaseModel):
    reports: list[ReportSummary]
    next_cursor: str | None
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


class AdminReportsResponse(BaseModel):
    reports: list[ReportDetail]
    next_cursor: str | None
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

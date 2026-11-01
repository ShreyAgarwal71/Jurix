from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StringConstraints,
)

# Preserve Markdown and HTML as supplied.
# Any frontend renderer must display raw HTML as text.
NoteBody = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=100000,
        strict=True,
    ),
]


class MatterNoteWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: NoteBody


class MatterNoteResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
    )

    id: str
    matter_id: str
    body: str
    created_at: AwareDatetime
    updated_at: AwareDatetime

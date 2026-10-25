from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StringConstraints,
)

ItemType = Literal["answer", "case", "statute", "document"]

ResourceId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        strict=True,
    ),
]


class MatterItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_type: ItemType
    item_id: ResourceId


class MatterItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    matter_id: str
    item_type: ItemType
    item_id: str
    added_at: AwareDatetime

    title: str
    citation: str | None
    href: str

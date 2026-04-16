from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


def to_camel(field_name: str) -> str:
    if not field_name:
        return field_name
    return field_name[0].lower() + field_name[1:]


class CRMEssenceDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, alias_generator=to_camel)

    Id: UUID
    Title: str
    Description: str | None = None
    Priority: int | str
    Status: int | str
    CreatedById: UUID
    AssignedToId: UUID | None = None
    DueDate: datetime | None = None
    CreatedAtUtc: datetime
    CompletedAtUtc: datetime | None = None
    TimeTracked: str | None = None
    Price: Decimal | None = None
    CreatedForOrganization: UUID | None = None
    Stages: list[Any] = Field(default_factory=list)


class CRMOrganizationListItemDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, alias_generator=to_camel)

    Id: UUID
    Name: str
    Description: str | None = None


class CRMOrganizationDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, alias_generator=to_camel)

    Id: UUID
    Name: str
    Inn: str | None = None
    Ogrn: str | None = None
    Email: str | None = None
    Phone: str | None = None
    Website: str | None = None
    City: str | None = None
    CreateDate: date | datetime
    Type: int | str
    Status: int | str
    Users: list[Any] = Field(default_factory=list)
    Essences: list[CRMEssenceDTO] = Field(default_factory=list)

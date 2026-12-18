from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


def non_empty(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("String should have at least 1 character")
    return value


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value): return non_empty(value)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TicketCreate(BaseModel):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: Literal["Technical", "Billing", "General"]
    priority: Literal["Low", "Medium", "High"]

    @field_validator("title", "description")
    @classmethod
    def validate_text(cls, value): return non_empty(value)


class TicketUpdatePut(BaseModel):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: Literal["Technical", "Billing", "General"]
    priority: Literal["Low", "Medium", "High"]

    @field_validator("title", "description")
    @classmethod
    def validate_text(cls, value): return non_empty(value)


class TicketPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    category: Literal["Technical", "Billing", "General"] | None = None
    priority: Literal["Low", "Medium", "High"] | None = None

    @model_validator(mode="after")
    def at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("At least one field is required")
        return self

    @field_validator("title", "description", "category", "priority", mode="before")
    @classmethod
    def reject_null_values(cls, value):
        if value is None:
            raise ValueError("Field may be omitted but cannot be null")
        return value

    @field_validator("title", "description")
    @classmethod
    def validate_optional_text(cls, value):
        return non_empty(value)


class AdminTicketPatch(BaseModel):
    status: Literal["Open", "In Progress", "Resolved", "Closed"] | None = None
    priority: Literal["Low", "Medium", "High"] | None = None

    @model_validator(mode="after")
    def at_least_one(self):
        if not self.model_fields_set:
            raise ValueError("At least one field is required")
        return self

    @field_validator("status", "priority", mode="before")
    @classmethod
    def reject_null_values(cls, value):
        if value is None:
            raise ValueError("Field may be omitted but cannot be null")
        return value


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    user_id: int
    created_at: datetime
    updated_at: datetime


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: str
    is_active: bool


class RecentTicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    status: str
    priority: str
    created_at: datetime


class UserDashboardResponse(BaseModel):
    user_id: int
    user_name: str
    welcome_message: str
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int
    recent_tickets: list[RecentTicketResponse]


class AdminDashboardResponse(BaseModel):
    total_users: int
    total_tickets: int
    open: int
    in_progress: int
    resolved: int
    closed: int


class AdminTicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    category: str
    priority: str
    status: str
    user_id: int
    user_name: str
    user_email: str


class MessageResponse(BaseModel):
    message: str

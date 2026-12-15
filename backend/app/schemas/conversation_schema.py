from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ConversationCreate(BaseModel):
    chat_type: Literal["general", "website", "comparison"] = "general"
    website_ids: list[int] = Field(default_factory=list, max_length=10)
    title: str | None = Field(default=None, max_length=200)

    @field_validator("website_ids")
    @classmethod
    def unique_website_ids(cls, value: list[int]) -> list[int]:
        return list(dict.fromkeys(value))


class ConversationMessageCreate(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)
    sources: list[dict] = Field(default_factory=list, max_length=100)


class ConversationMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    sources: list[dict]
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationResponse(BaseModel):
    id: str
    title: str | None
    chat_type: str
    website_ids: list[int]
    summary: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetailResponse(ConversationResponse):
    messages: list[ConversationMessageResponse] = Field(default_factory=list)


class ConversationSummaryUpdate(BaseModel):
    summary: str = Field(min_length=1, max_length=12000)

from pydantic import BaseModel, Field, field_validator


class ChatMessage(BaseModel):
    role: str
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        if value not in {"user", "assistant"}:
            raise ValueError("Chat history roles must be 'user' or 'assistant'.")
        return value


class WebsiteChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=36)
    history: list[ChatMessage] = Field(default_factory=list, max_length=12)
    booking_user_id: int | None = Field(default=None, gt=0)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be empty.")
        return value


class ChatSource(BaseModel):
    type: str
    title: str | None = None
    url: str | None = None
    excerpt: str | None = None
    matched_fields: list[str] = Field(default_factory=list)
    review_id: int | None = None


class WebsiteChatResponse(BaseModel):
    website_id: int
    conversation_id: str | None = None
    answer: str
    sources: list[ChatSource]
    retrieved_items: int


class WebsiteComparisonRequest(BaseModel):
    website_ids: list[int] = Field(min_length=2, max_length=10)
    conversation_id: str | None = Field(default=None, max_length=36)
    message: str = Field(min_length=1, max_length=4000)
    histories: dict[str, list[ChatMessage]] = Field(default_factory=dict)
    conversation_history: list[ChatMessage] = Field(default_factory=list, max_length=12)

    @field_validator("message")
    @classmethod
    def validate_comparison_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be empty.")
        return value


class WebsiteComparisonSource(BaseModel):
    website_id: int
    website_name: str
    website_url: str
    type: str
    title: str | None = None
    url: str | None = None
    excerpt: str | None = None


class WebsiteComparisonResponse(BaseModel):
    conversation_id: str | None = None
    answer: str
    sources: list[WebsiteComparisonSource]
    website_results: list[dict]

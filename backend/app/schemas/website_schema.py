
from pydantic import BaseModel, HttpUrl, ConfigDict
from datetime import datetime


class WebsiteCreate(BaseModel):
    url: HttpUrl


class WebsiteResponse(BaseModel):
    id: int
    url: str
    domain: str | None
    title: str | None
    status: str
    created_at: datetime | None

    model_config = ConfigDict(from_attributes=True)

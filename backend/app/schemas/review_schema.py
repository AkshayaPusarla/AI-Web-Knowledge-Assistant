from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReviewResponse(BaseModel):
    id: int
    website_id: int
    page_id: int | None = None
    reviewer_name: str | None = None
    rating: float | None = None
    review_text: str
    review_date: datetime | None = None
    source_url: str | None = None
    scraped_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ReviewListResponse(BaseModel):
    website_id: int
    total_records: int
    limit: int
    offset: int
    reviews: list[ReviewResponse]

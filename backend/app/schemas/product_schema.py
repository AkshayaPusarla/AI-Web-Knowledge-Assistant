from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ProductResponse(BaseModel):
    id: int
    website_id: int
    title: str
    product_url: str
    price: str | None = None
    availability: str | None = None
    rating: str | None = None
    description: str | None = None
    upc: str | None = None
    image_url: str | None = None
    scraped_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ProductListResponse(BaseModel):
    website_id: int
    total_records: int
    limit: int
    offset: int
    products: list[ProductResponse]

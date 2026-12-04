
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    DateTime,
    ForeignKey
)
from sqlalchemy.sql import func

from app.database.database import Base


class Review(Base):

    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False
    )

    page_id = Column(
        Integer,
        ForeignKey("scraped_pages.id"),
        nullable=True
    )

    reviewer_name = Column(String, nullable=True)

    rating = Column(Float, nullable=True)

    review_text = Column(Text, nullable=False)

    review_date = Column(DateTime(timezone=True), nullable=True)

    source_url = Column(String, nullable=True)

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

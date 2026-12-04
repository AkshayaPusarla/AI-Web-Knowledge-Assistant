
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey
)
from sqlalchemy.sql import func

from app.database.database import Base


class WebsiteImage(Base):

    __tablename__ = "website_images"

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

    image_url = Column(String, nullable=False)

    alt_text = Column(Text, nullable=True)

    caption = Column(Text, nullable=True)

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

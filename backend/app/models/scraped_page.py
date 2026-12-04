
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


class ScrapedPage(Base):

    __tablename__ = "scraped_pages"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False
    )

    page_url = Column(String, nullable=False)

    title = Column(String, nullable=True)

    meta_description = Column(Text, nullable=True)

    headings = Column(Text, nullable=True)

    content = Column(Text, nullable=True)

    content_hash = Column(String, nullable=True)

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

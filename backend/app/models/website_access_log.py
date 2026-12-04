from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from app.database.database import Base


class WebsiteAccessLog(Base):
    __tablename__ = "website_access_logs"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False,
        index=True
    )

    access_method = Column(String(20), nullable=False)
    access_status = Column(String(40), nullable=False)

    status_code = Column(Integer, nullable=True)
    response_url = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)

    attempted_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
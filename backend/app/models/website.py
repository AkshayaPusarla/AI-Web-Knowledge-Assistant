
from sqlalchemy import Column, Integer, String, DateTime, Float
from sqlalchemy.sql import func

from app.database.database import Base


class Website(Base):

    __tablename__ = "websites"

    id = Column(Integer, primary_key=True, index=True)

    url = Column(String, unique=True, nullable=False)

    domain = Column(String, nullable=True)

    title = Column(String, nullable=True)

    status = Column(String, default="pending")

    content_hash = Column(String, nullable=True)

    category = Column(String(80), nullable=True)

    category_confidence = Column(Float, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    last_scraped_at = Column(DateTime(timezone=True), nullable=True)

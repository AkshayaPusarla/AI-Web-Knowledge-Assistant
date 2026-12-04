from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database.database import Base


class Product(Base):
    __tablename__ = "products"

    __table_args__ = (
        UniqueConstraint(
            "website_id",
            "product_url",
            name="uq_products_website_product_url"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False,
        index=True
    )

    title = Column(String(500), nullable=False)
    product_url = Column(String(2000), nullable=False, index=True)

    # Keep price as text so currencies and formatted values are preserved.
    price = Column(String(100), nullable=True)
    availability = Column(String(255), nullable=True)
    rating = Column(String(50), nullable=True)

    description = Column(Text, nullable=True)
    upc = Column(String(100), nullable=True)
    image_url = Column(String(2000), nullable=True)

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
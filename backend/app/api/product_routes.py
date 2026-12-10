from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.product import Product
from app.models.website import Website
from app.schemas.product_schema import ProductListResponse


router = APIRouter(
    prefix="/websites",
    tags=["Product Management"],
)


@router.get(
    "/{website_id}/products",
    response_model=ProductListResponse,
)
def get_website_products(
    website_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Return stored products for a website, with pagination."""
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Website with ID {website_id} was not found.",
        )

    query = db.query(Product).filter(
        Product.website_id == website_id
    )
    total_records = query.count()

    products = (
        query
        .order_by(Product.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "website_id": website_id,
        "total_records": total_records,
        "limit": limit,
        "offset": offset,
        "products": products,
    }

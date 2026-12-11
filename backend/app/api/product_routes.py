from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.product import Product
from app.models.website import Website
from app.schemas.product_schema import ProductListResponse
from app.api.demo_golf_routes import SITES, PHOTO_URLS


router = APIRouter(
    prefix="/websites",
    tags=["Product Management"],
)



@router.post("/demo-golf/seed-venues")
def seed_demo_golf_venues(db: Session = Depends(get_db)):
    """Create three fictional venue listings for each registered demo golf brand.

    This is idempotent: existing demo venue rows are left untouched.
    """
    created = 0
    for site in SITES:
        website = db.query(Website).filter(
            Website.url.like(f"%/demo-golf/{site['slug']}/%")
        ).first()
        if not website:
            continue

        existing_urls = {
            product.product_url
            for product in db.query(Product).filter(
                Product.website_id == website.id
            ).all()
        }

        photo_keys = list(PHOTO_URLS.keys())
        site_photo_index = photo_keys.index(site["slug"])
        venue_photos = [
            PHOTO_URLS[photo_keys[(site_photo_index + offset) % len(photo_keys)]][0]
            for offset in range(3)
        ]
        venues = [
            {
                "suffix": "championship-course",
                "title": f"{site['name']} — {site['course']}",
                "price": f"₹{site['price']:,} per player",
                "rating": f"{site['rating']}/5",
                "availability": site["availability"],
                "description": (
                    f"Main {site['holes']}-hole, par {site['par']} golf course in "
                    f"{site['city']}, {site['state']}. {site['feature']} "
                    f"Cleanliness score: {site['cleanliness']}/10. "
                    f"Facilities: {', '.join(site['facilities'])}."
                ),
            },
            {
                "suffix": "executive-course",
                "title": f"{site['name']} — Executive 9-Hole Course",
                "price": f"₹{max(900, int(site['price'] * 0.62)):,} per player",
                "rating": f"{max(3.5, site['rating'] - 0.2):.1f}/5",
                "availability": "More flexible tee times; suitable for shorter rounds.",
                "description": (
                    f"A shorter nine-hole layout operated by {site['name']} in "
                    f"{site['city']}. Includes practice greens and club rental. "
                    "Fictional demo venue listing for multi-venue testing."
                ),
            },
            {
                "suffix": "academy-practice-centre",
                "title": f"{site['name']} — Golf Academy & Practice Centre",
                "price": f"₹{max(500, int(site['price'] * 0.28)):,} per session",
                "rating": f"{max(3.5, site['rating'] - 0.1):.1f}/5",
                "availability": "Practice bays and coaching sessions; advance booking recommended.",
                "description": (
                    f"Practice and coaching venue associated with {site['name']} in "
                    f"{site['city']}. Includes lessons, putting practice and equipment "
                    "support. Fictional demo venue listing for multi-venue testing."
                ),
            },
        ]

        for venue_index, venue in enumerate(venues):
            product_url = f"{website.url.rstrip('/')}#{venue['suffix']}"
            if product_url in existing_urls:
                continue
            db.add(Product(
                website_id=website.id,
                title=venue["title"],
                product_url=product_url,
                price=venue["price"],
                rating=venue["rating"],
                availability=venue["availability"],
                description=venue["description"],
                image_url=venue_photos[venue_index],
                upc=None,
            ))
            created += 1

    db.commit()
    return {"created": created, "message": "Demo golf venue listings are ready."}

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

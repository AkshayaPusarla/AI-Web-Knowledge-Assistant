"""Demo booking platform API.

All venues, availability, accounts and bookings are synthetic demo data.
This module is intentionally separate from the web-scraping domain models.
"""
from datetime import date, datetime, timedelta
from secrets import token_hex
from typing import Optional
import json
import os

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Session, relationship

from app.database.database import Base, get_db
from app.services import tee_sheet as _tee_sheet  # noqa: F401  registers the tee-sheet tables

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

router = APIRouter(prefix="/booking", tags=["Demo booking platform"])


class DemoVenue(Base):
    __tablename__ = "demo_booking_venues"
    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    category = Column(String(30), nullable=False)
    city = Column(String(100), nullable=False)
    region = Column(String(100), nullable=False)
    description = Column(String(500), nullable=False)
    rating = Column(String(10), nullable=False, default="4.5")
    price_from = Column(Integer, nullable=False)
    manager_username = Column(String(80), nullable=False, unique=True)
    active = Column(Boolean, default=True, nullable=False)


class DemoUser(Base):
    __tablename__ = "demo_booking_users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    password = Column(String(120), nullable=False)
    full_name = Column(String(140), nullable=False)
    email = Column(String(160), nullable=False)
    role = Column(String(30), nullable=False)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), nullable=True)


class DemoSession(Base):
    __tablename__ = "demo_booking_sessions"
    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(128), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("demo_booking_users.id"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class DemoBooking(Base):
    __tablename__ = "demo_bookings"
    id = Column(Integer, primary_key=True, index=True)
    confirmation_code = Column(String(20), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("demo_booking_users.id"), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), nullable=False, index=True)
    booking_date = Column(Date, nullable=False, index=True)
    slot = Column(String(30), nullable=False)
    party_size = Column(Integer, nullable=False, default=2)
    amount = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="confirmed")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("venue_id", "booking_date", "slot", name="uq_demo_venue_date_slot"),)


VENUE_SEED = [
    ("fairway-escape", "Fairway Escape Golf Club", "golf", "Hyderabad", "Telangana", "Lake-side 18-hole championship course with a modern clubhouse.", 4.7, 2400, "manager_fairway"),
    ("green-valley", "Green Valley Golf Resort", "golf", "Bengaluru", "Karnataka", "Rolling fairways, resort stay and a short-game practice zone.", 4.5, 3200, "manager_green"),
    ("blue-heron", "Blue Heron Golf Club", "golf", "Visakhapatnam", "Andhra Pradesh", "Bay-view course with practice greens and a relaxed clubhouse.", 4.7, 2750, "manager_blue"),
    ("royal-oaks", "Royal Oaks Golf Estate", "golf", "Mysuru", "Karnataka", "Premium estate course with mature fairways and fine dining.", 4.8, 3600, "manager_royal"),
    ("eagle-ridge", "Eagle Ridge Golf", "golf", "Pune", "Maharashtra", "Elevated tees, wide fairways and panoramic hill views.", 4.6, 2800, "manager_eagle"),
    ("sunrise-links", "Sunrise Links Club", "golf", "Chennai", "Tamil Nadu", "A friendly nine-hole course with early-morning tee times.", 4.3, 1500, "manager_sunrise"),
    ("birdie-bay", "Birdie Bay Golf & Leisure", "golf", "Goa", "Goa", "A relaxed resort course with lessons and family-friendly facilities.", 4.2, 1900, "manager_birdie"),
    ("pinecrest", "Pinecrest Golf Park", "golf", "Ooty", "Tamil Nadu", "Cool-weather golf through pine-lined fairways and sloping greens.", 4.6, 2600, "manager_pinecrest"),
    ("olive-table", "Olive Table Bistro", "restaurant", "Hyderabad", "Telangana", "Contemporary Indian and Mediterranean dining with garden seating.", 4.6, 900, "manager_olive"),
    ("coastal-kitchen", "Coastal Kitchen", "restaurant", "Visakhapatnam", "Andhra Pradesh", "Seafood-forward coastal menu with family and group tables.", 4.5, 750, "manager_coastal"),
    ("terrace-social", "Terrace Social", "restaurant", "Bengaluru", "Karnataka", "Rooftop dining, small plates and a lively evening atmosphere.", 4.4, 1100, "manager_terrace"),
    ("the-spice-room", "The Spice Room", "restaurant", "Chennai", "Tamil Nadu", "Regional tasting menus and comfortable private dining.", 4.7, 1250, "manager_spice"),
]
SLOT_OPTIONS = {
    "spa": [("10:00 AM", 140), ("12:00 PM", 140), ("03:00 PM", 160), ("05:00 PM", 160)],
    "golf": [("06:30 AM", 2400), ("07:40 AM", 2600), ("09:10 AM", 2800), ("03:20 PM", 2200)],
    "restaurant": [("12:00 PM", 900), ("01:30 PM", 1000), ("07:00 PM", 1200), ("08:30 PM", 1400)],
}


def seed_demo_data(db: Session):
    """Idempotently add missing demo venues and their manager accounts."""
    existing_venues = {venue.slug: venue for venue in db.query(DemoVenue).all()}
    for slug, name, category, city, region, description, rating, price, manager in VENUE_SEED:
        venue = existing_venues.get(slug)
        if venue is None:
            venue = DemoVenue(slug=slug, name=name, category=category, city=city, region=region,
                              description=description, rating=str(rating), price_from=price,
                              manager_username=manager)
            db.add(venue)
            db.flush()
            existing_venues[slug] = venue

    existing_users = {user.username: user for user in db.query(DemoUser).all()}
    if "customer" not in existing_users:
        db.add(DemoUser(username="customer", password="demo123", full_name="Alex Morgan",
                         email="alex@example.com", role="customer"))
    if "owner" not in existing_users:
        db.add(DemoUser(username="owner", password="demo123", full_name="Platform Owner",
                         email="owner@example.com", role="owner"))
    for slug, name, category, city, region, description, rating, price, manager in VENUE_SEED:
        if manager not in existing_users:
            venue = existing_venues[slug]
            db.add(DemoUser(username=manager, password="demo123", full_name=f"{name} Manager",
                            email=f"{manager}@demo.example", role="venue_manager", venue_id=venue.id))
    db.commit()
    from app.services.tee_sheet import seed_venues
    seed_venues(db)


def venue_dict(v):
    return {"id": v.id, "slug": v.slug, "name": v.name, "category": v.category,
            "city": v.city, "region": v.region, "description": v.description,
            "rating": float(v.rating), "price_from": v.price_from}


def booking_dict(b, db):
    user = db.query(DemoUser).filter(DemoUser.id == b.user_id).first()
    venue = db.query(DemoVenue).filter(DemoVenue.id == b.venue_id).first()
    return {"id": b.id, "confirmation_code": b.confirmation_code,
            "customer": user.full_name if user else "Customer",
            "customer_email": user.email if user else "",
            "user_id": b.user_id, "venue_id": b.venue_id,
            "venue_name": venue.name if venue else "Venue",
            "category": venue.category if venue else "",
            "booking_date": b.booking_date.isoformat(), "slot": b.slot,
            "party_size": b.party_size, "amount": b.amount, "status": b.status}


def available_slots(venue, booking_date, db):
    from app.services.tee_sheet import tee_slots
    booked = {b.slot for b in db.query(DemoBooking).filter(
        DemoBooking.venue_id == venue.id, DemoBooking.booking_date == booking_date,
        DemoBooking.status == "confirmed").all()}
    # A manager's date-specific schedule overrides the default demo slots.
    custom = db.query(DemoVenueSchedule).filter(
        DemoVenueSchedule.venue_id == venue.id,
        DemoVenueSchedule.schedule_date == booking_date
    ).order_by(DemoVenueSchedule.slot).all()
    if not custom:
        # Venues with a tee sheet (the Greeter-linked clubs and spas) use it; the rest keep the default demo slots.
        sheet = tee_slots(db, venue, booking_date)
        if sheet is not None:
            return sheet
    source = [(item.slot, item.price, item.enabled) for item in custom] if custom else [
        (time, price, True) for time, price in SLOT_OPTIONS[venue.category]
    ]
    return [{"time": time, "price": price, "enabled": bool(enabled),
             "available": bool(enabled) and time not in booked}
            for time, price, enabled in source]


class LoginRequest(BaseModel):
    username: str
    password: str


class BookingRequest(BaseModel):
    user_id: int
    venue_id: int
    booking_date: date
    slot: str
    party_size: int = Field(default=2, ge=1, le=20)


class AssistantRequest(BaseModel):
    user_id: int
    message: str
    venue_id: Optional[int] = None
    booking_date: Optional[date] = None
    slot: Optional[str] = None
    party_size: Optional[int] = Field(default=None, ge=1, le=20)


@router.on_event("startup")
def initialize_booking_tables():
    Base.metadata.create_all(bind=__import__("app.database.database", fromlist=["engine"]).engine)
    db = next(get_db())
    try:
        seed_demo_data(db)
    finally:
        db.close()


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    seed_demo_data(db)
    user = db.query(DemoUser).filter(DemoUser.username == payload.username,
                                     DemoUser.password == payload.password).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid demo username or password.")
    token = token_hex(32)
    db.add(DemoSession(token=token, user_id=user.id,
                       expires_at=datetime.utcnow() + timedelta(hours=12)))
    db.commit()
    venue = db.query(DemoVenue).filter(DemoVenue.id == user.venue_id).first() if user.venue_id else None
    return {"token": token, "user": {"id": user.id, "username": user.username, "full_name": user.full_name,
                     "email": user.email, "role": user.role,
                     "venue_id": user.venue_id, "venue_name": venue.name if venue else None}}


def _with_currency(db, rows):
    profiles = {p.venue_id: p for p in db.query(_tee_sheet.DemoVenueProfile).all()}
    for row in rows:
        p = profiles.get(row["id"])
        row["currency"] = p.currency if p else "INR"
        row["greeter_demo"] = bool(p and p.greeter_resort_ref)
    return rows


@router.get("/venues")
def list_venues(category: Optional[str] = None, db: Session = Depends(get_db)):
    seed_demo_data(db)
    query = db.query(DemoVenue).filter(DemoVenue.active.is_(True))
    if category in ("golf", "restaurant", "spa"):
        query = query.filter(DemoVenue.category == category)
    return _with_currency(db, [venue_dict(v) for v in query.order_by(DemoVenue.category, DemoVenue.name).all()])


@router.get("/venues/{venue_id}/profile")
def venue_profile(venue_id: int, db: Session = Depends(get_db)):
    """Public demo facts about a venue: hours, player limits, restrictions, how the club takes bookings."""
    venue = db.query(DemoVenue).filter(DemoVenue.id == venue_id, DemoVenue.active.is_(True)).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found.")
    profile = _tee_sheet.profile_for(db, venue.id)
    return _tee_sheet.profile_dict(profile) if profile else None


@router.get("/venues/{venue_id}")
def get_venue(venue_id: int, db: Session = Depends(get_db)):
    venue = db.query(DemoVenue).filter(DemoVenue.id == venue_id, DemoVenue.active.is_(True)).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found.")
    return venue_dict(venue)


@router.get("/venues/{venue_id}/availability")
def get_availability(venue_id: int, booking_date: date, db: Session = Depends(get_db)):
    venue = db.query(DemoVenue).filter(DemoVenue.id == venue_id, DemoVenue.active.is_(True)).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found.")
    if booking_date < date.today():
        raise HTTPException(status_code=400, detail="Choose today or a future date.")
    return {"venue": venue_dict(venue), "date": booking_date.isoformat(),
            "slots": available_slots(venue, booking_date, db)}


@router.post("/bookings")
def create_booking(payload: BookingRequest, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, payload.user_id, authorization)
    if user.role != "customer":
        user = None
    venue = db.query(DemoVenue).filter(DemoVenue.id == payload.venue_id, DemoVenue.active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=403, detail="Only a signed-in customer can create a booking.")
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found.")
    if payload.booking_date < date.today():
        raise HTTPException(status_code=400, detail="Choose today or a future date.")
    slot = next((s for s in available_slots(venue, payload.booking_date, db) if s["time"] == payload.slot), None)
    if not slot:
        raise HTTPException(status_code=409, detail="That slot is no longer available. Refresh availability.")
    if slot.get("capacity") and payload.party_size > slot["capacity"]:
        raise HTTPException(status_code=400, detail=f"This time fits at most {slot['capacity']} player(s).")
    booking = DemoBooking(confirmation_code="BK-" + token_hex(3).upper(),
                          user_id=user.id, venue_id=venue.id, booking_date=payload.booking_date,
                          slot=payload.slot, party_size=payload.party_size, amount=slot["price"])
    db.add(booking)
    try:
        db.commit()
        db.refresh(booking)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="That slot was just booked. Please choose another time.")
    return booking_dict(booking, db)


@router.get("/bookings")
def list_bookings(user_id: int, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    query = db.query(DemoBooking)
    if user.role == "customer":
        query = query.filter(DemoBooking.user_id == user.id)
    elif user.role == "venue_manager":
        query = query.filter(DemoBooking.venue_id == user.venue_id)
    return [booking_dict(b, db) for b in query.order_by(DemoBooking.created_at.desc()).all()]


@router.get("/manager/summary")
def manager_summary(user_id: int, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "venue_manager":
        user = None
    if not user:
        raise HTTPException(status_code=403, detail="Venue manager access required.")
    venue = db.query(DemoVenue).filter(DemoVenue.id == user.venue_id).first()
    bookings = db.query(DemoBooking).filter(DemoBooking.venue_id == user.venue_id).all()
    return {"venue": venue_dict(venue), "total_bookings": len(bookings),
            "confirmed_bookings": sum(b.status == "confirmed" for b in bookings),
            "revenue": sum(b.amount for b in bookings if b.status == "confirmed")}


@router.get("/owner/summary")
def owner_summary(user_id: int, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "owner":
        user = None
    if not user:
        raise HTTPException(status_code=403, detail="Platform owner access required.")
    venues = db.query(DemoVenue).filter(DemoVenue.active.is_(True)).all()
    bookings = db.query(DemoBooking).all()
    return {"venue_count": len(venues), "booking_count": len(bookings),
            "revenue": sum(b.amount for b in bookings if b.status == "confirmed"),
            "venues": [venue_dict(v) for v in venues]}


def _grounded_cookie_answer(message: str, context: dict, fallback: str) -> str:
    """Generate a concise answer using only verified venue/booking context."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return fallback
    try:
        from groq import Groq
        client = Groq(api_key=api_key, timeout=12.0, max_retries=0)
        completion = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            messages=[
                {"role": "system", "content": (
                    "You are Cookie, a helpful venue concierge. Answer using only the supplied "
                    "JSON context. Never invent amenities, menus, opening hours, policies, prices, "
                    "availability or booking status. If a detail is absent, say it is not listed. "
                    "Do not claim a booking is complete unless the system confirms it. Be warm and concise."
                )},
                {"role": "user", "content": "Question: " + message[:1200] + "\nVerified context: " + json.dumps(context, ensure_ascii=False)[:7000]},
            ],
            temperature=0.2,
            max_completion_tokens=320,
        )
        answer = (completion.choices[0].message.content or "").strip()
        return answer or fallback
    except Exception:
        return fallback


def _interpret_booking_message(message: str) -> dict:
    """Use the configured Groq model to extract booking search intent.

    The model only structures the user's request. Venue details, prices,
    availability and bookings are always read from the booking database.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return {}
    try:
        from groq import Groq
        client = Groq(api_key=api_key, timeout=12.0, max_retries=0)
        completion = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            messages=[
                {"role": "system", "content": (
                    "Extract booking search intent. Return valid JSON only with keys "
                    "action, venue_name, category, city. action must be one of "
                    "discover, availability, book, compare, other. category must be "
                    "golf, restaurant, or empty. Do not invent venue names or cities. "
                    "Only extract values explicitly stated or clearly implied."
                )},
                {"role": "user", "content": message[:1200]},
            ],
            temperature=0,
            max_completion_tokens=180,
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
        if not isinstance(parsed, dict):
            return {}
        return {
            "action": str(parsed.get("action") or "other").lower(),
            "venue_name": str(parsed.get("venue_name") or "").strip(),
            "category": str(parsed.get("category") or "").lower(),
            "city": str(parsed.get("city") or "").strip(),
        }
    except Exception:
        # Keep booking discovery usable if the model or API is unavailable.
        return {}


@router.post("/assistant")
def booking_assistant(payload: AssistantRequest, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, payload.user_id, authorization)
    if not user:
        raise HTTPException(status_code=404, detail="Please sign in before using the booking assistant.")
    text = payload.message.lower()
    if user.role == "venue_manager":
        manager_venue = db.query(DemoVenue).filter(DemoVenue.id == user.venue_id).first()
        if not manager_venue:
            raise HTTPException(status_code=404, detail="Your assigned venue could not be found.")
        own_bookings = db.query(DemoBooking).filter(DemoBooking.venue_id == user.venue_id).all()
        confirmed = [item for item in own_bookings if item.status == "confirmed"]
        revenue = sum(item.amount for item in confirmed)
        if any(word in text for word in ("availability", "available", "schedule", "slots", "calendar")):
            requested_date = payload.booking_date or date.today()
            slots = available_slots(manager_venue, requested_date, db)
            open_slots = [item for item in slots if item["available"]]
            details = ", ".join(item["time"] for item in open_slots) if open_slots else "No slots are currently available."
            return {"status": "info", "reply": f"{manager_venue.name} has {len(open_slots)} available slot(s) on {requested_date.isoformat()}. {details}", "venue": venue_dict(manager_venue), "slots": slots}
        cancelled = sum(item.status == "cancelled" for item in own_bookings)
        manager_context = {
            "venue": venue_dict(manager_venue),
            "booking_summary": {
                "total": len(own_bookings), "confirmed": len(confirmed),
                "cancelled": cancelled, "confirmed_demo_revenue": revenue,
            },
            "upcoming_confirmed_bookings": [
                {"date": item.booking_date.isoformat(), "time": item.slot,
                 "party_size": item.party_size, "amount": item.amount}
                for item in own_bookings
                if item.status == "confirmed" and item.booking_date >= date.today()
            ][:10],
        }
        fallback = (
            f"For {manager_venue.name}: {len(own_bookings)} total bookings, "
            f"{len(confirmed)} confirmed bookings, {cancelled} cancelled bookings "
            f"and {revenue:,} in confirmed demo revenue. These figures include only your assigned venue."
        )
        reply = _grounded_cookie_answer(payload.message, manager_context, fallback)
        return {"status": "info", "reply": reply, "venue": venue_dict(manager_venue)}
    plan = _interpret_booking_message(payload.message)
    venue = db.query(DemoVenue).filter(DemoVenue.id == payload.venue_id).first() if payload.venue_id else None
    if not venue and plan.get("venue_name"):
        requested_name = plan["venue_name"].lower()
        venue = next((v for v in db.query(DemoVenue).all()
                      if requested_name in v.name.lower() or v.name.lower() in requested_name), None)
    if not venue:
        venue = next((v for v in db.query(DemoVenue).all()
                      if v.name.lower() in text or v.slug.replace("-", " ") in text), None)
    if not venue:
        matches = db.query(DemoVenue).filter(DemoVenue.category == ("restaurant" if "restaurant" in text or "table" in text or "dinner" in text else "golf")).all()
        if any(word in text for word in ("book", "reserve", "tee time", "table")) and len(matches) == 1:
            venue = matches[0]
    booking_intent = plan.get("action") in ("availability", "book") or any(
        word in text for word in ("book", "reserve", "availability", "available", "slot", "tee time")
    )
    if venue and not booking_intent and "compare" not in text:
        context = {"venue": venue_dict(venue)}
        fallback = (
            f"{venue.name} is a {venue.category} venue in {venue.city}, {venue.region}. "
            f"{venue.description} The listed starting price is {venue.price_from:,} and its demo rating is {venue.rating}/5. "
            "More detailed facilities, opening hours and policies are not included in the booking record."
        )
        return {"status": "info", "reply": _grounded_cookie_answer(payload.message, context, fallback), "venue": venue_dict(venue)}
    if plan.get("action") in ("availability", "book") or any(word in text for word in ("book", "reserve", "availability", "available", "slot", "tee time")):
        if not venue:
            return {"status": "needs_input", "reply": "Which venue would you like to book? Tell me the venue name or choose one from the venue list."}
        if not payload.booking_date:
            return {"status": "needs_input", "reply": f"Sure — what date would you like to visit {venue.name}?"}
        if not payload.slot:
            slots = available_slots(venue, payload.booking_date, db)
            return {"status": "needs_input", "reply": "Here are the available times. Which one should I reserve?",
                    "venue": venue_dict(venue), "slots": slots, "date": payload.booking_date.isoformat()}
        if user.role != "customer":
            return {"status": "blocked", "reply": "Bookings can only be made from a customer account. Please switch to the customer demo login."}
        request = BookingRequest(user_id=user.id, venue_id=venue.id, booking_date=payload.booking_date,
                                 slot=payload.slot, party_size=payload.party_size or 2)
        result = create_booking(request, authorization, db)
        return {"status": "booked", "reply": f"You're booked at {venue.name} for {payload.booking_date.isoformat()} at {payload.slot}. Your confirmation is {result['confirmation_code']}.",
                "booking": result}
    venues = db.query(DemoVenue).filter(DemoVenue.active.is_(True)).all()
    requested_category = plan.get("category")
    if requested_category in ("golf", "restaurant"):
        venues = [v for v in venues if v.category == requested_category]
    elif "golf" in text or "course" in text or "tee" in text:
        venues = [v for v in venues if v.category == "golf"]
    elif any(word in text for word in ("restaurant", "dining", "dinner", "lunch", "table", "food")):
        venues = [v for v in venues if v.category == "restaurant"]

    requested_city = plan.get("city", "").lower()
    city_matches = [v for v in venues if
                    (requested_city and (requested_city in v.city.lower() or requested_city in v.region.lower()))
                    or v.city.lower() in text or v.region.lower() in text]
    if city_matches:
        venues = city_matches

    if any(word in text for word in ("cheap", "cheapest", "budget", "affordable", "lowest price")):
        venues = sorted(venues, key=lambda v: (v.price_from, -float(v.rating)))
    elif any(word in text for word in ("best rated", "highest rated", "top rated")):
        venues = sorted(venues, key=lambda v: (-float(v.rating), v.price_from))

    if "compare" in text:
        return {"status": "info",
                "reply": "Here are the matching venues. You can open a venue or use Compare on the Explore page to build a side-by-side comparison.",
                "venues": [venue_dict(v) for v in venues[:8]]}
    if venues and any(word in text for word in ("show", "find", "search", "recommend", "suggest", "golf", "restaurant", "dining", "course", "venue", "places")):
        return {"status": "info",
                "reply": f"I found {len(venues)} matching venue(s). Choose one to view its live demo availability.",
                "venues": [venue_dict(v) for v in venues[:8]]}
    return {"status": "info",
            "reply": "I can find golf courses and restaurants, compare venues, check dates and available times, and place a demo booking. You can also select a venue and date below.",
            "venues": [venue_dict(v) for v in venues[:8]]}


@router.get("/demo-accounts")
def demo_accounts(db: Session = Depends(get_db)):
    seed_demo_data(db)
    accounts = db.query(DemoUser).order_by(DemoUser.role, DemoUser.username).all()
    venue_ids = {user.venue_id for user in accounts if user.venue_id}
    venue_names = {
        venue.id: venue.name
        for venue in db.query(DemoVenue).filter(DemoVenue.id.in_(venue_ids)).all()
    } if venue_ids else {}
    return {"password": "demo123", "accounts": [
        {"username": user.username, "role": user.role, "label": user.full_name,
         "venue_id": user.venue_id, "venue_name": venue_names.get(user.venue_id)}
        for user in accounts
    ]}

# ---------------------------------------------------------------------------
# Booking lifecycle and operations endpoints
# ---------------------------------------------------------------------------

class BookingStatusRequest(BaseModel):
    user_id: int
    status: str = Field(pattern="^(confirmed|cancelled)$")


def _require_user(db: Session, user_id: int, authorization: Optional[str] = None):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Your demo session is missing. Please sign in again.")
    token = authorization.split(" ", 1)[1].strip()
    session = db.query(DemoSession).filter(
        DemoSession.token == token,
        DemoSession.user_id == user_id,
        DemoSession.revoked_at.is_(None),
        DemoSession.expires_at > datetime.utcnow(),
    ).first()
    if not session:
        raise HTTPException(status_code=401, detail="Your demo session has expired. Please sign in again.")
    user = db.query(DemoUser).filter(DemoUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in again.")
    return user


@router.post("/logout")
def logout(authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        return {"success": True}
    token = authorization.split(" ", 1)[1].strip()
    session = db.query(DemoSession).filter(
        DemoSession.token == token, DemoSession.revoked_at.is_(None)
    ).first()
    if session:
        session.revoked_at = datetime.utcnow()
        db.commit()
    return {"success": True}


def _booking_for_user(db: Session, booking_id: int, user: DemoUser):
    booking = db.query(DemoBooking).filter(DemoBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found.")
    if user.role == "customer" and booking.user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only access your own bookings.")
    if user.role == "venue_manager" and booking.venue_id != user.venue_id:
        raise HTTPException(status_code=403, detail="This booking belongs to another venue.")
    return booking


@router.get("/owner/bookings")
def owner_bookings(user_id: int, status: Optional[str] = None,
                   venue_id: Optional[int] = None, authorization: Optional[str] = Header(default=None),
                   db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Platform owner access required.")
    query = db.query(DemoBooking)
    if status in ("confirmed", "cancelled"):
        query = query.filter(DemoBooking.status == status)
    if venue_id:
        query = query.filter(DemoBooking.venue_id == venue_id)
    return [booking_dict(b, db) for b in query.order_by(DemoBooking.booking_date.desc()).all()]


@router.get("/manager/bookings")
def manager_bookings(user_id: int, booking_date: Optional[date] = None,
                     status: Optional[str] = None, authorization: Optional[str] = Header(default=None),
                     db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "venue_manager" or not user.venue_id:
        raise HTTPException(status_code=403, detail="Venue manager access required.")
    query = db.query(DemoBooking).filter(DemoBooking.venue_id == user.venue_id)
    if booking_date:
        query = query.filter(DemoBooking.booking_date == booking_date)
    if status in ("confirmed", "cancelled"):
        query = query.filter(DemoBooking.status == status)
    return [booking_dict(b, db) for b in query.order_by(DemoBooking.booking_date, DemoBooking.slot).all()]


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, user_id: int, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "customer":
        raise HTTPException(status_code=403, detail="Only the customer who made the booking can cancel it.")
    booking = _booking_for_user(db, booking_id, user)
    if booking.status != "confirmed":
        raise HTTPException(status_code=409, detail="Only confirmed bookings can be cancelled.")
    if booking.booking_date < date.today():
        raise HTTPException(status_code=400, detail="Past bookings cannot be cancelled.")
    booking.status = "cancelled"
    db.commit()
    db.refresh(booking)
    return booking_dict(booking, db)


@router.patch("/bookings/{booking_id}/status")
def update_booking_status(booking_id: int, payload: BookingStatusRequest,
                          authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, payload.user_id, authorization)
    if user.role not in ("owner", "venue_manager"):
        raise HTTPException(status_code=403, detail="Venue staff access required.")
    booking = _booking_for_user(db, booking_id, user)
    if booking.booking_date < date.today() and payload.status == "confirmed":
        raise HTTPException(status_code=400, detail="Past bookings cannot be reconfirmed.")
    booking.status = payload.status
    db.commit()
    db.refresh(booking)
    return booking_dict(booking, db)


@router.get("/owner/analytics")
def owner_analytics(user_id: int, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Platform owner access required.")
    venues = db.query(DemoVenue).filter(DemoVenue.active.is_(True)).all()
    bookings = db.query(DemoBooking).all()
    confirmed = [b for b in bookings if b.status == "confirmed"]
    by_venue = []
    for venue in venues:
        venue_bookings = [b for b in confirmed if b.venue_id == venue.id]
        by_venue.append({
            "venue_id": venue.id, "venue_name": venue.name,
            "category": venue.category, "city": venue.city,
            "booking_count": len(venue_bookings),
            "revenue": sum(b.amount for b in venue_bookings),
        })
    return {
        "venue_count": len(venues),
        "booking_count": len(bookings),
        "confirmed_count": len(confirmed),
        "cancelled_count": sum(b.status == "cancelled" for b in bookings),
        "revenue": sum(b.amount for b in confirmed),
        "venues": by_venue,
    }


@router.get("/manager/analytics")
def manager_analytics(user_id: int, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "venue_manager" or not user.venue_id:
        raise HTTPException(status_code=403, detail="Venue manager access required.")
    bookings = db.query(DemoBooking).filter(DemoBooking.venue_id == user.venue_id).all()
    confirmed = [b for b in bookings if b.status == "confirmed"]
    return {
        "booking_count": len(bookings),
        "confirmed_count": len(confirmed),
        "cancelled_count": sum(b.status == "cancelled" for b in bookings),
        "revenue": sum(b.amount for b in confirmed),
        "upcoming_count": sum(b.booking_date >= date.today() and b.status == "confirmed" for b in bookings),
    }


# Manager-controlled daily availability. If no custom schedule exists for a date,
# the platform falls back to the venue category's default demo time slots.
class DemoVenueSchedule(Base):
    __tablename__ = "demo_venue_schedules"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), nullable=False, index=True)
    schedule_date = Column(Date, nullable=False, index=True)
    slot = Column(String(30), nullable=False)
    price = Column(Integer, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    __table_args__ = (UniqueConstraint("venue_id", "schedule_date", "slot",
                                       name="uq_demo_schedule_venue_date_slot"),)


class ScheduleSlotInput(BaseModel):
    time: str = Field(min_length=1, max_length=30)
    price: int = Field(ge=0, le=1000000)
    enabled: bool = True


class ScheduleUpdateRequest(BaseModel):
    user_id: int
    schedule_date: date
    slots: list[ScheduleSlotInput] = Field(min_length=1, max_length=30)


@router.get("/manager/schedule")
def get_manager_schedule(user_id: int, schedule_date: date, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    if user.role != "venue_manager" or not user.venue_id:
        raise HTTPException(status_code=403, detail="Venue manager access required.")
    venue = db.query(DemoVenue).filter(DemoVenue.id == user.venue_id).first()
    return {"venue": venue_dict(venue), "date": schedule_date.isoformat(),
            "slots": available_slots(venue, schedule_date, db)}


@router.put("/manager/schedule")
def update_manager_schedule(payload: ScheduleUpdateRequest, authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, payload.user_id, authorization)
    if user.role != "venue_manager" or not user.venue_id:
        raise HTTPException(status_code=403, detail="Venue manager access required.")
    if payload.schedule_date < date.today():
        raise HTTPException(status_code=400, detail="Past schedules cannot be changed.")
    existing = db.query(DemoVenueSchedule).filter(
        DemoVenueSchedule.venue_id == user.venue_id,
        DemoVenueSchedule.schedule_date == payload.schedule_date
    ).all()
    existing_by_slot = {item.slot: item for item in existing}
    requested = set()
    for item in payload.slots:
        if item.time in requested:
            raise HTTPException(status_code=400, detail="A time slot can only appear once.")
        requested.add(item.time)
        saved = existing_by_slot.get(item.time)
        if saved:
            saved.price = item.price
            saved.enabled = item.enabled
        else:
            db.add(DemoVenueSchedule(venue_id=user.venue_id,
                schedule_date=payload.schedule_date, slot=item.time,
                price=item.price, enabled=item.enabled))
    for item in existing:
        if item.slot not in requested:
            item.enabled = False
    db.commit()
    venue = db.query(DemoVenue).filter(DemoVenue.id == user.venue_id).first()
    return {"venue": venue_dict(venue), "date": payload.schedule_date.isoformat(),
            "slots": available_slots(venue, payload.schedule_date, db)}

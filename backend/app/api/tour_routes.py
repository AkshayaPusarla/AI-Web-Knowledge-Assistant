"""Tour discovery and booking APIs for the demo venue platform.

Tour data is synthetic and scoped to the venue manager who owns each venue.
"""
from datetime import date, datetime
from secrets import token_hex
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Session

from app.database.database import Base, get_db
from app.api.booking_routes import DemoUser, DemoVenue, _require_user, seed_demo_data

router = APIRouter(prefix="/booking", tags=["Demo tours"])


class DemoTour(Base):
    __tablename__ = "demo_booking_tours"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    description = Column(String(1200), nullable=False, default="")
    duration_minutes = Column(Integer, nullable=False, default=45)
    price = Column(Integer, nullable=False, default=0)
    capacity = Column(Integer, nullable=False, default=10)
    start_times = Column(String(300), nullable=False, default="10:00 AM, 02:00 PM")
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class DemoTourBooking(Base):
    __tablename__ = "demo_booking_tour_reservations"
    id = Column(Integer, primary_key=True, index=True)
    confirmation_code = Column(String(20), unique=True, nullable=False, index=True)
    tour_id = Column(Integer, ForeignKey("demo_booking_tours.id"), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("demo_booking_users.id"), nullable=False, index=True)
    visit_date = Column(Date, nullable=False, index=True)
    start_time = Column(String(30), nullable=False)
    guests = Column(Integer, nullable=False, default=1)
    amount = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="confirmed")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class TourInput(BaseModel):
    user_id: int
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=1200)
    duration_minutes: int = Field(default=45, ge=10, le=480)
    price: int = Field(default=0, ge=0, le=1000000)
    capacity: int = Field(default=10, ge=1, le=500)
    start_times: list[str] = Field(default_factory=lambda: ["10:00 AM", "02:00 PM"], min_length=1, max_length=12)


class TourBookingInput(BaseModel):
    user_id: int
    visit_date: date
    start_time: str = Field(min_length=1, max_length=30)
    guests: int = Field(default=1, ge=1, le=50)


def _tour_dict(tour, db):
    venue = db.query(DemoVenue).filter(DemoVenue.id == tour.venue_id).first()
    return {
        "id": tour.id, "venue_id": tour.venue_id,
        "venue_name": venue.name if venue else "Venue",
        "venue_city": venue.city if venue else "",
        "category": venue.category if venue else "",
        "title": tour.title, "description": tour.description,
        "duration_minutes": tour.duration_minutes, "price": tour.price,
        "capacity": tour.capacity,
        "start_times": [item.strip() for item in (tour.start_times or "").split(",") if item.strip()],
        "active": tour.active,
    }


def _tour_booking_dict(item, db):
    tour = db.query(DemoTour).filter(DemoTour.id == item.tour_id).first()
    venue = db.query(DemoVenue).filter(DemoVenue.id == item.venue_id).first()
    customer = db.query(DemoUser).filter(DemoUser.id == item.user_id).first()
    return {
        "id": item.id, "confirmation_code": item.confirmation_code,
        "tour_id": item.tour_id, "tour_title": tour.title if tour else "Tour",
        "venue_id": item.venue_id, "venue_name": venue.name if venue else "Venue",
        "user_id": item.user_id, "customer": customer.full_name if customer else "Customer",
        "customer_email": customer.email if customer else "",
        "visit_date": item.visit_date.isoformat(), "start_time": item.start_time,
        "guests": item.guests, "amount": item.amount, "status": item.status,
        "created_at": item.created_at.isoformat(),
    }


def _manager(db, user_id, authorization):
    user = _require_user(db, user_id, authorization)
    if user.role != "venue_manager" or not user.venue_id:
        raise HTTPException(status_code=403, detail="Venue manager access required.")
    return user


def _seed_tours(db):
    seed_demo_data(db)
    existing = {row.venue_id for row in db.query(DemoTour).all() if row.active}
    for venue in db.query(DemoVenue).filter(DemoVenue.active.is_(True)).all():
        if venue.id in existing:
            continue
        golf = venue.category == "golf"
        db.add(DemoTour(
            venue_id=venue.id,
            title="Guided golf course tour" if golf else "Venue & dining experience tour",
            description=("Explore the course, practice areas and clubhouse with a venue guide."
                         if golf else "Discover the dining spaces, menu story and hospitality experience."),
            duration_minutes=60 if golf else 40,
            price=500 if golf else 300,
            capacity=12,
            start_times="10:00 AM, 12:00 PM, 02:00 PM, 04:00 PM",
        ))
    db.commit()


@router.get("/tours")
def list_tours(venue_id: Optional[int] = None, db: Session = Depends(get_db)):
    _seed_tours(db)
    query = db.query(DemoTour).filter(DemoTour.active.is_(True))
    if venue_id:
        query = query.filter(DemoTour.venue_id == venue_id)
    return [_tour_dict(item, db) for item in query.order_by(DemoTour.venue_id, DemoTour.title).all()]


@router.get("/tours/{tour_id}/availability")
def tour_availability(tour_id: int, visit_date: date, db: Session = Depends(get_db)):
    if visit_date < date.today():
        raise HTTPException(status_code=400, detail="Choose today or a future date.")
    tour = db.query(DemoTour).filter(DemoTour.id == tour_id, DemoTour.active.is_(True)).first()
    if not tour:
        raise HTTPException(status_code=404, detail="Tour not found.")
    result = []
    for start_time in [x.strip() for x in tour.start_times.split(",") if x.strip()]:
        reservations = db.query(DemoTourBooking).filter(
            DemoTourBooking.tour_id == tour.id,
            DemoTourBooking.visit_date == visit_date,
            DemoTourBooking.start_time == start_time,
            DemoTourBooking.status == "confirmed",
        ).all()
        reserved = sum(row.guests for row in reservations)
        remaining = max(0, tour.capacity - reserved)
        result.append({"time": start_time, "remaining_capacity": remaining, "available": remaining > 0})
    return {"tour": _tour_dict(tour, db), "date": visit_date.isoformat(), "slots": result}


@router.post("/tours/{tour_id}/bookings")
def book_tour(tour_id: int, payload: TourBookingInput,
              authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, payload.user_id, authorization)
    if user.role != "customer":
        raise HTTPException(status_code=403, detail="Only customer accounts can book tours.")
    if payload.visit_date < date.today():
        raise HTTPException(status_code=400, detail="Choose today or a future date.")
    tour = db.query(DemoTour).filter(DemoTour.id == tour_id, DemoTour.active.is_(True)).first()
    if not tour:
        raise HTTPException(status_code=404, detail="Tour not found.")
    if payload.start_time not in [x.strip() for x in tour.start_times.split(",") if x.strip()]:
        raise HTTPException(status_code=400, detail="Choose one of the listed tour times.")
    used = sum(row.guests for row in db.query(DemoTourBooking).filter(
        DemoTourBooking.tour_id == tour.id, DemoTourBooking.visit_date == payload.visit_date,
        DemoTourBooking.start_time == payload.start_time, DemoTourBooking.status == "confirmed"
    ).all())
    if used + payload.guests > tour.capacity:
        raise HTTPException(status_code=409, detail="Not enough places remain for this tour time.")
    item = DemoTourBooking(
        confirmation_code="TR-" + token_hex(3).upper(), tour_id=tour.id,
        venue_id=tour.venue_id, user_id=user.id, visit_date=payload.visit_date,
        start_time=payload.start_time, guests=payload.guests,
        amount=tour.price * payload.guests,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _tour_booking_dict(item, db)


@router.get("/tour-bookings")
def list_tour_bookings(user_id: int, authorization: Optional[str] = Header(default=None),
                       db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    query = db.query(DemoTourBooking)
    if user.role == "customer":
        query = query.filter(DemoTourBooking.user_id == user.id)
    elif user.role == "venue_manager":
        query = query.filter(DemoTourBooking.venue_id == user.venue_id)
    return [_tour_booking_dict(item, db) for item in query.order_by(DemoTourBooking.created_at.desc()).all()]


@router.post("/tour-bookings/{booking_id}/cancel")
def cancel_tour_booking(booking_id: int, user_id: int,
                        authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _require_user(db, user_id, authorization)
    item = db.query(DemoTourBooking).filter(DemoTourBooking.id == booking_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Tour reservation not found.")
    if user.role != "customer" or item.user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only cancel your own tour reservations.")
    if item.status != "confirmed" or item.visit_date < date.today():
        raise HTTPException(status_code=409, detail="This tour reservation can no longer be cancelled.")
    item.status = "cancelled"
    db.commit()
    db.refresh(item)
    return _tour_booking_dict(item, db)


@router.get("/manager/tours")
def manager_tours(user_id: int, authorization: Optional[str] = Header(default=None),
                  db: Session = Depends(get_db)):
    user = _manager(db, user_id, authorization)
    _seed_tours(db)
    return [_tour_dict(item, db) for item in db.query(DemoTour).filter(
        DemoTour.venue_id == user.venue_id,
        DemoTour.active.is_(True),
    ).order_by(DemoTour.created_at.desc()).all()]


@router.post("/manager/tours")
def create_manager_tour(payload: TourInput, authorization: Optional[str] = Header(default=None),
                         db: Session = Depends(get_db)):
    user = _manager(db, payload.user_id, authorization)
    tour = DemoTour(
        venue_id=user.venue_id, title=payload.title.strip(), description=payload.description.strip(),
        duration_minutes=payload.duration_minutes, price=payload.price, capacity=payload.capacity,
        start_times=", ".join(dict.fromkeys(x.strip() for x in payload.start_times if x.strip())),
    )
    if not tour.start_times:
        raise HTTPException(status_code=400, detail="Add at least one tour time.")
    db.add(tour)
    db.commit()
    db.refresh(tour)
    return _tour_dict(tour, db)


@router.put("/manager/tours/{tour_id}")
def update_manager_tour(tour_id: int, payload: TourInput,
                        authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _manager(db, payload.user_id, authorization)
    tour = db.query(DemoTour).filter(DemoTour.id == tour_id, DemoTour.venue_id == user.venue_id).first()
    if not tour:
        raise HTTPException(status_code=404, detail="Tour not found for your venue.")
    times = ", ".join(dict.fromkeys(x.strip() for x in payload.start_times if x.strip()))
    if not times:
        raise HTTPException(status_code=400, detail="Add at least one tour time.")
    tour.title, tour.description = payload.title.strip(), payload.description.strip()
    tour.duration_minutes, tour.price, tour.capacity = payload.duration_minutes, payload.price, payload.capacity
    tour.start_times = times
    db.commit()
    db.refresh(tour)
    return _tour_dict(tour, db)


@router.delete("/manager/tours/{tour_id}")
def deactivate_manager_tour(tour_id: int, user_id: int,
                            authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    user = _manager(db, user_id, authorization)
    tour = db.query(DemoTour).filter(DemoTour.id == tour_id, DemoTour.venue_id == user.venue_id).first()
    if not tour:
        raise HTTPException(status_code=404, detail="Tour not found for your venue.")
    tour.active = False
    db.commit()
    return {"success": True}


@router.get("/manager/tour-bookings")
def manager_tour_bookings(user_id: int, authorization: Optional[str] = Header(default=None),
                          db: Session = Depends(get_db)):
    user = _manager(db, user_id, authorization)
    rows = db.query(DemoTourBooking).filter(
        DemoTourBooking.venue_id == user.venue_id
    ).order_by(DemoTourBooking.visit_date, DemoTourBooking.start_time).all()
    return [_tour_booking_dict(item, db) for item in rows]

"""Read-only service-to-service API for The Greeter (and any other trusted caller).

Security
  * Every call needs the header  X-Service-Key  matching INTEGRATION_API_KEY in backend/.env.
  * If INTEGRATION_API_KEY is not set, the whole router answers 503: it is off by default.
  * Nothing here writes. No bookings, no holds. The caller never sees this app's database, users or tokens.

Everything returned is DEMO DATA (see `notice`). Availability read here is "verified_structured": it comes from this
platform's own tee sheet at the moment of the call. Text scraped from a club's website is a different, weaker source and is
only offered through /web-knowledge, never as slots.
"""
import hmac
import json
import os
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.api import booking_routes as br
from app.database.database import get_db
from app.services import tee_sheet as ts

router = APIRouter(prefix="/integration/v1", tags=["Integration (service-to-service)"])
VERSION = "1.1"
MAX_CALENDAR_DAYS = 42      # six weeks: the most a month view shows


def require_service_key(x_service_key: Optional[str] = Header(default=None)):
    expected = os.getenv("INTEGRATION_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="The integration API is switched off: INTEGRATION_API_KEY is not set.")
    if not x_service_key or not hmac.compare_digest(x_service_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Missing or wrong service key.")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _venue(db: Session, venue_id: int):
    venue = db.query(br.DemoVenue).filter(br.DemoVenue.id == venue_id, br.DemoVenue.active.is_(True)).first()
    if venue is None:
        raise HTTPException(status_code=404, detail="Venue not found.")
    return venue


def _card(db: Session, venue) -> dict:
    profile = ts.profile_for(db, venue.id)
    base = {"course_id": venue.id, "slug": venue.slug, "course_name": venue.name, "category": venue.category, "city": venue.city, "region": venue.region,
            "rating": float(venue.rating), "demo": True}
    if profile:
        base.update({k: v for k, v in ts.profile_dict(profile).items() if k not in ("restrictions", "notice")})
    return base


@router.get("/health", dependencies=[Depends(require_service_key)])
def health(db: Session = Depends(get_db)):
    br.seed_demo_data(db)
    return {"status": "ok", "version": VERSION, "demo": True, "venues": db.query(br.DemoVenue).count(), "checked_at": _now(), "notice": ts.DEMO_NOTICE}


@router.get("/venues", dependencies=[Depends(require_service_key)])
def venues(category: Optional[str] = Query(default=None, pattern="^(golf|spa)$"), q: Optional[str] = Query(default=None, max_length=80),
           resort_ref: Optional[str] = Query(default=None, max_length=60), role: Optional[str] = Query(default=None, pattern="^(partner|alternate|spa)$"),
           db: Session = Depends(get_db)):
    br.seed_demo_data(db)
    query = db.query(br.DemoVenue).filter(br.DemoVenue.active.is_(True), br.DemoVenue.category.in_(("golf", "spa")))
    if category:
        query = query.filter(br.DemoVenue.category == category)
    out = []
    for venue in query.order_by(br.DemoVenue.name).all():
        card = _card(db, venue)
        if resort_ref and card.get("greeter_resort_ref") != resort_ref:
            continue
        if role and card.get("role") != role:
            continue
        if q and q.lower() not in (venue.name + " " + venue.city + " " + venue.region).lower():
            continue
        out.append(card)
    return out


@router.get("/venues/{venue_id}/restrictions", dependencies=[Depends(require_service_key)])
def restrictions(venue_id: int, db: Session = Depends(get_db)):
    venue = _venue(db, venue_id)
    profile = ts.profile_for(db, venue.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="This venue has no profile on the integration API.")
    return {"course_id": venue.id, "course_name": venue.name, **ts.profile_dict(profile), "checked_at": _now()}


@router.get("/venues/{venue_id}/availability", dependencies=[Depends(require_service_key)])
def availability(venue_id: int, day: date = Query(alias="date"), players: int = Query(default=1, ge=1, le=20), db: Session = Depends(get_db)):
    venue, profile = _with_sheet(db, venue_id, day)
    return _day(db, venue, profile, day, players)


@router.get("/venues/{venue_id}/calendar", dependencies=[Depends(require_service_key)])
def calendar(venue_id: int, start: date, days: int = Query(default=7, ge=1, le=MAX_CALENDAR_DAYS), db: Session = Depends(get_db)):
    """Many days in one call, each exactly as /availability returns it, for the smallest party the venue takes."""
    venue, profile = _with_sheet(db, venue_id, start)
    return {"course_id": venue.id, "course_name": venue.name, "start": start.isoformat(), "demo": True, "notice": ts.DEMO_NOTICE,
            "days": [_day(db, venue, profile, start + timedelta(days=n), profile.min_players) for n in range(days)]}


def _with_sheet(db: Session, venue_id: int, day: date):
    venue = _venue(db, venue_id)
    profile = ts.profile_for(db, venue.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="This venue has no tee sheet on the integration API.")
    if day < date.today():
        raise HTTPException(status_code=400, detail="That date is in the past.")
    return venue, profile


def _day(db: Session, venue, profile, day: date, players: int) -> dict:
    checked = _now()
    base = {"course_id": venue.id, "course_name": venue.name, "category": venue.category, "date": day.isoformat(), "players_requested": players,
            "currency": profile.currency, "timezone": profile.timezone, "booking_mode": profile.booking_mode, "source": "structured_booking_platform",
            "verification": "verified_structured", "checked_at": checked, "demo": True, "notice": ts.DEMO_NOTICE,
            "source_url": f"/booking/venues/{venue.id}/availability?booking_date={day.isoformat()}", "players_ok": True, "available_slots": []}
    if players < profile.min_players or players > profile.max_players:
        return {**base, "status": "players_outside_limits", "players_ok": False,
                "message": f"This {'venue takes' if venue.category == 'spa' else 'club takes'} {profile.min_players} to {profile.max_players} players per booking."}
    if profile.booking_mode == "walk_up" or not profile.open_time:
        return {**base, "status": "no_tee_sheet", "message": "This club does not take advance tee times; guests walk up on the day. There is nothing to check."}
    closed_until = (json.loads(profile.restrictions_json or "{}")).get("closed_until")
    if closed_until and day.isoformat() < closed_until:
        return {**base, "status": "closed", "message": f"The venue is closed until {closed_until}."}
    if day > date.today() + timedelta(days=ts.HORIZON_DAYS):
        return {**base, "status": "beyond_horizon", "message": f"The tee sheet opens {ts.HORIZON_DAYS} days ahead."}
    if str(day.weekday()) not in profile.open_days.split(","):
        return {**base, "status": "closed", "message": "The venue is closed on that weekday."}
    slots = []
    for s in br.available_slots(venue, day, db):
        fits = s.get("capacity", 99) >= players
        status = s.get("availability_status", "available" if s.get("available") else "unavailable")
        slots.append({"time": s.get("time24") or ts.parse_12h(s["time"].split(" · ")[0]) or s["time"], "label": s.get("label"), "players_available": s.get("players_available", s.get("capacity")),
                      "fits_party": fits, "price": s["price"], "currency": profile.currency, "availability_status": status if fits or status != "available" else "unavailable",
                      "reason": s.get("reason") if fits else f"Fits at most {s.get('capacity')} player(s)",
                      "source_url": base["source_url"], "last_checked_at": checked, "freshness_status": "fresh"})
    return {**base, "status": "ok", "available_slots": slots,
            "summary": {"open": sum(1 for s in slots if s["availability_status"] == "available" and s["fits_party"]), "total": len(slots)}}


@router.get("/venues/{venue_id}/web-knowledge", dependencies=[Depends(require_service_key)])
def web_knowledge(venue_id: int, db: Session = Depends(get_db)):
    """What this platform has scraped from the club's own website. CONTEXT ONLY: free text from a page, with the time it was read.
    It is never availability. A caller must not turn it into a slot, a price or a booking."""
    from app.models.website import Website
    from app.models.scraped_page import ScrapedPage
    venue = _venue(db, venue_id)
    site = db.query(Website).filter(Website.url.contains(f"/demo-golf/{venue.slug}/")).first()
    if site is None:
        return {"course_id": venue.id, "ingested": False, "source": "scraped_website", "message": "This club's website has not been ingested.", "demo": True}
    pages = db.query(ScrapedPage).filter(ScrapedPage.website_id == site.id).order_by(ScrapedPage.scraped_at.desc()).all()
    newest = max((p.scraped_at for p in pages if p.scraped_at), default=None)
    age_hours = None
    if newest is not None:
        stamp = newest if newest.tzinfo else newest.replace(tzinfo=timezone.utc)
        age_hours = round((datetime.now(timezone.utc) - stamp).total_seconds() / 3600, 1)
    tee_page = next((p for p in pages if "tee-times" in (p.page_url or "")), None)
    return {"course_id": venue.id, "ingested": True, "source": "scraped_website", "verification": "scraped_unverified", "website_id": site.id, "url": site.url,
            "pages": len(pages), "last_scraped_at": newest.isoformat() if newest else None, "age_hours": age_hours,
            "freshness_status": "stale" if age_hours is None or age_hours > 2 else "recent",
            "tee_times_page": {"url": tee_page.page_url, "title": tee_page.title, "excerpt": (tee_page.content or "")[:600]} if tee_page else None,
            "warning": "Scraped text. Not a live tee sheet. Do not present it as availability.", "demo": True}

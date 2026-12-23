"""Demo tee sheets and venue profiles for the clubs that The Greeter works with.

EVERYTHING HERE IS SYNTHETIC DEMO DATA. No club, price, tee time or booking in this module is real.

What it adds to the booking platform:
  * DemoVenueProfile - per-venue facts (holes, par, currency, hours, player limits, restrictions, how the
    club takes bookings) and, for the clubs The Greeter knows, which Greeter resort and club the venue is.
  * DemoTeeSlot - one row per venue, day and time, with its own price, capacity and state.
  * ensure_slots() - makes a day's slots the first time that day is asked for. The result is deterministic
    (same venue + same day = same slots) so every run of the demo looks the same.
"""
import json
import random
from datetime import date, datetime, timedelta

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, inspect
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.database.database import Base

HORIZON_DAYS = 120
DEMO_NOTICE = "Demo data: not a real club, price, tee time or booking."


class DemoVenueProfile(Base):
    __tablename__ = "demo_venue_profiles"
    id = Column(Integer, primary_key=True)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), unique=True, nullable=False, index=True)
    partner_name = Column(String(180), nullable=True, index=True)        # exact club name as The Greeter spells it
    greeter_resort_ref = Column(String(60), nullable=True, index=True)   # e.g. DEMO-GTR-RES-001
    role = Column(String(20), nullable=False, default="partner")         # partner | alternate | spa
    distance_km = Column(Integer, nullable=True)                         # from the Greeter resort, illustrative
    transport_note = Column(String(200), nullable=True)
    currency = Column(String(3), nullable=False, default="USD")
    timezone = Column(String(60), nullable=False, default="UTC")
    open_time = Column(String(5), nullable=True)                         # HH:MM, null = no tee sheet
    close_time = Column(String(5), nullable=True)
    open_days = Column(String(80), nullable=False, default="0,1,2,3,4,5,6")   # 0 = Monday
    step_minutes = Column(Integer, nullable=False, default=30)
    min_players = Column(Integer, nullable=False, default=1)
    max_players = Column(Integer, nullable=False, default=4)
    booking_mode = Column(String(20), nullable=False, default="online")  # online | phone | ballot | walk_up | members
    restrictions_json = Column(Text, nullable=False, default="{}")
    demo = Column(Boolean, nullable=False, default=True)


class DemoTeeSlot(Base):
    __tablename__ = "demo_tee_slots"
    id = Column(Integer, primary_key=True)
    venue_id = Column(Integer, ForeignKey("demo_booking_venues.id"), nullable=False, index=True)
    slot_date = Column(Date, nullable=False, index=True)
    slot_time = Column(String(5), nullable=False)                        # HH:MM, 24-hour
    label = Column(String(80), nullable=True)                            # treatment name for spa slots
    price = Column(Integer, nullable=False)
    capacity = Column(Integer, nullable=False, default=4)
    state = Column(String(12), nullable=False, default="open")           # open | reserved | blocked
    note = Column(String(160), nullable=True)
    # The first rule never stopped a doubled golf time: golf has no label, and SQLite treats two empty labels as different. The index does.
    __table_args__ = (UniqueConstraint("venue_id", "slot_date", "slot_time", "label", name="uq_demo_tee_slot"),
                      Index("uq_demo_tee_slot_time", "venue_id", "slot_date", "slot_time", unique=True))


# (slug, name, resort_ref, role, city, region, currency, tz, open, close, days, step, min, max, mode, base price,
#  holes, par, distance_km, transport, rating, restrictions)
def _r(**kw):
    return kw


GOLF = [
    _r(slug="coastal-dunes", name="Coastal Dunes Golf Club", ref="DEMO-GTR-RES-001", role="partner", city="Palm Bay", region="California",
       cur="USD", tz="America/Los_Angeles", open="06:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="phone", price=165,
       holes=18, par=72, km=3, transport="Resort shuttle every 30 minutes", rating=4.7,
       rules={"dress_code": "Collared shirts; soft spikes only", "cart_policy": "Carts included on weekdays; walking after 3 pm", "cancellation": "Free until 24 hours before; 50% inside 24 hours", "advance_days": 30}),
    _r(slug="silver-ridge", name="Silver Ridge Golf Links", ref="DEMO-GTR-RES-002", role="partner", city="Silver Ridge", region="Colorado",
       cur="USD", tz="America/Denver", open="06:30", close="17:30", days="0123456", step=10, mn=1, mx=4, mode="phone", price=135,
       holes=18, par=71, km=6, transport="Taxi 10 minutes", rating=4.5,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts mandatory before 10 am (altitude and pace of play)", "cancellation": "Free until 48 hours before", "advance_days": 21}),
    _r(slug="azure-coast", name="Azure Coast Golf & Country Club", ref="DEMO-GTR-RES-003", role="partner", city="Azure Coast", region="Florida",
       cur="USD", tz="America/New_York", open="06:00", close="19:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=185,
       holes=18, par=72, km=2, transport="Walkable from the hotel", rating=4.6,
       rules={"dress_code": "Collared shirts; no denim", "cart_policy": "Cart fee included", "cancellation": "Free until 24 hours before", "advance_days": 60, "summer_note": "Afternoon thunderstorms are common June to September"}),
    _r(slug="cedar-valley", name="Cedar Valley Golf Course", ref="DEMO-GTR-RES-004", role="partner", city="Cedar Valley", region="Texas",
       cur="USD", tz="America/Chicago", open="07:00", close="17:00", days="123456", step=12, mn=2, mx=4, mode="request", price=95,
       holes=18, par=70, km=4, transport="Lodge courtesy car", rating=4.3,
       rules={"dress_code": "Relaxed; no tank tops", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 14, "closed": "Closed on Mondays for maintenance"}),
    _r(slug="coral-sands", name="Coral Sands Golf Club", ref="DEMO-GTR-RES-005", role="partner", city="Coral Sands", region="Hawaii",
       cur="USD", tz="Pacific/Honolulu", open="06:00", close="18:30", days="0123456", step=10, mn=1, mx=4, mode="online", price=210,
       holes=18, par=72, km=5, transport="Shuttle on request", rating=4.8,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Free until 72 hours before", "advance_days": 90, "wind_note": "Trade winds usually build after 11 am"}),
    _r(slug="highland-pines", name="Highland Pines Golf Society", ref="DEMO-GTR-RES-006", role="partner", city="Highland Pines", region="Scotland",
       cur="GBP", tz="Europe/London", open="07:00", close="17:00", days="012345", step=10, mn=2, mx=4, mode="members", price=95,
       holes=18, par=70, km=1, transport="On the estate", rating=4.6,
       rules={"dress_code": "Jacket not required; tailored shorts permitted", "cart_policy": "Trolleys only; no buggies", "cancellation": "Free until 7 days before", "advance_days": 28, "access": "Hotel guests book through the member services desk; members have priority before 10 am"}),
    _r(slug="desert-bloom", name="Desert Bloom Championship Course", ref="DEMO-GTR-RES-007", role="partner", city="Desert Bloom", region="Dubai",
       cur="AED", tz="Asia/Dubai", open="05:30", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="ballot", price=520,
       holes=18, par=72, km=8, transport="Resort car on request", rating=4.7,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Ballot entries can be withdrawn until the draw", "advance_days": 14, "ballot": "Prime times are allocated by ballot; the draw closes 2 days before play"}),
    _r(slug="maple-shore", name="Maple Shore Public Golf", ref="DEMO-GTR-RES-008", role="partner", city="Maple Shore", region="Ontario",
       cur="CAD", tz="America/Toronto", open=None, close=None, days="0123456", step=10, mn=1, mx=4, mode="walk_up", price=70,
       holes=9, par=35, km=2, transport="10-minute walk", rating=4.1,
       rules={"dress_code": "Casual", "cart_policy": "Pull carts for hire", "cancellation": "Not applicable: no advance booking", "advance_days": 0, "walk_up": "First come, first served; quietest before 9:00. No tee times can be reserved."}),
    _r(slug="willow-creek", name="Willow Creek Golf Club", ref="DEMO-GTR-RES-009", role="partner", city="Willow Creek", region="New South Wales",
       cur="AUD", tz="Australia/Sydney", open="06:30", close="17:00", days="0123456", step=10, mn=1, mx=4, mode="phone", price=110,
       holes=18, par=72, km=7, transport="Taxi 15 minutes", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    # alternates: real choices for a guest who does not want the resort's own club (not Greeter partners)
    _r(slug="pelican-point", name="Pelican Point Golf Links", ref="DEMO-GTR-RES-001", role="alternate", city="Pelican Point", region="California",
       cur="USD", tz="America/Los_Angeles", open="06:30", close="17:30", days="0123456", step=10, mn=1, mx=4, mode="online", price=145,
       holes=18, par=71, km=12, transport="Taxi 20 minutes", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Cart fee extra", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="harbor-ridge", name="Harbor Ridge Golf Club", ref="DEMO-GTR-RES-001", role="alternate", city="Harbor Ridge", region="California",
       cur="USD", tz="America/Los_Angeles", open="07:00", close="18:00", days="123456", step=10, mn=2, mx=4, mode="online", price=225,
       holes=18, par=72, km=27, transport="Car needed, 35 minutes", rating=4.9,
       rules={"dress_code": "Collared shirts; no denim", "cart_policy": "Carts included", "cancellation": "Free until 72 hours before", "advance_days": 45, "closed": "Closed on Mondays"}),
    _r(slug="rimrock-canyon", name="Rimrock Canyon Golf Club", ref="DEMO-GTR-RES-002", role="alternate", city="Rimrock", region="Colorado",
       cur="USD", tz="America/Denver", open="06:30", close="17:00", days="0123456", step=15, mn=1, mx=4, mode="online", price=120,
       holes=18, par=70, km=18, transport="Car, 25 minutes", rating=4.3,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts included", "cancellation": "Free until 24 hours before", "advance_days": 21}),
    _r(slug="bayfront-national", name="Bayfront National Golf Club", ref="DEMO-GTR-RES-003", role="alternate", city="Bayfront", region="Florida",
       cur="USD", tz="America/New_York", open="06:30", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=150,
       holes=18, par=72, km=9, transport="Taxi 15 minutes", rating=4.5,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="lava-point", name="Lava Point Golf Club", ref="DEMO-GTR-RES-005", role="alternate", city="Lava Point", region="Hawaii",
       cur="USD", tz="Pacific/Honolulu", open="06:30", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=175,
       holes=18, par=72, km=14, transport="Car, 20 minutes", rating=4.6,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Free until 48 hours before", "advance_days": 60}),
]

SPA = [
    _r(slug="palm-bay-spa", name="Palm Bay Spa & Wellness", ref="DEMO-GTR-RES-001", city="Palm Bay", region="California", cur="USD", tz="America/Los_Angeles",
       open="09:00", close="18:00", km=0, transport="On site at the resort", mode="phone", rating=4.7,
       rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+) for treatments", "arrive": "Arrive 15 minutes early"}),
    _r(slug="silver-ridge-spa", name="Silver Ridge Mountain Spa", ref="DEMO-GTR-RES-002", city="Silver Ridge", region="Colorado", cur="USD", tz="America/Denver",
       open="10:00", close="19:00", km=0, transport="On site at the resort", mode="phone", rating=4.5,
       rules={"cancellation": "Free until 24 hours before", "age": "Teens 16+ with a guardian", "arrive": "Arrive 15 minutes early"}),
    _r(slug="azure-coast-spa", name="Azure Coast Marina Spa", ref="DEMO-GTR-RES-003", city="Azure Coast", region="Florida", cur="USD", tz="America/New_York",
       open="09:00", close="20:00", km=1, transport="Two-minute walk", mode="online", rating=4.6,
       rules={"cancellation": "Free until 12 hours before", "age": "Adults only (18+)", "arrive": "Arrive 20 minutes early"}),
    _r(slug="coral-sands-spa", name="Coral Sands Lagoon Spa", ref="DEMO-GTR-RES-005", city="Coral Sands", region="Hawaii", cur="USD", tz="Pacific/Honolulu",
       open="08:00", close="19:00", km=0, transport="On site at the resort", mode="online", rating=4.9,
       rules={"cancellation": "Free until 48 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
]
# Fictional demo clubs for the Greeter's Hampton Inn Staunton (partner desk) and Lakeside Resort (online availability) routes.
GOLF += [
    _r(slug="staunton-golf", name="Staunton Golf Club", ref="RESEARCH-HAMPTON-INN-STAUNTON", role="partner", city="Staunton", region="Virginia",
       cur="USD", tz="America/New_York", open="07:00", close="17:00", days="0123456", step=10, mn=1, mx=4, mode="phone", price=110,
       holes=18, par=72, km=4, transport="Hotel shuttle on request", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="lakeside-golf", name="Lakeside Golf Club", ref="DEMO-GTR-RES-010", role="partner", city="Lakeside", region="Illinois",
       cur="USD", tz="America/Chicago", open="06:30", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=125,
       holes=18, par=72, km=2, transport="Walkable from the resort", rating=4.5,
       rules={"dress_code": "Collared shirts", "cart_policy": "Cart fee included", "cancellation": "Free until 24 hours before", "advance_days": 45}),
]
# The handbook's fixture resorts (FX-*): the same clubs The Greeter's test world uses, so the integration works on that world too.
GOLF += [
    _r(slug="harbor-pines", name="Harbor Pines Golf Desk", ref="FX-HARBOR-PINES", role="partner", city="Harbor Pines", region="Maine",
       cur="USD", tz="America/New_York", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="request", price=150,
       holes=18, par=72, km=1, transport="On the resort grounds", rating=4.5,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="mesa-verde", name="Mesa Verde Pro Shop", ref="FX-MESA-VERDE", role="partner", city="Mesa Verde", region="Colorado",
       cur="USD", tz="America/Denver", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="phone", price=125,
       holes=18, par=71, km=2, transport="Lodge shuttle", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts mandatory before 10 am", "cancellation": "Free until 24 hours before", "advance_days": 21,
              "handicap": "A handicap of 28 or under is required to play"}),
    _r(slug="laurel-bay-links", name="Laurel Bay Links", ref="FX-LAUREL-BAY", role="partner", city="Laurel Bay", region="California",
       cur="USD", tz="America/Los_Angeles", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=170,
       holes=18, par=72, km=1, transport="Walkable", rating=4.6,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Free until 24 hours before", "advance_days": 45, "family": "Junior tees available"}),
    _r(slug="club-de-golf-miramar", name="Club de Golf Miramar", ref="FX-CASA-MIRAMAR", role="partner", city="Miramar", region="Andalusia",
       cur="EUR", tz="Europe/Madrid", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="request", price=110,
       holes=18, par=72, km=3, transport="Hotel minibus", rating=4.5,
       rules={"dress_code": "Collared shirts", "cart_policy": "Buggies for hire", "cancellation": "Free until 48 hours before", "advance_days": 30, "languages": "Spanish and English"}),
    _r(slug="the-old-links", name="The Old Links", ref="FX-ST-RULES", role="partner", city="St Andrews", region="Scotland",
       cur="GBP", tz="Europe/London", open="07:00", close="18:00", days="0123456", step=10, mn=2, mx=4, mode="ballot", price=160,
       holes=18, par=72, km=1, transport="Five-minute walk", rating=4.9,
       rules={"dress_code": "Jacket and tie in the clubhouse", "cart_policy": "Walking only", "cancellation": "Ballot entries can be withdrawn until the draw", "advance_days": 14,
              "ballot": "Play is allocated by ballot; the draw closes 2 days before play"}),
    _r(slug="willow-bend-public", name="Willow Bend Public Course", ref="FX-WILLOW-BEND", role="partner", city="Willow Bend", region="New York",
       cur="USD", tz="America/New_York", open=None, close=None, days="0123456", step=10, mn=1, mx=4, mode="walk_up", price=55,
       holes=18, par=70, km=1, transport="Across the road", rating=4.0,
       rules={"dress_code": "Casual", "cart_policy": "Carts for hire", "cancellation": "Not applicable: no advance booking", "advance_days": 0, "walk_up": "First come, first served; quietest before 9:00. No tee times can be reserved."}),
    _r(slug="club-estancia", name="Club Estancia", ref="FX-ESTANCIA", role="partner", city="Mendoza", region="Mendoza",
       cur="USD", tz="America/Argentina/Buenos_Aires", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="members", price=90,
       holes=18, par=72, km=2, transport="Hotel car", rating=4.5,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts included", "cancellation": "Free until 48 hours before", "advance_days": 30,
              "access": "Hotel guests book through the hotel's golf desk; the club is members-only otherwise"}),
    _r(slug="thunder-mesa-golf", name="Thunder Mesa Golf", ref="FX-THUNDER-MESA", role="partner", city="Thunder Mesa", region="Arizona",
       cur="USD", tz="America/Phoenix", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="request", price=140,
       holes=18, par=72, km=2, transport="Resort shuttle", rating=4.3,
       rules={"dress_code": "Collared shirts", "cart_policy": "Carts included", "cancellation": "Free until 24 hours before", "advance_days": 30,
              "closed_until": "2027-07-01", "closed": "The course is closed for re-seeding until 1 July 2027"}),
    # alternates near two fixture resorts
    _r(slug="pine-hollow", name="Pine Hollow Golf Club", ref="FX-HARBOR-PINES", role="alternate", city="Pine Hollow", region="Maine",
       cur="USD", tz="America/New_York", open="07:00", close="17:30", days="0123456", step=10, mn=1, mx=4, mode="online", price=130,
       holes=18, par=71, km=14, transport="Taxi 20 minutes", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Cart fee extra", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="canyon-wells", name="Canyon Wells Golf Club", ref="FX-MESA-VERDE", role="alternate", city="Canyon Wells", region="Colorado",
       cur="USD", tz="America/Denver", open="07:00", close="17:30", days="0123456", step=10, mn=1, mx=4, mode="online", price=115,
       holes=18, par=70, km=19, transport="Car, 25 minutes", rating=4.2,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts included", "cancellation": "Free until 24 hours before", "advance_days": 21}),
]
SPA += [
    _r(slug="harbor-pines-spa", name="Harbor Pines Spa", ref="FX-HARBOR-PINES", city="Harbor Pines", region="Maine", cur="USD", tz="America/New_York", open="09:00", close="18:00", km=0,
       transport="On site", mode="phone", rating=4.5, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="mesa-verde-spa", name="Mesa Verde Wellness Room", ref="FX-MESA-VERDE", city="Mesa Verde", region="Colorado", cur="USD", tz="America/Denver", open="10:00", close="18:00", km=0,
       transport="On site", mode="request", rating=4.3, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 10 minutes early"}),
    _r(slug="laurel-bay-spa", name="Laurel Bay Spa", ref="FX-LAUREL-BAY", city="Laurel Bay", region="California", cur="USD", tz="America/Los_Angeles", open="09:00", close="19:00", km=0,
       transport="On site", mode="request", rating=4.7, rules={"cancellation": "Free until 24 hours before", "age": "Family resort: treatments for ages 16+; one adults-only treatment", "arrive": "Arrive 15 minutes early"}),
    _r(slug="casa-miramar-spa", name="Spa Casa Miramar", ref="FX-CASA-MIRAMAR", city="Miramar", region="Andalusia", cur="EUR", tz="Europe/Madrid", open="10:00", close="19:00", km=0,
       transport="On site", mode="phone", rating=4.6, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early", "languages": "Spanish and English"}),
    _r(slug="st-rules-spa", name="St Rule's House Spa", ref="FX-ST-RULES", city="St Andrews", region="Scotland", cur="GBP", tz="Europe/London", open="10:00", close="18:00", km=0,
       transport="On site", mode="phone", rating=4.6, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="estancia-spa", name="Spa Estancia del Rio", ref="FX-ESTANCIA", city="Mendoza", region="Mendoza", cur="USD", tz="America/Argentina/Buenos_Aires", open="10:00", close="19:00", km=0,
       transport="On site", mode="request", rating=4.5, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="thunder-mesa-spa", name="Thunder Mesa Spa", ref="FX-THUNDER-MESA", city="Thunder Mesa", region="Arizona", cur="USD", tz="America/Phoenix", open="09:00", close="18:00", km=0,
       transport="On site", mode="request", rating=4.4, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
]
# A second club near every resort that had only its own, so a guest who does not want the first one always has a choice.
GOLF += [
    _r(slug="prairie-oaks", name="Prairie Oaks Golf Club", ref="DEMO-GTR-RES-004", role="alternate", city="Prairie Oaks", region="Texas",
       cur="USD", tz="America/Chicago", open="06:30", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=105,
       holes=18, par=72, km=13, transport="Car, 15 minutes", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="glen-morar", name="Glen Morar Golf Club", ref="DEMO-GTR-RES-006", role="alternate", city="Glen Morar", region="Scotland",
       cur="GBP", tz="Europe/London", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=85,
       holes=18, par=72, km=11, transport="Taxi 15 minutes", rating=4.4,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="palm-oasis", name="Palm Oasis Golf Club", ref="DEMO-GTR-RES-007", role="alternate", city="Palm Oasis", region="Dubai",
       cur="AED", tz="Asia/Dubai", open="06:00", close="18:30", days="0123456", step=10, mn=1, mx=4, mode="online", price=440,
       holes=18, par=72, km=15, transport="Resort car, 20 minutes", rating=4.5,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="birch-harbour", name="Birch Harbour Golf Club", ref="DEMO-GTR-RES-008", role="alternate", city="Birch Harbour", region="Ontario",
       cur="CAD", tz="America/Toronto", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=95,
       holes=18, par=72, km=8, transport="Taxi 10 minutes", rating=4.3,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="banksia-ridge", name="Banksia Ridge Golf Club", ref="DEMO-GTR-RES-009", role="alternate", city="Banksia Ridge", region="New South Wales",
       cur="AUD", tz="Australia/Sydney", open="06:30", close="17:30", days="0123456", step=10, mn=1, mx=4, mode="online", price=125,
       holes=18, par=72, km=16, transport="Car, 20 minutes", rating=4.5,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="cherry-hollow", name="Cherry Hollow Golf Club", ref="DEMO-GTR-RES-010", role="alternate", city="Cherry Hollow", region="Illinois",
       cur="USD", tz="America/Chicago", open="06:30", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=110,
       holes=18, par=72, km=10, transport="Taxi 15 minutes", rating=4.3,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
    _r(slug="blue-ridge-valley", name="Blue Ridge Valley Golf Club", ref="RESEARCH-HAMPTON-INN-STAUNTON", role="alternate", city="Blue Ridge Valley", region="Virginia",
       cur="USD", tz="America/New_York", open="07:00", close="18:00", days="0123456", step=10, mn=1, mx=4, mode="online", price=120,
       holes=18, par=72, km=17, transport="Car, 20 minutes", rating=4.5,
       rules={"dress_code": "Golf attire", "cart_policy": "Carts optional", "cancellation": "Free until 24 hours before", "advance_days": 30}),
]
# A spa for every resort that had none.
SPA += [
    _r(slug="cedar-valley-spa", name="Cedar Valley Lodge Spa", ref="DEMO-GTR-RES-004", city="Cedar Valley", region="Texas", cur="USD", tz="America/Chicago", open="09:00", close="18:00", km=0,
       transport="On site", mode="phone", rating=4.4, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="highland-pines-spa", name="Highland Pines Estate Spa", ref="DEMO-GTR-RES-006", city="Highland Pines", region="Scotland", cur="GBP", tz="Europe/London", open="10:00", close="19:00", km=0,
       transport="On site", mode="phone", rating=4.6, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="desert-bloom-spa", name="Desert Bloom Oasis Spa", ref="DEMO-GTR-RES-007", city="Desert Bloom", region="Dubai", cur="AED", tz="Asia/Dubai", open="09:00", close="20:00", km=0,
       transport="On site", mode="phone", rating=4.8, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="maple-shore-spa", name="Maple Shore Lakeside Spa", ref="DEMO-GTR-RES-008", city="Maple Shore", region="Ontario", cur="CAD", tz="America/Toronto", open="10:00", close="18:00", km=0,
       transport="On site", mode="phone", rating=4.3, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="willow-creek-spa", name="Willow Creek Garden Spa", ref="DEMO-GTR-RES-009", city="Willow Creek", region="New South Wales", cur="AUD", tz="Australia/Sydney", open="09:00", close="18:00", km=0,
       transport="On site", mode="phone", rating=4.5, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="lakeside-spa", name="Lakeside Resort Spa", ref="DEMO-GTR-RES-010", city="Lakeside", region="Illinois", cur="USD", tz="America/Chicago", open="09:00", close="19:00", km=0,
       transport="On site", mode="phone", rating=4.5, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
    _r(slug="staunton-spa", name="Staunton Wellness Rooms", ref="RESEARCH-HAMPTON-INN-STAUNTON", city="Staunton", region="Virginia", cur="USD", tz="America/New_York", open="10:00", close="18:00", km=0,
       transport="On site", mode="phone", rating=4.2, rules={"cancellation": "Free until 24 hours before", "age": "Adults only (18+)", "arrive": "Arrive 15 minutes early"}),
]

TREATMENTS = [("Swedish massage, 60 min", 1.0, 1), ("Deep tissue massage, 90 min", 1.45, 1), ("Express facial, 45 min", 0.7, 1),
              ("Couples massage, 60 min", 1.9, 2), ("Hot stone therapy, 75 min", 1.25, 1)]
SPA_BASE = {"USD": 140}
SPA_CURRENCY_FACTOR = {"USD": 1.0, "EUR": 0.9, "GBP": 0.8, "AED": 3.6, "CAD": 1.35, "AUD": 1.5}


def label_12h(hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{(h % 12) or 12:02d}:{m:02d} {'AM' if h < 12 else 'PM'}"


def parse_12h(text: str) -> str | None:
    try:
        return datetime.strptime(text.strip().upper(), "%I:%M %p").strftime("%H:%M")
    except ValueError:
        return None


def one_slot_per_time(db) -> int:
    """Upgrade a database made before uq_demo_tee_slot_time: remove doubled times (the first stays; bookings refer to the time, not to the
    row), then add the index. Does nothing once the index is there. Returns how many rows were removed."""
    index = next(i for i in DemoTeeSlot.__table__.indexes if i.name == "uq_demo_tee_slot_time")
    if any(i["name"] == index.name for i in inspect(db.connection()).get_indexes(DemoTeeSlot.__tablename__)):
        return 0
    first = db.query(func.min(DemoTeeSlot.id)).group_by(DemoTeeSlot.venue_id, DemoTeeSlot.slot_date, DemoTeeSlot.slot_time)
    removed = db.query(DemoTeeSlot).filter(DemoTeeSlot.id.not_in(first)).delete(synchronize_session=False)
    index.create(db.connection(), checkfirst=True)
    db.commit()
    return removed


def seed_venues(db) -> int:
    """Add the Greeter-linked golf and spa venues and their profiles. Idempotent. Returns how many were added."""
    from app.api.booking_routes import DemoVenue, DemoUser
    one_slot_per_time(db)
    added = 0
    existing = {v.slug: v for v in db.query(DemoVenue).all()}
    profiles = {p.venue_id: p for p in db.query(DemoVenueProfile).all()}
    users = {u.username for u in db.query(DemoUser).all()}
    for spec in GOLF + SPA:
        is_spa = spec in SPA
        venue = existing.get(spec["slug"])
        if venue is None:
            venue = DemoVenue(slug=spec["slug"], name=spec["name"], category="spa" if is_spa else "golf", city=spec["city"], region=spec["region"],
                              description=("Resort spa. " if is_spa else "") + (spec["rules"].get("access") or spec["rules"].get("ballot") or spec["rules"].get("walk_up")
                                                                                 or f"{spec.get('holes', '')}-hole course. ").strip()[:480] + " (Demo data)",
                              rating=str(spec["rating"]), price_from=int(spec.get("price", SPA_BASE["USD"] * 0.7)),
                              manager_username="manager_" + spec["slug"].replace("-", "_"))
            db.add(venue)
            db.flush()
            existing[spec["slug"]] = venue
            added += 1
        if venue.id not in profiles:
            db.add(DemoVenueProfile(
                venue_id=venue.id, partner_name=spec["name"] if spec.get("role", "spa") == "partner" else None, greeter_resort_ref=spec["ref"],
                role=spec.get("role", "spa"), distance_km=spec["km"], transport_note=spec["transport"], currency=spec["cur"], timezone=spec["tz"],
                open_time=spec["open"], close_time=spec["close"], open_days=",".join(spec.get("days", "0123456")),
                step_minutes=spec.get("step", 60), min_players=spec.get("mn", 1), max_players=spec.get("mx", 2), booking_mode=spec["mode"],
                restrictions_json=json.dumps({**spec["rules"], **({"holes": spec["holes"], "par": spec["par"]} if "holes" in spec else {})}), demo=True))
        elif not is_spa and profiles[venue.id].step_minutes > spec["step"]:
            profiles[venue.id].step_minutes = spec["step"]      # a database made before tee times were this close together
        mgr = "manager_" + spec["slug"].replace("-", "_")
        if mgr not in users:
            from app.api.booking_routes import DemoUser as U
            db.add(U(username=mgr, password="demo123", full_name=f"{spec['name']} Manager", email=f"{mgr}@demo.example", role="venue_manager", venue_id=venue.id))
            users.add(mgr)
    db.commit()
    return added


def _times(profile: DemoVenueProfile, spa: bool) -> list[str]:
    if not profile.open_time or not profile.close_time:
        return []
    o = int(profile.open_time[:2]) * 60 + int(profile.open_time[3:])
    c = int(profile.close_time[:2]) * 60 + int(profile.close_time[3:])
    last = c - (60 if spa else 150)          # last tee leaves time for a twilight round; last treatment 1 hour before close
    step = 60 if spa else max(10, profile.step_minutes)
    out, t = [], o
    while t <= last:
        out.append(f"{t // 60:02d}:{t % 60:02d}")
        t += step
    return out


def ensure_slots(db, venue, profile: DemoVenueProfile, day: date) -> None:
    """Make the slots for one day. Same venue, day and time always gives the same slot. A day made earlier with fewer times only gets the
    missing ones added: its existing slots, and any booking on them, stay as they are."""
    if day < date.today() or day > date.today() + timedelta(days=HORIZON_DAYS):
        return
    if str(day.weekday()) not in profile.open_days.split(","):
        return
    spa = venue.category == "spa"
    have = {t for (t,) in db.query(DemoTeeSlot.slot_time).filter(DemoTeeSlot.venue_id == venue.id, DemoTeeSlot.slot_date == day)}
    if have and (spa or have.issuperset(_times(profile, spa))):
        return
    weekend = day.weekday() >= 5
    base = int(SPA_BASE["USD"] * SPA_CURRENCY_FACTOR.get(profile.currency, 1.0) if spa else next((g["price"] for g in GOLF if g["slug"] == venue.slug), venue.price_from))
    rows = []
    for idx, t in enumerate(_times(profile, spa)):
        if t in have:
            continue
        rnd = random.Random(f"{venue.slug}|{day.isoformat()}|{t}")
        hour = int(t[:2])
        if spa:
            name, factor, cap = TREATMENTS[(idx + day.toordinal()) % len(TREATMENTS)]
            price, label, capacity = round(base * factor), name, cap
        else:
            factor = 1.0 + (0.18 if 9 <= hour < 13 else 0) - (0.22 if hour >= 15 else 0) - (0.08 if hour < 7 else 0) + (0.2 if weekend else 0)
            price, label = round(base * factor / 5) * 5, None
            capacity = rnd.choices([4, 3, 2], weights=[70, 15, 15])[0]
            capacity = max(profile.min_players, min(capacity, profile.max_players))
        roll = rnd.random()
        busy = 0.38 if (weekend and hour < 12) else 0.28
        state, note = "open", None
        if roll < 0.05:
            state, note = "blocked", rnd.choice(["Maintenance window", "Tournament time", "Members only"]) if not spa else rnd.choice(["Therapist unavailable", "Treatment room cleaning"])
        elif roll < 0.05 + busy:
            state, note = "reserved", "Reserved by another party"
        rows.append(dict(venue_id=venue.id, slot_date=day, slot_time=t, label=label, price=price, capacity=capacity, state=state, note=note))
    if rows:        # another request may be making the same day right now: whoever is second adds nothing
        db.execute(sqlite_insert(DemoTeeSlot).on_conflict_do_nothing(), rows)
    db.commit()


def profile_for(db, venue_id: int) -> DemoVenueProfile | None:
    return db.query(DemoVenueProfile).filter(DemoVenueProfile.venue_id == venue_id).first()


def tee_slots(db, venue, day: date) -> list[dict] | None:
    """The day's slots for a venue that has a profile, or None when the venue has no tee sheet (use the default demo slots)."""
    from app.api.booking_routes import DemoBooking
    profile = profile_for(db, venue.id)
    if profile is None:
        return None
    ensure_slots(db, venue, profile, day)
    rows = db.query(DemoTeeSlot).filter(DemoTeeSlot.venue_id == venue.id, DemoTeeSlot.slot_date == day).order_by(DemoTeeSlot.slot_time, DemoTeeSlot.id).all()
    taken = {b.slot for b in db.query(DemoBooking).filter(DemoBooking.venue_id == venue.id, DemoBooking.booking_date == day, DemoBooking.status == "confirmed")}
    out = []
    for r in rows:
        text = label_12h(r.slot_time)
        key = f"{text} · {r.label}" if r.label else text
        free = r.state == "open" and key not in taken
        status = "available" if free else "unavailable"
        why = None if free else ((r.note or "").removesuffix(" (demo)") or ("Booked on this platform" if key in taken else "Not available"))
        out.append({"time": key, "time24": r.slot_time, "label": r.label, "price": r.price, "enabled": r.state != "blocked", "available": free,
                    "capacity": r.capacity, "players_available": r.capacity if free else 0, "availability_status": status, "reason": why})
    return out


def profile_dict(profile: DemoVenueProfile) -> dict:
    return {"partner_name": profile.partner_name, "greeter_resort_ref": profile.greeter_resort_ref, "role": profile.role, "distance_km": profile.distance_km,
            "transport_note": profile.transport_note, "currency": profile.currency, "timezone": profile.timezone, "open_time": profile.open_time,
            "close_time": profile.close_time, "min_players": profile.min_players, "max_players": profile.max_players, "booking_mode": profile.booking_mode,
            "restrictions": json.loads(profile.restrictions_json or "{}"), "demo": bool(profile.demo), "notice": DEMO_NOTICE}

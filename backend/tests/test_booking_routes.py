import unittest
from datetime import date, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.api.chat_routes import _booking_availability_answer
from app.api.booking_routes import (
    AssistantRequest,
    BookingRequest,
    DemoBooking,
    DemoSession,
    DemoVenueSchedule,
    DemoUser,
    DemoVenue,
    ScheduleSlotInput,
    ScheduleUpdateRequest,
    cancel_booking,
    create_booking,
    demo_accounts,
    get_availability,
    get_manager_schedule,
    manager_analytics,
    owner_analytics,
    seed_demo_data,
    update_manager_schedule,
)


from app.services.tee_sheet import GOLF, SPA

TOTAL_VENUES = 12 + len(GOLF) + len(SPA)   # the 12 original demo venues + the Greeter-linked clubs and spas


class BookingPlatformRouteTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        seed_demo_data(self.db)
        self.customer = self.db.query(DemoUser).filter_by(username="customer").one()
        self.owner = self.db.query(DemoUser).filter_by(username="owner").one()
        self.manager = self.db.query(DemoUser).filter_by(username="manager_fairway").one()
        self.venue = self.db.query(DemoVenue).filter_by(slug="fairway-escape").one()
        self.visit_date = date.today() + timedelta(days=2)
        self.tokens = {}
        for account in (self.customer, self.owner, self.manager):
            token = "test-session-" + account.username
            self.tokens[account.id] = "Bearer " + token
            self.db.add(DemoSession(token=token, user_id=account.id,
                expires_at=__import__("datetime").datetime.utcnow() + timedelta(hours=1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_demo_accounts_returns_every_seeded_manager(self):
        result = demo_accounts(self.db)
        usernames = {item["username"] for item in result["accounts"]}
        self.assertIn("customer", usernames)
        self.assertIn("owner", usernames)
        self.assertIn("manager_fairway", usernames)
        self.assertIn("manager_spice", usernames)
        self.assertEqual(len(usernames), 2 + TOTAL_VENUES)   # customer + owner + one manager per venue
        manager_account = next(item for item in result["accounts"] if item["username"] == "manager_fairway")
        self.assertEqual(manager_account["venue_name"], self.venue.name)
        owner_account = next(item for item in result["accounts"] if item["username"] == "owner")
        self.assertIsNone(owner_account["venue_name"])

    def test_seed_adds_new_demo_golf_venues_and_is_idempotent(self):
        seed_demo_data(self.db)
        slugs = {venue.slug for venue in self.db.query(DemoVenue).all()}
        self.assertTrue({"eagle-ridge", "sunrise-links", "birdie-bay", "pinecrest"}.issubset(slugs))
        self.assertEqual(self.db.query(DemoVenue).count(), TOTAL_VENUES)
        self.assertEqual(self.db.query(DemoUser).filter_by(role="venue_manager").count(), TOTAL_VENUES)

    def test_manager_can_update_date_specific_schedule_and_price(self):
        payload = ScheduleUpdateRequest(
            user_id=self.manager.id,
            schedule_date=self.visit_date,
            slots=[
                ScheduleSlotInput(time="06:30 AM", price=3000, enabled=True),
                ScheduleSlotInput(time="07:40 AM", price=2800, enabled=False),
            ],
        )
        result = update_manager_schedule(payload, self.tokens[self.manager.id], self.db)
        by_time = {slot["time"]: slot for slot in result["slots"]}
        self.assertEqual(by_time["06:30 AM"]["price"], 3000)
        self.assertTrue(by_time["06:30 AM"]["available"])
        self.assertFalse(by_time["07:40 AM"]["enabled"])
        self.assertFalse(by_time["07:40 AM"]["available"])

    def test_manager_schedule_is_scoped_to_assigned_venue(self):
        result = get_manager_schedule(self.manager.id, self.visit_date, self.tokens[self.manager.id], self.db)
        self.assertEqual(result["venue"]["id"], self.venue.id)
        self.assertTrue(result["slots"])

    def test_customer_can_cancel_own_future_booking_and_slot_is_reopened(self):
        booking = create_booking(
            BookingRequest(
                user_id=self.customer.id,
                venue_id=self.venue.id,
                booking_date=self.visit_date,
                slot="06:30 AM",
                party_size=2,
            ),
            self.tokens[self.customer.id],
            self.db,
        )
        cancelled = cancel_booking(booking["id"], self.customer.id, self.tokens[self.customer.id], self.db)
        self.assertEqual(cancelled["status"], "cancelled")
        availability = get_availability(self.venue.id, self.visit_date, self.db)
        slot = next(item for item in availability["slots"] if item["time"] == "06:30 AM")
        self.assertTrue(slot["available"])

    def test_cookie_general_chat_reads_booking_status_and_cancelled_slot_reopens(self):
        message = (
            f"Is there booking for {self.venue.name} on "
            f"{self.visit_date.isoformat()} at 06:30 AM"
        )
        self.assertIn("available slot", _booking_availability_answer(message, self.db))

        booking = create_booking(
            BookingRequest(
                user_id=self.customer.id,
                venue_id=self.venue.id,
                booking_date=self.visit_date,
                slot="06:30 AM",
                party_size=2,
            ),
            self.tokens[self.customer.id],
            self.db,
        )
        booked_answer = _booking_availability_answer(message, self.db)
        self.assertIn("already booked", booked_answer)

        cancel_booking(
            booking["id"], self.customer.id, self.tokens[self.customer.id], self.db
        )
        cancelled_answer = _booking_availability_answer(message, self.db)
        self.assertIn("available slot", cancelled_answer)

    def test_cookie_finds_other_golf_courses_using_followup_date_and_time(self):
        other_course = self.db.query(DemoVenue).filter(
            DemoVenue.category == "golf",
            DemoVenue.id != self.venue.id,
        ).first()
        self.assertIsNotNone(other_course)
        history = [{
            "role": "user",
            "content": (
                f"Is there booking for {self.venue.name} on "
                f"{self.visit_date.isoformat()} at 06:30 AM"
            ),
        }]
        answer = _booking_availability_answer(
            "Any other golf courses at that time slot",
            self.db,
            history,
        )
        self.assertIn("06:30 AM available", answer)
        self.assertIn(other_course.name, answer)

    def test_cookie_price_followup_filters_using_schedule_price(self):
        cheaper_course = self.db.query(DemoVenue).filter_by(slug="sunrise-links").one()
        self.db.add(DemoVenueSchedule(
            venue_id=cheaper_course.id,
            schedule_date=self.visit_date,
            slot="06:30 AM",
            price=1800,
            enabled=True,
        ))
        self.db.commit()
        history = [{
            "role": "user",
            "content": (
                f"Is there booking for {self.venue.name} on "
                f"{self.visit_date.isoformat()} at 06:30 AM"
            ),
        }, {
            "role": "user",
            "content": "Any other golf courses at that time slot",
        }]
        answer = _booking_availability_answer("Any under 2000/-", self.db, history)
        self.assertIn("Sunrise Links Club", answer)
        self.assertIn("₹1,800", answer)
        self.assertNotIn("₹2,400", answer)

    def test_cookie_cheapest_followup_sorts_matching_courses_by_price(self):
        low = self.db.query(DemoVenue).filter_by(slug="sunrise-links").one()
        high = self.db.query(DemoVenue).filter_by(slug="eagle-ridge").one()
        self.db.add_all([
            DemoVenueSchedule(
                venue_id=low.id, schedule_date=self.visit_date,
                slot="06:30 AM", price=1700, enabled=True,
            ),
            DemoVenueSchedule(
                venue_id=high.id, schedule_date=self.visit_date,
                slot="06:30 AM", price=2900, enabled=True,
            ),
        ])
        self.db.commit()
        history = [{
            "role": "user",
            "content": (
                f"Is there booking for {self.venue.name} on "
                f"{self.visit_date.isoformat()} at 06:30 AM"
            ),
        }, {
            "role": "user",
            "content": "Any other golf courses at that time slot",
        }]
        answer = _booking_availability_answer("Which one is cheapest?", self.db, history)
        self.assertLess(answer.index("Sunrise Links Club"), answer.index("Eagle Ridge Golf"))
        self.assertIn("₹1,700", answer)
        self.assertIn("₹2,900", answer)

    def test_cookie_city_followup_understands_hyd_and_filters_city(self):
        history = [{
            "role": "user",
            "content": (
                f"Is there booking for {self.db.query(DemoVenue).filter_by(slug="blue-heron").one().name} on "
                f"{self.visit_date.isoformat()} at 06:30 AM"
            ),
        }]
        answer = _booking_availability_answer(
            "What are other golf courses available in hyd",
            self.db,
            history,
        )
        self.assertIn("Fairway Escape Golf Club", answer)
        self.assertIn("(Hyderabad)", answer)
        self.assertNotIn("Bengaluru", answer)
        self.assertNotIn("Chennai", answer)

    def test_cookie_combines_city_and_price_followup_filters(self):
        cheaper_course = self.db.query(DemoVenue).filter_by(slug="fairway-escape").one()
        self.db.add(DemoVenueSchedule(
            venue_id=cheaper_course.id,
            schedule_date=self.visit_date,
            slot="06:30 AM",
            price=1900,
            enabled=True,
        ))
        self.db.commit()
        history = [{
            "role": "user",
            "content": (
                f"Is there booking for {self.venue.name} on "
                f"{self.visit_date.isoformat()} at 06:30 AM"
            ),
        }]
        answer = _booking_availability_answer(
            "Any golf courses in Hyderabad under 2000?",
            self.db,
            history,
        )
        self.assertIn("Fairway Escape Golf Club", answer)
        self.assertIn("₹1,900", answer)
        self.assertNotIn("Green Valley Golf Resort", answer)

    def test_cookie_alternative_search_excludes_original_venue(self):
        history = [{
            "role": "user",
            "content": (
                f"Is there booking for {self.venue.name} on "
                f"{self.visit_date.isoformat()} at 06:30 AM"
            ),
        }]
        answer = _booking_availability_answer(
            "Any other golf courses at that time slot",
            self.db,
            history,
        )
        self.assertNotIn(self.venue.name, answer)

    def test_manager_analytics_only_counts_assigned_venue(self):
        create_booking(
            BookingRequest(
                user_id=self.customer.id,
                venue_id=self.venue.id,
                booking_date=self.visit_date,
                slot="06:30 AM",
                party_size=2,
            ),
            self.tokens[self.customer.id],
            self.db,
        )
        result = manager_analytics(self.manager.id, self.tokens[self.manager.id], self.db)
        self.assertEqual(result["booking_count"], 1)
        self.assertEqual(result["confirmed_count"], 1)

    def test_owner_analytics_includes_all_venues(self):
        result = owner_analytics(self.owner.id, self.tokens[self.owner.id], self.db)
        self.assertEqual(result["venue_count"], TOTAL_VENUES)
        self.assertEqual(len(result["venues"]), TOTAL_VENUES)

    def test_session_cannot_be_used_as_another_account(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            owner_analytics(self.owner.id, self.tokens[self.manager.id], self.db)

    def test_missing_or_revoked_session_is_rejected(self):
        from fastapi import HTTPException
        from app.api.booking_routes import logout
        with self.assertRaises(HTTPException):
            manager_analytics(self.manager.id, None, self.db)
        logout(self.tokens[self.manager.id], self.db)
        with self.assertRaises(HTTPException):
            manager_analytics(self.manager.id, self.tokens[self.manager.id], self.db)

    def test_booking_request_rejects_unknown_customer(self):
        with self.assertRaises(Exception):
            create_booking(
                BookingRequest(
                    user_id=9999,
                    venue_id=self.venue.id,
                    booking_date=self.visit_date,
                    slot="06:30 AM",
                    party_size=2,
                ),
                self.tokens[self.customer.id],
                self.db,
            )


if __name__ == "__main__":
    unittest.main()

import unittest
from datetime import date, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.api.booking_routes import DemoSession, DemoUser, DemoVenue, seed_demo_data
from app.api.tour_routes import (
    DemoTour, DemoTourBooking, TourBookingInput, TourInput,
    book_tour, cancel_tour_booking, create_manager_tour,
    list_tours, manager_tours, tour_availability, update_manager_tour,
)


class TourRouteTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        seed_demo_data(self.db)
        self.customer = self.db.query(DemoUser).filter_by(username="customer").one()
        self.manager = self.db.query(DemoUser).filter_by(username="manager_fairway").one()
        self.other_manager = self.db.query(DemoUser).filter_by(username="manager_green").one()
        self.venue = self.db.query(DemoVenue).filter_by(slug="fairway-escape").one()
        self.visit_date = date.today() + timedelta(days=3)
        self.tokens = {}
        for account in (self.customer, self.manager, self.other_manager):
            token = "tour-test-" + account.username
            self.tokens[account.id] = "Bearer " + token
            self.db.add(DemoSession(
                token=token, user_id=account.id,
                expires_at=datetime.utcnow() + timedelta(hours=1),
            ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_customer_can_discover_seeded_tours(self):
        tours = list_tours(db=self.db)
        self.assertTrue(tours)
        self.assertTrue(any(item["venue_id"] == self.venue.id for item in tours))

    def test_manager_can_create_tour_and_customer_can_reserve_it(self):
        created = create_manager_tour(
            TourInput(
                user_id=self.manager.id, title="Sunset Course Walk",
                description="A guided walk around the course.", duration_minutes=50,
                price=600, capacity=5, start_times=["10:00 AM", "02:00 PM"],
            ),
            self.tokens[self.manager.id], self.db,
        )
        self.assertEqual(created["venue_id"], self.venue.id)
        reservation = book_tour(
            created["id"],
            TourBookingInput(
                user_id=self.customer.id, visit_date=self.visit_date,
                start_time="10:00 AM", guests=2,
            ),
            self.tokens[self.customer.id], self.db,
        )
        self.assertEqual(reservation["status"], "confirmed")
        self.assertEqual(reservation["amount"], 1200)
        availability = tour_availability(created["id"], self.visit_date, self.db)
        slot = next(item for item in availability["slots"] if item["time"] == "10:00 AM")
        self.assertEqual(slot["remaining_capacity"], 3)

    def test_manager_tours_are_scoped_to_assigned_venue(self):
        rows = manager_tours(self.manager.id, self.tokens[self.manager.id], self.db)
        self.assertTrue(rows)
        self.assertTrue(all(item["venue_id"] == self.venue.id for item in rows))

    def test_manager_cannot_edit_another_venues_tour(self):
        foreign = create_manager_tour(
            TourInput(user_id=self.other_manager.id, title="Private Course Walk",
                      start_times=["11:00 AM"]),
            self.tokens[self.other_manager.id], self.db,
        )
        with self.assertRaises(Exception):
            update_manager_tour(
                foreign["id"],
                TourInput(user_id=self.manager.id, title="Changed tour",
                          start_times=["11:00 AM"]),
                self.tokens[self.manager.id], self.db,
            )

    def test_customer_can_cancel_own_tour_reservation(self):
        tour = list_tours(venue_id=self.venue.id, db=self.db)[0]
        reservation = book_tour(
            tour["id"],
            TourBookingInput(user_id=self.customer.id, visit_date=self.visit_date,
                             start_time=tour["start_times"][0], guests=1),
            self.tokens[self.customer.id], self.db,
        )
        cancelled = cancel_tour_booking(
            reservation["id"], self.customer.id, self.tokens[self.customer.id], self.db
        )
        self.assertEqual(cancelled["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()

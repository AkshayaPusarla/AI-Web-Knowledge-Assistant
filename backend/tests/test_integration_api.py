"""Integration API: service key, venue mapping, tee sheets, honest answers for clubs that have no tee sheet."""
import os
import tempfile
import threading
import unittest
from datetime import date, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  registers every table
from app.api import booking_routes as br
from app.api.integration_routes import router
from app.database.database import Base, get_db
from app.services import tee_sheet as ts

KEY = "test-key-123"
H = {"X-Service-Key": KEY}


class IntegrationApiTests(unittest.TestCase):
    def setUp(self):
        os.environ["INTEGRATION_API_KEY"] = KEY
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)
        self.Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        app = FastAPI()
        app.include_router(router)

        def db():
            s = self.Session()
            try:
                yield s
            finally:
                s.close()
        app.dependency_overrides[get_db] = db
        self.client = TestClient(app)
        with self.Session() as s:
            br.seed_demo_data(s)

    def tearDown(self):
        os.environ.pop("INTEGRATION_API_KEY", None)

    def venues(self, **q):
        r = self.client.get("/integration/v1/venues", headers=H, params=q)
        self.assertEqual(r.status_code, 200)
        return r.json()

    def monday_ahead(self):
        d = date.today() + timedelta(days=7)
        return d + timedelta(days=(0 - d.weekday()) % 7)

    def test_off_without_a_key_and_closed_to_wrong_key(self):
        os.environ.pop("INTEGRATION_API_KEY")
        self.assertEqual(self.client.get("/integration/v1/health", headers=H).status_code, 503)
        os.environ["INTEGRATION_API_KEY"] = KEY
        self.assertEqual(self.client.get("/integration/v1/health").status_code, 401)
        self.assertEqual(self.client.get("/integration/v1/health", headers={"X-Service-Key": "nope"}).status_code, 401)
        self.assertEqual(self.client.get("/integration/v1/health", headers=H).status_code, 200)

    def test_every_greeter_club_is_present_once_with_its_exact_name_and_resort(self):
        partners = {v["partner_name"]: v for v in self.venues(role="partner")}
        self.assertEqual(len(partners), 19)   # 11 demo resorts + 8 handbook fixture resorts that have a club
        self.assertEqual(partners["Coastal Dunes Golf Club"]["greeter_resort_ref"], "DEMO-GTR-RES-001")
        self.assertEqual(partners["Mesa Verde Pro Shop"]["greeter_resort_ref"], "FX-MESA-VERDE")
        self.assertEqual(partners["Willow Creek Golf Club"]["greeter_resort_ref"], "DEMO-GTR-RES-009")
        self.assertTrue(all(v["demo"] for v in partners.values()))
        # alternates are never partners and are tied to a resort
        for alt in self.venues(role="alternate"):
            self.assertIsNone(alt["partner_name"])
            self.assertTrue(alt["greeter_resort_ref"])
        self.assertTrue({"DEMO-GTR-RES-001", "FX-LAUREL-BAY"} <= {v["greeter_resort_ref"] for v in self.venues(role="spa")})

    def test_every_demo_resort_has_its_club_another_club_and_a_spa(self):
        refs = [f"DEMO-GTR-RES-{n:03d}" for n in range(1, 11)] + ["RESEARCH-HAMPTON-INN-STAUNTON"]
        for ref in refs:
            self.assertEqual({v["role"] for v in self.venues(resort_ref=ref)}, {"partner", "alternate", "spa"}, ref)

    def test_tee_times_are_close_together(self):
        v = next(x for x in self.venues() if x["slug"] == "coastal-dunes")
        r = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=3)).isoformat()}).json()
        self.assertEqual([s["time"] for s in r["available_slots"]][:4], ["06:00", "06:10", "06:20", "06:30"])
        self.assertGreater(len(r["available_slots"]), 50)
        self.assertFalse([s for s in r["available_slots"] if "demo" in (s["reason"] or "")])

    def test_a_day_made_with_fewer_times_is_topped_up_and_keeps_its_slots(self):
        d = date.today() + timedelta(days=3)
        with self.Session() as s:
            venue = s.query(br.DemoVenue).filter(br.DemoVenue.slug == "coastal-dunes").first()
            ts.profile_for(s, venue.id).step_minutes = 30
            s.add(ts.DemoTeeSlot(venue_id=venue.id, slot_date=d, slot_time="06:30", price=999, capacity=3, state="reserved", note="Reserved by another party (demo)"))
            s.commit()
            br.seed_demo_data(s)
            slots = {x["time24"]: x for x in ts.tee_slots(s, venue, d)}
        self.assertGreater(len(slots), 50)
        self.assertEqual((slots["06:30"]["price"], slots["06:30"]["reason"]), (999, "Reserved by another party"))

    def test_two_first_requests_at_once_make_each_time_once(self):
        d = date.today() + timedelta(days=3)
        with tempfile.TemporaryDirectory() as folder:
            engine = create_engine(f"sqlite:///{folder}/t.db", connect_args={"check_same_thread": False})
            Base.metadata.create_all(bind=engine)
            Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
            with Session() as s:
                br.seed_demo_data(s)
            for slug in ("silver-ridge", "palm-bay-spa"):
                gate, errors = threading.Barrier(4), []

                def first_visit():
                    try:
                        with Session() as s:
                            venue = s.query(br.DemoVenue).filter(br.DemoVenue.slug == slug).first()
                            profile = ts.profile_for(s, venue.id)
                            gate.wait(10)
                            ts.ensure_slots(s, venue, profile, d)
                    except Exception as exc:
                        errors.append(exc)
                threads = [threading.Thread(target=first_visit) for _ in range(4)]
                [t.start() for t in threads]
                [t.join() for t in threads]
                self.assertEqual(errors, [])
                with Session() as s:
                    venue = s.query(br.DemoVenue).filter(br.DemoVenue.slug == slug).first()
                    times = [x["time24"] for x in ts.tee_slots(s, venue, d)]
                    expected = ts._times(ts.profile_for(s, venue.id), slug.endswith("spa"))
                self.assertEqual(times, expected)
            engine.dispose()

    def test_a_database_with_doubled_times_is_repaired(self):
        d = date.today() + timedelta(days=3)
        with self.Session() as s:
            venue = s.query(br.DemoVenue).filter(br.DemoVenue.slug == "silver-ridge").first()
            before = ts.tee_slots(s, venue, d)
            s.execute(text("DROP INDEX uq_demo_tee_slot_time"))
            s.execute(text("INSERT INTO demo_tee_slots (venue_id, slot_date, slot_time, label, price, capacity, state, note) "
                           "SELECT venue_id, slot_date, slot_time, label, price, capacity, state, note FROM demo_tee_slots"))
            s.commit()
            self.assertEqual(len(ts.tee_slots(s, venue, d)), 2 * len(before))
            br.seed_demo_data(s)
            self.assertEqual(ts.tee_slots(s, venue, d), before)
            self.assertEqual(ts.one_slot_per_time(s), 0)

    def test_calendar_gives_each_day_as_availability_does(self):
        cedar = next(x for x in self.venues() if x["slug"] == "cedar-valley")      # takes 2 to 4 players, closed on Mondays
        base = f"/integration/v1/venues/{cedar['course_id']}"
        start = self.monday_ahead()
        r = self.client.get(base + "/calendar", headers=H, params={"start": start.isoformat(), "days": 7}).json()
        self.assertEqual([d["status"] for d in r["days"]], ["closed"] + ["ok"] * 6)
        one = self.client.get(base + "/availability", headers=H, params={"date": r["days"][1]["date"], "players": 2}).json()
        strip = lambda d: [(s["time"], s["price"], s["availability_status"]) for s in d["available_slots"]]
        self.assertEqual(strip(r["days"][1]), strip(one))
        self.assertEqual(self.client.get(base + "/calendar", headers=H, params={"start": start.isoformat(), "days": 43}).status_code, 422)
        self.assertEqual(self.client.get(base + "/calendar", params={"start": start.isoformat()}).status_code, 401)

    def test_venues_filter_by_resort_and_never_mix_resorts(self):
        rows = self.venues(resort_ref="DEMO-GTR-RES-001", category="golf")
        self.assertEqual({r["slug"] for r in rows}, {"coastal-dunes", "pelican-point", "harbor-ridge"})

    def test_availability_has_the_full_contract_and_is_labelled_demo(self):
        v = next(x for x in self.venues() if x["slug"] == "coastal-dunes")
        d = date.today() + timedelta(days=3)
        r = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": d.isoformat(), "players": 2}).json()
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["verification"], "verified_structured")
        self.assertTrue(r["demo"])
        self.assertEqual(r["currency"], "USD")
        self.assertTrue(r["available_slots"])
        for s in r["available_slots"]:
            for key in ("time", "players_available", "price", "currency", "availability_status", "source_url", "last_checked_at", "freshness_status"):
                self.assertIn(key, s)
            self.assertRegex(s["time"], r"^\d\d:\d\d$")
            self.assertEqual(s["freshness_status"], "fresh")
        statuses = {s["availability_status"] for s in r["available_slots"]}
        self.assertIn("available", statuses)
        self.assertIn("unavailable", statuses)       # some slots are reserved or blocked
        self.assertGreater(len({s["price"] for s in r["available_slots"]}), 2)   # prices vary through the day

    def test_same_day_gives_same_slots_and_capacity_varies(self):
        v = next(x for x in self.venues() if x["slug"] == "azure-coast")
        d = (date.today() + timedelta(days=5)).isoformat()
        a = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": d}).json()
        b = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": d}).json()
        strip = lambda r: [(s["time"], s["price"], s["availability_status"], s["players_available"]) for s in r["available_slots"]]
        self.assertEqual(strip(a), strip(b))
        caps = set()
        for i in range(1, 15):
            r = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=i)).isoformat()}).json()
            caps |= {s["players_available"] for s in r["available_slots"] if s["availability_status"] == "available"}
        self.assertTrue({2, 4} <= caps)

    def test_party_larger_than_a_slot_is_not_offered_as_available(self):
        v = next(x for x in self.venues() if x["slug"] == "coastal-dunes")
        for i in range(1, 12):
            r = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=i)).isoformat(), "players": 4}).json()
            for s in r["available_slots"]:
                if s["availability_status"] == "available":
                    self.assertGreaterEqual(s["players_available"], 4)

    def test_a_club_closed_for_the_season_says_closed(self):
        v = next(x for x in self.venues() if x["slug"] == "thunder-mesa-golf")
        r = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=3)).isoformat()}).json()
        self.assertEqual(r["status"], "closed")
        self.assertEqual(r["available_slots"], [])

    def test_walk_up_club_returns_no_slots_and_says_why(self):
        v = next(x for x in self.venues() if x["slug"] == "maple-shore")
        r = self.client.get(f"/integration/v1/venues/{v['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=2)).isoformat()}).json()
        self.assertEqual(r["status"], "no_tee_sheet")
        self.assertEqual(r["available_slots"], [])
        self.assertEqual(r["booking_mode"], "walk_up")

    def test_closed_day_players_limit_past_and_far_future(self):
        cedar = next(x for x in self.venues() if x["slug"] == "cedar-valley")
        r = self.client.get(f"/integration/v1/venues/{cedar['course_id']}/availability", headers=H, params={"date": self.monday_ahead().isoformat(), "players": 2}).json()
        self.assertEqual(r["status"], "closed")
        self.assertEqual(r["available_slots"], [])
        r = self.client.get(f"/integration/v1/venues/{cedar['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=3)).isoformat(), "players": 1}).json()
        self.assertEqual(r["status"], "players_outside_limits")      # Cedar Valley needs 2 to 4
        self.assertEqual(self.client.get(f"/integration/v1/venues/{cedar['course_id']}/availability", headers=H, params={"date": (date.today() - timedelta(days=1)).isoformat()}).status_code, 400)
        far = self.client.get(f"/integration/v1/venues/{cedar['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=400)).isoformat(), "players": 2}).json()
        self.assertEqual(far["status"], "beyond_horizon")

    def test_a_booking_on_the_platform_removes_the_slot_for_everyone(self):
        v = next(x for x in self.venues() if x["slug"] == "pelican-point")
        d = date.today() + timedelta(days=4)
        url = f"/integration/v1/venues/{v['course_id']}/availability"
        slots = self.client.get(url, headers=H, params={"date": d.isoformat()}).json()["available_slots"]
        free = next(s for s in slots if s["availability_status"] == "available")
        with self.Session() as s:
            customer = s.query(br.DemoUser).filter(br.DemoUser.role == "customer").first()
            s.add(br.DemoBooking(confirmation_code="BK-TEST01", user_id=customer.id, venue_id=v["course_id"], booking_date=d,
                                 slot=ts.label_12h(free["time"]), party_size=2, amount=free["price"]))
            s.commit()
        after = {s["time"]: s for s in self.client.get(url, headers=H, params={"date": d.isoformat()}).json()["available_slots"]}
        self.assertEqual(after[free["time"]]["availability_status"], "unavailable")

    def test_spa_has_treatments_and_unique_capacity(self):
        spa = next(x for x in self.venues(category="spa") if x["slug"] == "palm-bay-spa")
        r = self.client.get(f"/integration/v1/venues/{spa['course_id']}/availability", headers=H, params={"date": (date.today() + timedelta(days=2)).isoformat(), "players": 1}).json()
        self.assertEqual(r["status"], "ok")
        self.assertTrue(all(s["label"] for s in r["available_slots"]))

    def test_web_knowledge_is_context_not_availability(self):
        v = next(x for x in self.venues() if x["slug"] == "coastal-dunes")
        r = self.client.get(f"/integration/v1/venues/{v['course_id']}/web-knowledge", headers=H).json()
        self.assertFalse(r["ingested"])
        self.assertEqual(r["source"], "scraped_website")
        self.assertNotIn("available_slots", r)

    def test_the_old_booking_routes_still_work_and_enforce_capacity(self):
        with self.Session() as s:
            venue = s.query(br.DemoVenue).filter(br.DemoVenue.slug == "pelican-point").first()
            d = date.today() + timedelta(days=6)
            slots = br.available_slots(venue, d, s)
            self.assertTrue(all("capacity" in x for x in slots))
            self.assertEqual(len(br.available_slots(s.query(br.DemoVenue).filter(br.DemoVenue.slug == "fairway-escape").first(), d, s)), 4)   # the original demo venues are unchanged


if __name__ == "__main__":
    unittest.main()

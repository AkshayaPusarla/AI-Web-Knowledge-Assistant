# Integration with The Greeter

This application (the **AI Web Knowledge Assistant** and its demo booking platform, "Venuvia") runs on its own. It also offers
a small, read-only, key-protected API that **The Greeter** (a separate project) uses to check tee-time and spa availability.

> **Everything here is demo data.** The clubs, spas, prices, tee times and "bookings" are fictional.

## Run it (port 8100, so it never clashes with The Greeter on 8000)

```powershell
cd backend
python -m venv venv ; .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then set INTEGRATION_API_KEY (see below)
uvicorn app.main:app --reload --port 8100
```
```powershell
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies /api to http://127.0.0.1:8100)
```

API docs: http://127.0.0.1:8100/docs. Demo accounts (password `demo123`): `customer`, `owner`, `manager_coastal_dunes` (and one `manager_<slug>` per venue).

## What was added for the integration

| Piece | Where |
|---|---|
| Demo venues: the 19 clubs The Greeter works with, at least one alternative club and one spa for each of its 11 main resorts | `app/services/tee_sheet.py` |
| Tee sheets: a tee time every 10 to 15 minutes, prices by time and weekday, capacity per slot (2, 3 or 4), reserved and blocked slots, 120 days ahead, deterministic | `app/services/tee_sheet.py` |
| Venue facts: hours, player limits, dress code, carts, cancellation, ballot or walk-up rules, distance from the resort | `demo_venue_profiles` table, `GET /booking/venues/{id}/profile`, shown on each venue page |
| Fictional websites for the same clubs (for the website ingestion demo) | `/demo-golf/<slug>/` |
| Secured read-only API | `app/api/integration_routes.py` |

The original 12 Indian demo venues and their behaviour are unchanged.

## The secured API (`/integration/v1`)

Every call needs `X-Service-Key: <INTEGRATION_API_KEY>`. With no key configured the API answers 503 (off by default). It never writes anything and never exposes users, tokens or the database.

| Call | Returns |
|---|---|
| `GET /health` | status, venue count |
| `GET /venues?category=golf\|spa&role=partner\|alternate\|spa&resort_ref=&q=` | venues with exact `partner_name`, `greeter_resort_ref`, `role`, distance |
| `GET /venues/{id}/availability?date=YYYY-MM-DD&players=N` | the contract below |
| `GET /venues/{id}/calendar?start=YYYY-MM-DD&days=N` | up to 42 days in one call, each day as `/availability` returns it |
| `GET /venues/{id}/restrictions` | typed facts (hours, limits, rules) |
| `GET /venues/{id}/web-knowledge` | what was **scraped** from the club's website: context only, never slots |

```json
{ "course_id": 13, "course_name": "Coastal Dunes Golf Club", "date": "2027-01-04", "players_requested": 2,
  "status": "ok", "source": "structured_booking_platform", "verification": "verified_structured",
  "currency": "USD", "booking_mode": "phone", "checked_at": "...", "demo": true,
  "available_slots": [ { "time": "09:00", "label": null, "players_available": 4, "fits_party": true, "price": 195, "currency": "USD",
     "availability_status": "available", "reason": null, "source_url": "/booking/venues/13/availability?...",
     "last_checked_at": "...", "freshness_status": "fresh" } ] }
```

`status` is one of `ok`, `closed`, `no_tee_sheet` (walk-up clubs), `players_outside_limits`, `beyond_horizon`. A club with no tee sheet returns **no slots**, never a guess.

### Three kinds of information (and how The Greeter treats them)

1. **Verified structured**: read from this platform's tee sheet at the moment of the call (`verification: verified_structured`).
2. **Scraped**: text from a club's website, with the time it was read (`/web-knowledge`). Context only. It is never turned into a slot or a price.
3. **Cached**: The Greeter's own copy of an earlier answer. It is labelled with its age and expires.

## Tests

```powershell
cd backend
python -m pytest tests/test_integration_api.py tests/test_booking_routes.py -q
```
The tests cover the key, the venue mapping, the full response contract, capacity, walk-up/closed/limit/horizon cases, and that a booking on this platform removes the slot.

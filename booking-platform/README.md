# Fairway & Table — Demo Booking Platform

This is a separate demo booking application added alongside the existing AI Web Knowledge Assistant. It does not replace or modify the scraper UI.

## What is included
- Customer, venue-manager and platform-owner demo logins.
- Golf and restaurant venue discovery, search and category filters.
- Multi-venue comparison table.
- Date-based availability and booking confirmation.
- Shared SQLite booking records visible in customer tickets, the assigned venue manager dashboard and the owner dashboard.
- A booking assistant that asks for missing venue/date/time details and creates bookings through the same booking API.
- Demo-only data; no real payments or external venue integrations.

## Start backend
From `backend`:

```powershell
.env\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

The API is served at `http://127.0.0.1:8000`. Booking endpoints are under `/booking`.

## Start booking frontend
Open a second terminal:

```powershell
cd booking-platform/frontend
npm install
npm run dev
```

Open `http://localhost:5174`. Vite proxies `/booking` calls to the FastAPI backend.

## Demo accounts
All demo accounts use password `demo123`.

| Role | Username |
|---|---|
| Customer | `customer` |
| Platform owner | `owner` |
| Fairway Escape manager | `manager_fairway` |
| Olive Table manager | `manager_olive` |

Other venue managers are also seeded: `manager_green`, `manager_blue`, `manager_royal`, `manager_coastal`, `manager_terrace`, `manager_spice`.

## Important demo limitation
This first implementation uses demo credentials and local SQLite data for a client walkthrough. It is not production authentication, payment processing, or live venue inventory integration. Role restrictions in this demo API are suitable for a local prototype only; production deployment needs server-side authenticated sessions and authorization on every request.

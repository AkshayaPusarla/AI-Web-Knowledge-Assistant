# Fairway & Table — Demo Booking Platform

The demo booking experience is integrated into the existing AI Web Knowledge Assistant. It uses the existing React/Vite frontend and FastAPI backend. Venue data and reservations are synthetic; no payment provider is connected.

## Start the application

1. Start the FastAPI backend using the same backend virtual environment and command used by the main project.
2. Start the existing Vite frontend from the `frontend` directory.
3. Open the existing application and select **Venue Booking** in the sidebar.

The frontend calls the booking API through the existing `/api` Vite proxy. Do not start a second frontend application for booking.

## Demo accounts

Open **Sign in** to load the accounts from the backend. All seeded demo accounts use the shared password:

```text
demo123
```

The account list includes:
- One customer account.
- One platform owner account.
- One venue manager account for each seeded venue.

The account picker is populated from `GET /booking/demo-accounts`, so it stays aligned with the seeded venue list.

## Customer workflow

1. Sign in as the customer.
2. Search or filter golf courses and restaurants.
3. Add venues to Compare and open the side-by-side comparison.
4. Open a venue, choose a future date, party size and an available time.
5. Confirm the demo booking. No payment is collected.
6. Open **My bookings** to see confirmation details and cancel an eligible future booking.
7. Open **Profile** to see the demo customer profile and booking count.

## Venue manager workflow

1. Sign in using the manager account for the relevant venue.
2. The dashboard is scoped to that manager's assigned venue.
3. Review booking counts, confirmed bookings and demo revenue.
4. Under **Manage availability**, choose a date, enable or disable time slots, change prices and save.
5. Review bookings and cancel a reservation when needed.

A custom schedule applies only to the selected venue and date. Dates without a saved custom schedule use the seeded default time slots. A confirmed booking occupies its slot; cancelling it releases the slot again.

## Platform owner workflow

1. Sign in as the platform owner.
2. Review total venues, bookings, confirmed bookings and demo revenue.
3. Review venue-level booking and revenue figures.
4. Review the cross-venue booking list.

## Booking assistant

The booking assistant can return venue suggestions, filter by venue type and city, sort simple recommendations, check availability and create a booking through the same booking API. When `GROQ_API_KEY` is configured, it uses the configured Groq model to interpret the request. If the model is unavailable or no key is configured, deterministic fallback handling keeps basic discovery and booking available.

The assistant never treats model-generated venue, price or availability details as authoritative; those are read from the booking database.

## Session behavior

Demo sign-in creates a server-side session token that expires after 12 hours. The frontend stores the token for the demo session and sends it with protected booking API requests. Sign out revokes the server-side token. Signing in again creates a new session.

This is a demo authentication implementation, not a production identity system. Passwords are seeded demo credentials; use a production identity provider, secure password hashing, HTTPS, CSRF protections and operational monitoring before exposing a real booking service.

## API areas

- `/booking/login`, `/booking/logout`, `/booking/demo-accounts`
- `/booking/venues`, `/booking/venues/{venue_id}/availability`
- `/booking/bookings`, `/booking/bookings/{booking_id}/cancel`
- `/booking/manager/schedule`, `/booking/manager/bookings`, `/booking/manager/analytics`
- `/booking/owner/bookings`, `/booking/owner/analytics`
- `/booking/assistant`

## Automated checks

The GitHub Actions workflow `.github/workflows/booking-platform-tests.yml` runs the booking API regression tests and the frontend production build when changes are pushed to the demo branch.

# AI Web Knowledge Assistant

An AI-powered web knowledge assistant with an integrated demo venue booking platform. The application can ingest website content, organize it for retrieval, answer questions grounded in the ingested pages, and provide a role-based booking experience for customers, venue managers, and platform owners.

## Key features

### Website knowledge assistant
- Add websites and ingest their page content.
- Extract page content using HTTPX and Selenium-based browser rendering where required.
- Store website, page, ingestion, and access information in a SQLite database.
- Ask questions about ingested websites through the AI assistant, **Cookie**.
- View ingestion progress and website-related information in the application.
- Use Groq-powered responses when the API key is configured, with fallback handling for supported workflows.

### Demo venue booking platform
- Explore demo golf venues and restaurants.
- Search, filter, compare venues, and check available slots.
- Create and manage demo bookings, including eligible cancellations.
- Separate experiences for customer, venue manager, and platform owner.
- Venue managers can review venue bookings, analytics, and availability.
- Platform owners can review cross-venue booking information and analytics.
- Guided product tours and in-app notifications are available in the role-based workspace.
- Cookie can assist with venue discovery and booking-related questions using booking data.

> **Demo notice:** The booking platform uses synthetic/demo venue and reservation data. It does not process real payments.

## Technology stack

| Area | Technologies |
| --- | --- |
| Frontend | React 18, Vite, JavaScript, CSS |
| Backend | Python, FastAPI, Uvicorn |
| Database | SQLite, SQLAlchemy |
| Website access and extraction | HTTPX, Selenium, Beautiful Soup |
| AI responses | Groq (optional API key) |
| Testing | Python unittest and frontend production build |

## Repository structure

```text
AI-Web-Knowledge-Assistant/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI route modules
│   │   ├── core/         # Core application functionality
│   │   ├── database/     # SQLAlchemy engine and database setup
│   │   ├── models/       # SQLAlchemy models
│   │   ├── schemas/      # Request and response schemas
│   │   ├── services/     # Scraping, ingestion and assistant services
│   │   └── main.py       # FastAPI application entry point
│   ├── tests/            # Backend tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── App.jsx
│   │   └── styles.css
│   ├── package.json
│   └── vite.config.js
└── docs/
    └── DEMO_BOOKING_PLATFORM.md
```

## Prerequisites

- Python 3.10 or later
- Node.js and npm
- Git
- A Groq API key only if you want to enable Groq-powered responses

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/AkshayaPusarla/AI-Web-Knowledge-Assistant.git
cd AI-Web-Knowledge-Assistant
```

To use the current development branch:

```bash
git checkout feature/booking-ux-unification
```

### 2. Set up the backend

From the repository root:

**Windows (PowerShell)**

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**macOS / Linux**

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If you want Groq-powered responses, configure your Groq API key in the backend environment before starting the server. Keep API keys private and do not commit them to Git.

Start the API:

```bash
uvicorn app.main:app --reload
```

The backend runs at:

- API base: http://127.0.0.1:8000 (use `--port 8100` when running next to The Greeter; see docs/GREETER_INTEGRATION.md)
- Interactive API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

The application initializes its SQLite tables during backend startup. The default database URL is configured in `backend/app/database/database.py`.

### 3. Set up the frontend

Open a second terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally http://localhost:5173).

The Vite development server proxies `/api` requests to the backend at `http://127.0.0.1:8000` by default. To use another backend origin, set `VITE_BACKEND_ORIGIN` before starting Vite.

## Integration with The Greeter

A read-only, key-protected API (`/integration/v1`), extra demo golf clubs and spas with tee sheets, and port 8100 for side-by-side running are described in [`docs/GREETER_INTEGRATION.md`](docs/GREETER_INTEGRATION.md).

## Running tests

Run backend tests from the `backend` directory with the Python environment activated:

```bash
python -m unittest discover -s tests -v
```

Build the frontend for production from the `frontend` directory:

```bash
npm run build
```

## Demo booking documentation

For the detailed demo booking walkthrough, including customer, venue manager, and platform owner workflows, see:

[`docs/DEMO_BOOKING_PLATFORM.md`](docs/DEMO_BOOKING_PLATFORM.md)

## Important notes

- Website ingestion depends on the accessibility and structure of the target website. Some sites may block automated access or require JavaScript rendering.
- Respect website terms, robots.txt, rate limits, and applicable laws. The application should not be used to bypass CAPTCHAs, authentication, or paywalls.
- The booking platform is a demonstration environment. Do not use demo credentials or demo data as a production authentication or reservation system.
- Never commit `.env` files, API keys, database files, or other secrets.

## Contributing

1. Create or switch to an appropriate feature branch.
2. Make focused changes and add or update tests.
3. Run the backend tests and frontend build.
4. Open a pull request with a summary of the changes and test results.

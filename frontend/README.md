# VenueInsight AI — Frontend

React + Vite interface for the AI Web Knowledge Assistant.

## Requirements

- Node.js 18 or later
- npm
- The FastAPI backend running locally at `http://127.0.0.1:8000`

## Run locally

Open PowerShell in the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`).

The Vite development server proxies `/api/*` requests to the FastAPI backend and removes the `/api` prefix. The frontend therefore calls the existing backend routes without requiring a CORS change.

## Current screens

- Websites dashboard: loads registered websites and their pages, products, reviews and images from the existing API.
- Website details: overview, products/venues, reviews, pages and image gallery.
- Add Website: registers a URL and starts the existing ingestion endpoint.
- Sidebar navigation placeholders for Categories, AI Chatbot, Ingestion Jobs and Analytics.

## Current backend contract notes

The existing Website model currently exposes URL, domain, title, status and timestamps. Category, custom description and venue-level aggregate rating are not currently persisted by the backend. The UI does not fabricate those values. Review averages are calculated only from actual stored review ratings. Category management and the AI chat screen will be connected in follow-up implementation steps.

## Build

```powershell
npm run build
```

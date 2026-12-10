# New scraping features

## AI website category

Website ingestion now classifies the extracted page with Groq and stores:
- `websites.category`
- `websites.category_confidence`

Configure these environment variables in the backend environment:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Classification is optional: if the key is missing or the provider is unavailable, ingestion still completes and the category remains unchanged.

## Background ingestion and live progress

Start a job:

```http
POST /websites/{website_id}/ingest/start
```

The response includes `job_id`. Poll for progress:

```http
GET /websites/jobs/{job_id}/events?after_id=0
```

Use the returned `next_after_id` as the next request's `after_id`. Event payloads include page titles, headings, text previews, extracted image URLs, products, reviews, access method and counts. Poll until the job status is `completed` or `failed`.

Read job state:

```http
GET /websites/jobs/{job_id}
```

The existing synchronous `POST /websites/{website_id}/ingest` endpoint remains available for compatibility.

## Chrome behavior

Selenium now starts Chrome in headless mode for normal JavaScript rendering. If the page presents a country/region selection that requires a legitimate human action, the headless session is replaced with a visible browser for that interaction. CAPTCHA, login, access-denied and robots.txt restrictions are not bypassed.

## Restricted access explanations

The existing access-log endpoint now returns a `user_message` inside its diagnostic object:

```http
GET /websites/{website_id}/access-logs
```

The response explains why scraping stopped and what safe next action is appropriate.

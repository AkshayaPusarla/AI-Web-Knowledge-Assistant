# Ingestion and scraping features

## AI website categories

Website classification uses the configured Groq chat-completions API and stores the category and confidence on the website record. Classification is optional: if Groq is not configured or temporarily unavailable, the ingestion workflow continues without failing.

Configure the following in the backend environment when AI classification is required:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

## Background ingestion and progress events

Website ingestion runs as a background job. Existing endpoints continue to queue and refresh jobs:

- `POST /websites/{website_id}/ingest`
- `POST /websites/{website_id}/refresh`
- `GET /websites/ingestion-jobs/`
- `GET /websites/{website_id}/ingestion-jobs/latest`

Each job also exposes persisted progress events:

```http
GET /websites/jobs/{job_id}/events?after_id=0
```

Use the returned `next_after_id` as the next request's `after_id`. Events describe access checks, HTTPX/Selenium extraction, internal page crawling, persistence, and completion or failure. The Ingestion Jobs screen can expand a job to show its live activity timeline.

Progress events are stored in the `ingestion_events` SQLite table and are associated with the job and website.

## Scraping behavior and access restrictions

- HTTPX remains the first access method.
- Selenium is used only when the existing access manager determines that browser rendering is appropriate.
- robots.txt restrictions, authentication requirements, CAPTCHA pages, HTTP 403 and HTTP 429 responses are treated as access restrictions; the workflow does not attempt to bypass them.
- Internal links are crawled within the existing same-host and crawl-depth/page limits.
- A failure on an internal child page is recorded without automatically failing an otherwise successful root-page ingestion.

# Fictional Golf Demo Websites

These 12 fictional, locally hosted websites are provided for testing VenueInsight AI's scraper, database persistence, category classification and Cookie chat.

All names, locations, facilities, tee times, prices, ratings and reviews are synthetic. They are not real businesses or bookable tee times. The golf-course illustrations are generated locally as SVG files by the demo route; no third-party image service is required.

## Start the backend

From the repository's `backend` directory, activate the virtual environment and start FastAPI:

```powershell
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

Keep the backend running while adding the demo URLs to VenueInsight AI.

## Add these URLs one at a time or use the multi-URL form

Use the following local URLs (backend default port 8000):

1. `http://127.0.0.1:8000/demo-golf/fairway-escape/index.html`
2. `http://127.0.0.1:8000/demo-golf/green-valley/index.html`
3. `http://127.0.0.1:8000/demo-golf/eagle-ridge/index.html`
4. `http://127.0.0.1:8000/demo-golf/sunrise-links/index.html`
5. `http://127.0.0.1:8000/demo-golf/royal-oaks/index.html`
6. `http://127.0.0.1:8000/demo-golf/birdie-bay/index.html`
7. `http://127.0.0.1:8000/demo-golf/pinecrest/index.html`
8. `http://127.0.0.1:8000/demo-golf/desert-flag/index.html`
9. `http://127.0.0.1:8000/demo-golf/riverbend/index.html`
10. `http://127.0.0.1:8000/demo-golf/blue-heron/index.html`
11. `http://127.0.0.1:8000/demo-golf/meadowbrook/index.html`
12. `http://127.0.0.1:8000/demo-golf/copper-canyon/index.html`

The directory page is available at `http://127.0.0.1:8000/demo-golf/`.

## What each demo website contains

Each website has seven crawlable pages: home, course details, tee times/pricing, reviews, gallery, about/contact and FAQs. Pages link to one another on the same host. The HTML includes headings, descriptions, image tags with alt text, Schema.org structured data for the venue and individual review microdata.

The backend's `/robots.txt` explicitly allows the `/demo-golf/` paths for this local test collection.

## Suggested test questions for Cookie

- How many holes does this course have, and what is its par?
- What facilities are available?
- What tee times and sample prices are listed?
- What is the average player rating?
- Summarise the positive and negative review feedback.
- What is the cancellation policy?
- Does the website mention beginner coaching or club rentals?
- Compare the course details and green fees across two selected demo websites.

If a page, image, product/venue record or review is not extracted, inspect the corresponding ingestion job and saved page data. Do not assume the UI's page count alone proves every content type was extracted.

## Comparison data now included on every demo site

The 12 clubs deliberately have different profiles and trade-offs. Each has its own:
- Green fee and four tee-time slots with differing prices and availability statuses.
- City/state and nearby landmarks or transport hubs with approximate distances.
- Hole count and par (18-hole and 9-hole courses are represented).
- Aggregate rating, review count and four distinct written sample reviews.
- Cleanliness score out of 10 plus a site-specific cleanliness note.
- Facility list (for example, driving range, clubhouse, academy, rental clubs, resort stay).
- Overall availability guidance and a distinct cancellation policy.
- One hero image and three gallery images, all served locally as SVG illustrations with descriptive alt text.

The data is intentionally varied so that comparisons have meaningful winners and trade-offs. For example, the cheapest club is not also the highest-rated or cleanest club. Nearest-place distances are illustrative demo distances, not live routing estimates.

## Comparison prompts for Cookie

- Compare all clubs by green fee, rating and cleanliness.
- Which club has the lowest price for an 18-hole round?
- Which club has the highest cleanliness score? What does its review feedback say?
- Find 9-hole courses with available afternoon tee times.
- Which club is nearest to its listed airport or railway station?
- Compare cancellation policies for Fairway Escape and Royal Oaks.
- Which course has the most facilities?
- Which courses have limited morning availability?
- Compare the review strengths and complaints for Birdie Bay and Copper Canyon.
- Recommend a course balancing price, cleanliness, rating and availability. Explain the trade-offs.

All values remain fictional. Do not present these demo distances, slots, prices, ratings or reviews as live commercial information.

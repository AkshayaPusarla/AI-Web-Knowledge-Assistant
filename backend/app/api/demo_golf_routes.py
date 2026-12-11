"""Fictional, locally hosted golf websites for scraper and AI-chat testing.

All names, locations, prices, tee times and reviews are synthetic demo data.
The pages are deliberately server-rendered HTML with internal links and JSON-LD.
"""
from html import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response


router = APIRouter(tags=["Golf demo websites"])

SITES = [
    {"slug":"fairway-escape","name":"Fairway Escape Golf Club","city":"Hyderabad","state":"Telangana","course":"Lakeside Championship Course","holes":18,"par":72,"price":2400,"rating":4.7,"reviews":38,"feature":"A lake-side championship layout with a driving range and clubhouse."},
    {"slug":"green-valley","name":"Green Valley Golf Resort","city":"Bengaluru","state":"Karnataka","course":"Green Valley Resort Course","holes":18,"par":71,"price":3200,"rating":4.5,"reviews":52,"feature":"Rolling fairways, resort accommodation and a short-game practice zone."},
    {"slug":"eagle-ridge","name":"Eagle Ridge Golf","city":"Pune","state":"Maharashtra","course":"Eagle Ridge Signature","holes":18,"par":72,"price":2800,"rating":4.6,"reviews":44,"feature":"Elevated tees, wide landing areas and panoramic hill views."},
    {"slug":"sunrise-links","name":"Sunrise Links Club","city":"Chennai","state":"Tamil Nadu","course":"Sunrise Coastal Links","holes":9,"par":36,"price":1500,"rating":4.3,"reviews":21,"feature":"A friendly nine-hole course with early-morning tee times."},
    {"slug":"royal-oaks","name":"Royal Oaks Golf Estate","city":"Mysuru","state":"Karnataka","course":"Royal Oaks Estate Course","holes":18,"par":72,"price":3600,"rating":4.8,"reviews":67,"feature":"Mature oak-lined fairways, caddie service and premium practice facilities."},
    {"slug":"birdie-bay","name":"Birdie Bay Golf & Leisure","city":"Goa","state":"Goa","course":"Birdie Bay Resort Nine","holes":9,"par":35,"price":1900,"rating":4.2,"reviews":19,"feature":"A relaxed resort course with lessons and family-friendly facilities."},
    {"slug":"pinecrest","name":"Pinecrest Golf Park","city":"Ooty","state":"Tamil Nadu","course":"Pinecrest Highland Course","holes":18,"par":70,"price":2600,"rating":4.6,"reviews":31,"feature":"Cool-weather golf through pine-lined fairways and sloping greens."},
    {"slug":"desert-flag","name":"Desert Flag Golf Club","city":"Jaipur","state":"Rajasthan","course":"Desert Flag Championship","holes":18,"par":72,"price":3000,"rating":4.4,"reviews":28,"feature":"A desert-inspired course with water features and a floodlit range."},
    {"slug":"riverbend","name":"Riverbend Golf Society","city":"Kochi","state":"Kerala","course":"Riverbend Riverside Course","holes":18,"par":71,"price":2300,"rating":4.5,"reviews":35,"feature":"Riverside fairways, coaching clinics and a welcoming members' lounge."},
    {"slug":"blue-heron","name":"Blue Heron Golf Club","city":"Visakhapatnam","state":"Andhra Pradesh","course":"Blue Heron Bay Course","holes":18,"par":72,"price":2750,"rating":4.7,"reviews":41,"feature":"Sea-breeze views, practice greens and a modern clubhouse."},
    {"slug":"meadowbrook","name":"Meadowbrook Golf & Country Club","city":"Delhi","state":"Delhi","course":"Meadowbrook Parkland","holes":18,"par":72,"price":4100,"rating":4.6,"reviews":73,"feature":"A parkland layout with a pro shop, restaurant and golf academy."},
    {"slug":"copper-canyon","name":"Copper Canyon Golf Resort","city":"Nashik","state":"Maharashtra","course":"Copper Canyon Valley Course","holes":9,"par":36,"price":1700,"rating":4.1,"reviews":16,"feature":"A scenic nine-hole option with beginner packages and equipment rental."},
]

REVIEW_TEXTS = [
    ("Ananya Rao", 5, "The fairways were in lovely condition and the staff made check-in easy."),
    ("Rohan Mehta", 4, "Good pace of play and helpful caddies. The practice area was a bonus."),
    ("Priya Nair", 5, "Booked an early tee time and had a wonderful round. Will return."),
    ("Arjun Das", 3, "The course was enjoyable, although a few greens could use maintenance."),
]


def _svg(slug: str, variant: int = 0) -> str:
    # Original vector artwork: no remote image service or external image dependency.
    sky = ["#b9dce8", "#d9e7cf", "#f0d7a5", "#c7d9e8"][variant % 4]
    hill = ["#477d55", "#5b895b", "#39715b", "#6c8c55"][variant % 4]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 560" role="img" aria-label="Illustrated golf course at {escape(slug)}">
    <rect width="1200" height="560" fill="{sky}"/>
    <circle cx="980" cy="105" r="58" fill="#fff0b8"/>
    <path d="M0 330 Q220 170 430 320 T850 300 T1200 270 V560 H0Z" fill="{hill}"/>
    <path d="M0 410 Q260 290 520 420 T1000 380 T1200 390 V560 H0Z" fill="#2f684b"/>
    <path d="M420 560 Q530 430 610 390 Q710 360 820 410 Q900 455 1000 560Z" fill="#c5b77c"/>
    <path d="M0 470 Q170 420 300 470 T520 470" fill="none" stroke="#e6d99f" stroke-width="10"/>
    <rect x="735" y="245" width="8" height="155" fill="#f8f8f3"/>
    <path d="M743 248 L850 278 L743 310Z" fill="#d74d42"/>
    <ellipse cx="780" cy="420" rx="92" ry="22" fill="#8dbb78"/>
    <text x="52" y="78" font-family="Arial,sans-serif" font-size="28" fill="#173c35">DEMO GOLF • {escape(slug.upper())}</text>
    </svg>"""


def _page(site: dict, page: str) -> str:
    name = escape(site["name"])
    slug = site["slug"]
    title = escape(site["course"])
    city = escape(site["city"])
    feature = escape(site["feature"])
    links = [
        ("index.html", "Home"), ("course.html", "Course details"),
        ("tee-times.html", "Tee times & pricing"), ("reviews.html", "Player reviews"),
        ("gallery.html", "Photo gallery"), ("about.html", "About & contact"),
        ("faq.html", "FAQs"),
    ]
    nav = " ".join(f'<a href="/demo-golf/{slug}/{href}">{label}</a>' for href, label in links)
    reviews = "".join(
        f'<article class="review" itemscope itemtype="https://schema.org/Review"><h3 itemprop="author">{escape(person)}</h3><p><span itemprop="reviewRating" itemscope itemtype="https://schema.org/Rating"><meta itemprop="ratingValue" content="{rating}">{rating}/5 stars</span></p><p itemprop="reviewBody">{escape(body)}</p></article>'
        for person, rating, body in REVIEW_TEXTS
    )
    common_head = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{name} | {escape(page.replace('.html','').replace('-',' ').title())}</title>
    <meta name="description" content="{feature} Golf course, tee times, facilities and player reviews in {city}.">
    <script type="application/ld+json">{{
      "@context":"https://schema.org","@type":"SportsActivityLocation","name":"{name}",
      "address":{{"@type":"PostalAddress","addressLocality":"{city}","addressRegion":"{escape(site['state'])}","addressCountry":"IN"}},
      "aggregateRating":{{"@type":"AggregateRating","ratingValue":"{site['rating']}","reviewCount":"{site['reviews']}"}}
    }}</script>
    <style>
    *{{box-sizing:border-box}}body{{margin:0;background:#f3f7f4;color:#20382d;font:16px Arial,sans-serif;line-height:1.6}}
    header{{background:#174b3a;color:white;padding:24px max(5%,calc((100% - 1100px)/2))}}header h1{{margin:0}}
    nav{{display:flex;gap:18px;flex-wrap:wrap;background:#e1eee5;padding:14px max(5%,calc((100% - 1100px)/2))}}
    nav a{{color:#174b3a;font-weight:bold}}main{{max-width:1100px;margin:28px auto;padding:0 22px}}
    .hero{{background:white;border-radius:16px;overflow:hidden;box-shadow:0 4px 18px #193b2915}}
    .hero img{{width:100%;height:320px;object-fit:cover;display:block}}.pad{{padding:22px}}
    .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}}
    article,.panel{{background:white;border:1px solid #d9e5dc;border-radius:12px;padding:18px;margin:12px 0}}
    .pill{{display:inline-block;background:#e1eee5;padding:5px 10px;border-radius:20px}}
    footer{{padding:24px;text-align:center;color:#62756a}}a{{color:#176b56}}
    </style></head><body><header><h1>{name}</h1><p>{title} · {city}, India</p><span class="pill">Fictional demo website — test data only</span></header>
    <nav>{nav}</nav><main>"""
    footer = f"""</main><footer>© 2026 {name} · Fictional demo data for VenueInsight AI testing.</footer></body></html>"""
    hero = f'<section class="hero"><img src="/demo-golf/assets/{slug}-hero.svg" alt="Illustrated golf course at {name}"><div class="pad"><h2>{title}</h2><p>{feature}</p></div></section>'
    if page in ("", "index.html"):
        body = hero + f"""<section class="grid">
        <article><h2>Course at a glance</h2><p>{site['holes']} holes · Par {site['par']} · {city}</p></article>
        <article><h2>Player rating</h2><p>{site['rating']} out of 5 from {site['reviews']} demo reviews</p></article>
        <article><h2>Green fee</h2><p>From ₹{site['price']:,} per player</p></article></section>
        <section class="panel"><h2>Welcome to {name}</h2><p>{feature} Our golf team offers tee-time reservations, equipment assistance, beginner coaching and a comfortable clubhouse experience. Explore the course, compare sample tee times and read player feedback.</p><p><a href="tee-times.html">View available tee times</a> · <a href="reviews.html">Read player reviews</a></p></section>{reviews}"""
    elif page == "course.html":
        body = hero + f"""<section class="panel"><h2>Course information</h2><p>{title} is an {site['holes']}-hole, par {site['par']} layout in {city}, {escape(site['state'])}. {feature}</p>
        <ul><li>Course type: Parkland and resort-style golf</li><li>Holes: {site['holes']}</li><li>Par: {site['par']}</li><li>Practice: Driving range and putting green</li><li>Facilities: Clubhouse, changing rooms, pro shop and refreshments</li><li>Dress code: Collared golf shirt and golf shoes recommended</li></ul></section>"""
    elif page == "tee-times.html":
        slots = [("06:30 AM","₹"+format(site["price"],","),"Available"),("07:10 AM","₹"+format(site["price"]+300,","),"Available"),("08:20 AM","₹"+format(site["price"]+500,","),"Limited"),("03:10 PM","₹"+format(max(900,site["price"]-300),","),"Available")]
        body = hero + '<section class="panel"><h2>Sample tee-time availability</h2><p>These are fictional slots for scraper testing, not real reservations.</p><table><tr><th>Time</th><th>Green fee</th><th>Status</th></tr>' + "".join(f"<tr><td>{t}</td><td>{price}</td><td>{status}</td></tr>" for t,price,status in slots) + '</table><p>Booking policy: Arrive 20 minutes before your tee time. Cancellations are accepted up to 24 hours before play in this demo.</p></section>'
    elif page == "reviews.html":
        body = hero + f'<section class="panel"><h2>Player reviews</h2><p>Sample feedback from fictional golfers. Aggregate score: {site["rating"]}/5 based on {site["reviews"]} demo reviews.</p>{reviews}</section>'
    elif page == "gallery.html":
        body = hero + '<section class="panel"><h2>Course gallery</h2><div class="grid">' + "".join(f'<article><img style="width:100%;border-radius:8px" src="/demo-golf/assets/{slug}-{i}.svg" alt="Golf course view {i} at {name}"><p>Course view {i}</p></article>' for i in range(1,4)) + '</div></section>'
    elif page == "about.html":
        body = hero + f'<section class="panel"><h2>About the club</h2><p>{name} is a fictional golf destination created for website-ingestion and AI-chat testing. Our sample team supports golfers of different experience levels.</p><h3>Contact</h3><p>Email: hello@{slug}.demo.test</p><p>Phone: +91 90000 12345 (fictional)</p><p>Location: {city}, {escape(site["state"])}, India (fictional listing)</p></section>'
    elif page == "faq.html":
        body = hero + '<section class="panel"><h2>Frequently asked questions</h2><h3>Can beginners play?</h3><p>Yes. Beginner coaching and introductory sessions are available in this demo.</p><h3>Can I rent clubs?</h3><p>Rental clubs are available subject to sample availability.</p><h3>How early should I arrive?</h3><p>Please arrive 20 minutes before your tee time.</p><h3>Are the prices real?</h3><p>No. All prices and availability are fictional test data.</p></section>'
    else:
        raise HTTPException(status_code=404, detail="Demo page not found.")
    return common_head + body + footer


@router.get("/robots.txt", include_in_schema=False)
def demo_robots():
    return Response("User-agent: *\nAllow: /demo-golf/\nDisallow: /docs\n", media_type="text/plain")


@router.get("/demo-golf/", response_class=HTMLResponse)
def demo_directory():
    items = "".join(f'<li><a href="/demo-golf/{s["slug"]}/index.html">{escape(s["name"])}</a> — {escape(s["city"])}, {s["holes"]} holes</li>' for s in SITES)
    return HTMLResponse(f'<!doctype html><html><head><title>Golf Demo Directory</title></head><body><h1>VenueInsight AI — Golf Demo Websites</h1><p>All entries are fictional test websites.</p><ol>{items}</ol></body></html>')


@router.get("/demo-golf/assets/{image_name}", include_in_schema=False)
def demo_image(image_name: str):
    if not image_name.endswith(".svg"):
        raise HTTPException(status_code=404, detail="Image not found.")
    slug = image_name[:-4].rsplit("-", 1)[0] if image_name[:-4].rsplit("-", 1)[-1].isdigit() else image_name[:-9]
    if slug not in {site["slug"] for site in SITES}:
        raise HTTPException(status_code=404, detail="Image not found.")
    variant = int(image_name[:-4].rsplit("-", 1)[-1]) if image_name[:-4].rsplit("-", 1)[-1].isdigit() else 0
    return Response(_svg(slug, variant), media_type="image/svg+xml")


@router.get("/demo-golf/{slug}/", response_class=HTMLResponse)
@router.get("/demo-golf/{slug}/{page}", response_class=HTMLResponse)
def demo_site(slug: str, page: str = "index.html"):
    site = next((item for item in SITES if item["slug"] == slug), None)
    if site is None:
        raise HTTPException(status_code=404, detail="Demo golf website not found.")
    return HTMLResponse(_page(site, page))

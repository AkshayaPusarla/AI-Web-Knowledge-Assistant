"""Fictional, locally hosted golf websites for scraper and AI-chat testing.

All names, locations, prices, tee times and reviews are synthetic demo data.
The pages are deliberately server-rendered HTML with internal links and JSON-LD.
"""
from html import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response


router = APIRouter(tags=["Golf demo websites"])

SITES = [
    {"slug":"fairway-escape","name":"Fairway Escape Golf Club","city":"Hyderabad","state":"Telangana","course":"Lakeside Championship Course","holes":18,"par":72,"price":2400,"rating":4.7,"reviews":38,"feature":"A lake-side championship layout with a driving range and clubhouse.","cleanliness":9.2,"cleanliness_note":"Very clean locker rooms and well-maintained washrooms; bins are available beside each tee.","facilities":["Driving range","Putting green","Clubhouse restaurant","Locker rooms","Pro shop","Caddie service","Club rental","Golf lessons"],"nearest":[("HITEC City Metro","4.2 km"),("Shamshabad Airport","32 km"),("Lakeview Business Hotel","1.1 km")],"availability":"High on weekdays; limited morning slots on weekends.","slots":[("06:10 AM",2400, "Available"),("07:00 AM",2600,"Available"),("08:20 AM",2900,"Limited"),("03:10 PM",2100,"Available")],"cancellation":"Full refund up to 24 hours before tee-off; 50% refund within 12–24 hours; no refund under 12 hours.","reviews_data":[("Ananya Rao",5,"Beautiful lake views and spotless locker rooms. The morning tee time started on schedule."),("Rohan Mehta",5,"Excellent greens, helpful caddies and a very smooth booking process."),("Priya Nair",4,"Great facilities. The restaurant was busy after the round."),("Arjun Das",3,"Course was good, but weekend slots fill quickly.")]},
    {"slug":"green-valley","name":"Green Valley Golf Resort","city":"Bengaluru","state":"Karnataka","course":"Green Valley Resort Course","holes":18,"par":71,"price":3200,"rating":4.5,"reviews":52,"feature":"Rolling fairways, resort accommodation and a short-game practice zone.","cleanliness":8.6,"cleanliness_note":"Guest rooms and clubhouse are clean; a few high-traffic paths need more frequent attention.","facilities":["Resort stay","Spa","Short-game practice area","Clubhouse","Restaurant","Locker rooms","Golf cart rental"],"nearest":[("Bengaluru International Airport","38 km"),("Yelahanka Railway Station","9 km"),("Green Valley Resort","on site")],"availability":"Moderate; resort guests receive priority for selected morning slots.","slots":[("06:30 AM",3200,"Available"),("07:30 AM",3500,"Limited"),("09:00 AM",3300,"Available"),("02:40 PM",2800,"Available")],"cancellation":"Free cancellation up to 48 hours before play; 25% fee within 24–48 hours; non-refundable within 24 hours.","reviews_data":[("Meera Shah",5,"The resort stay and golf package were convenient. Grounds were lovely."),("Karan Rao",4,"Good course and food. Some paths near the clubhouse could be cleaner."),("Nikhil Sen",4,"Loved the practice zone; weekend tee times need advance booking."),("Sara Thomas",3,"A little expensive, but the stay package made it worthwhile.")]},
    {"slug":"eagle-ridge","name":"Eagle Ridge Golf","city":"Pune","state":"Maharashtra","course":"Eagle Ridge Signature","holes":18,"par":72,"price":2800,"rating":4.6,"reviews":44,"feature":"Elevated tees, wide landing areas and panoramic hill views.","cleanliness":9.0,"cleanliness_note":"Course, practice bays and dining areas are consistently tidy.","facilities":["Hilltop clubhouse","Driving range","Putting green","Caddie service","Pro shop","Golf cart rental","Coaching academy"],"nearest":[("Pune Airport","24 km"),("Hinjawadi IT Park","12 km"),("Eagle Ridge Lodge","0.5 km")],"availability":"Good weekday availability; weekend afternoons are usually open.","slots":[("06:00 AM",2800,"Available"),("07:40 AM",3000,"Available"),("10:00 AM",2700,"Available"),("04:00 PM",2500,"Available")],"cancellation":"Full refund up to 36 hours before play; 50% refund from 12 to 36 hours; no refund inside 12 hours.","reviews_data":[("Dev Malhotra",5,"The hill views are incredible and the course is in excellent condition."),("Isha Kulkarni",5,"Staff were friendly and the caddie gave useful course advice."),("Vikram Joshi",4,"Great value for the facilities. The access road gets busy."),("Neha Patil",3,"Some uphill walks are tiring; a golf cart helps.")]},
    {"slug":"sunrise-links","name":"Sunrise Links Club","city":"Chennai","state":"Tamil Nadu","course":"Sunrise Coastal Links","holes":9,"par":36,"price":1500,"rating":4.3,"reviews":21,"feature":"A friendly nine-hole course with early-morning tee times.","cleanliness":8.1,"cleanliness_note":"Fairways are tidy, but washrooms can be crowded during morning coaching sessions.","facilities":["Nine-hole course","Beginner lessons","Club rental","Putting area","Snack kiosk","Changing rooms"],"nearest":[("Chennai International Airport","16 km"),("ECR Bus Stop","1.4 km"),("Coastal Bay Hotel","2 km")],"availability":"High availability most days, especially after 11 AM.","slots":[("05:50 AM",1500,"Limited"),("07:00 AM",1600,"Available"),("11:30 AM",1300,"Available"),("03:30 PM",1400,"Available")],"cancellation":"Cancel up to 12 hours before play for a full refund; later cancellations are non-refundable.","reviews_data":[("Lakshmi Iyer",5,"Perfect place for beginners and a quick nine holes before work."),("Sanjay Kumar",4,"Affordable and friendly coaches. Washrooms were crowded."),("Mohan Ravi",4,"Easy to get a slot in the afternoon."),("Divya Menon",2,"The course is fun, but facilities feel basic.")]},
    {"slug":"royal-oaks","name":"Royal Oaks Golf Estate","city":"Mysuru","state":"Karnataka","course":"Royal Oaks Estate Course","holes":18,"par":72,"price":3600,"rating":4.8,"reviews":67,"feature":"Mature oak-lined fairways, caddie service and premium practice facilities.","cleanliness":9.7,"cleanliness_note":"Premium housekeeping standards across greens, clubhouse, locker rooms and dining spaces.","facilities":["Championship course","Premium clubhouse","Fine dining","Spa","Caddie service","Valet parking","Pro shop","Golf academy","Club rental"],"nearest":[("Mysuru Palace","8 km"),("Mysuru Junction","6.5 km"),("Mysuru Airport","14 km")],"availability":"Limited weekend availability; advance reservations strongly recommended.","slots":[("06:00 AM",3600,"Limited"),("06:50 AM",3900,"Limited"),("12:20 PM",3500,"Available"),("03:00 PM",3400,"Available")],"cancellation":"Full refund up to 72 hours before play; 50% refund from 24 to 72 hours; no refund within 24 hours.","reviews_data":[("Aditi Rao",5,"Immaculate greens and outstanding service from arrival to finish."),("Rahul Bhat",5,"Premium experience. The clubhouse and locker rooms are exceptionally clean."),("Farah Khan",5,"Worth booking ahead. The caddies know the course very well."),("Joseph Mathew",4,"Excellent course, though premium weekend rates are high.")]},
    {"slug":"birdie-bay","name":"Birdie Bay Golf & Leisure","city":"Goa","state":"Goa","course":"Birdie Bay Resort Nine","holes":9,"par":35,"price":1900,"rating":4.2,"reviews":19,"feature":"A relaxed resort course with lessons and family-friendly facilities.","cleanliness":8.4,"cleanliness_note":"Resort and pool areas are clean; sand can collect around the coastal practice bays.","facilities":["Nine-hole resort course","Swimming pool","Family restaurant","Beginner lessons","Club rental","Beach shuttle","Changing rooms"],"nearest":[("Dabolim Airport","19 km"),("Calangute Beach","3 km"),("Birdie Bay Resort","on site")],"availability":"High outside holiday periods; holiday weekends book out early.","slots":[("06:20 AM",1900,"Available"),("08:10 AM",2100,"Available"),("01:30 PM",1800,"Available"),("04:10 PM",2000,"Limited")],"cancellation":"Full refund up to 24 hours before play; 50% refund within 24 hours; weather cancellations are rescheduled.","reviews_data":[("Tara D'Souza",5,"A relaxed holiday round and a lovely family restaurant."),("Neil Fernandes",4,"Good beginner option. Beach shuttle was very useful."),("Pooja Shah",3,"Fun course, though the practice bays could be cleaner."),("Aman Gill",3,"Holiday weekend availability was limited.")]},
    {"slug":"pinecrest","name":"Pinecrest Golf Park","city":"Ooty","state":"Tamil Nadu","course":"Pinecrest Highland Course","holes":18,"par":70,"price":2600,"rating":4.6,"reviews":31,"feature":"Cool-weather golf through pine-lined fairways and sloping greens.","cleanliness":9.1,"cleanliness_note":"Clean course paths and clubhouse; wet-weather shoe cleaning stations are provided.","facilities":["Highland course","Clubhouse fireplace lounge","Equipment rental","Caddie service","Putting green","Cafe","Changing rooms"],"nearest":[("Ooty Bus Stand","5 km"),("Coimbatore Airport","88 km"),("Pinecrest Hill Lodge","1 km")],"availability":"Weather dependent; morning fog can delay the first tee times.","slots":[("07:30 AM",2600,"Weather check"),("08:40 AM",2700,"Available"),("11:00 AM",2500,"Available"),("02:00 PM",2300,"Available")],"cancellation":"Full refund for course closure due to weather; otherwise free cancellation up to 24 hours before play.","reviews_data":[("Ritu Kapoor",5,"Beautiful highland scenery and very clean facilities."),("Adil Khan",5,"A unique course. The staff handled the fog delay well."),("Suresh Nair",4,"Great greens, but bring warm clothing for early slots."),("Maya Thomas",3,"Travel distance is long, but the setting is worth it.")]},
    {"slug":"desert-flag","name":"Desert Flag Golf Club","city":"Jaipur","state":"Rajasthan","course":"Desert Flag Championship","holes":18,"par":72,"price":3000,"rating":4.4,"reviews":28,"feature":"A desert-inspired course with water features and a floodlit range.","cleanliness":8.8,"cleanliness_note":"Well-kept greens and clubhouse; outdoor seating requires frequent dust cleaning.","facilities":["Floodlit driving range","Water-feature course","Clubhouse","Pro shop","Night practice","Golf carts","Restaurant"],"nearest":[("Jaipur International Airport","15 km"),("Amber Fort","11 km"),("Jaipur Junction","9 km")],"availability":"Late afternoon and evening practice slots are popular and may be limited.","slots":[("06:15 AM",3000,"Available"),("08:00 AM",3200,"Available"),("05:30 PM",2800,"Limited"),("06:30 PM",2600,"Available")],"cancellation":"Full refund up to 24 hours before play; no refund for missed tee times.","reviews_data":[("Kabir Singh",5,"The floodlit range is a great feature for evening practice."),("Nisha Jain",4,"Interesting layout and good clubhouse. Outdoor tables were dusty."),("Ravi Sethi",4,"Good value and easy airport access."),("Simran Kaur",3,"Evening slots are popular, so book early.")]},
    {"slug":"riverbend","name":"Riverbend Golf Society","city":"Kochi","state":"Kerala","course":"Riverbend Riverside Course","holes":18,"par":71,"price":2300,"rating":4.5,"reviews":35,"feature":"Riverside fairways, coaching clinics and a welcoming members' lounge.","cleanliness":8.9,"cleanliness_note":"Clubhouse and dining areas are clean; riverside paths are maintained after rain.","facilities":["Riverside course","Coaching clinics","Members lounge","Driving range","Club rental","Restaurant","Locker rooms"],"nearest":[("Cochin International Airport","27 km"),("Aluva Metro Station","8 km"),("Riverbend Guest House","0.8 km")],"availability":"Good weekday availability; heavy rain can temporarily close riverside holes.","slots":[("06:10 AM",2300,"Available"),("07:20 AM",2500,"Available"),("10:30 AM",2200,"Available"),("03:20 PM",2000,"Rain check")],"cancellation":"Full refund for weather closure; otherwise cancel at least 18 hours before play for a full refund.","reviews_data":[("Anil Varma",5,"Friendly coaching team and beautiful riverside holes."),("Sneha Pillai",4,"Good facilities. Staff were quick to clear paths after rain."),("George Mathew",4,"Fair pricing and a welcoming members lounge."),("Megha Das",3,"Rain affected our afternoon round, but staff communicated well.")]},
    {"slug":"blue-heron","name":"Blue Heron Golf Club","city":"Visakhapatnam","state":"Andhra Pradesh","course":"Blue Heron Bay Course","holes":18,"par":72,"price":2750,"rating":4.7,"reviews":41,"feature":"Sea-breeze views, practice greens and a modern clubhouse.","cleanliness":9.3,"cleanliness_note":"Excellent clubhouse hygiene and regularly maintained coastal course paths.","facilities":["Bay-view course","Driving range","Putting green","Modern clubhouse","Restaurant","Pro shop","Club rental","Golf carts"],"nearest":[("Visakhapatnam Airport","12 km"),("RK Beach","7 km"),("MVP Colony Bus Stop","2.5 km")],"availability":"Moderate; coastal wind conditions may affect selected tee times.","slots":[("06:00 AM",2750,"Available"),("07:15 AM",2900,"Available"),("09:30 AM",2800,"Wind check"),("03:45 PM",2500,"Available")],"cancellation":"Full refund up to 24 hours before play; weather-related closures receive a full refund or rebooking.","reviews_data":[("Kavya Reddy",5,"The bay views are beautiful and the facilities are very clean."),("Siddharth Rao",5,"Great course condition and quick check-in."),("Manoj Kumar",4,"Wind picked up during our round, but staff were helpful."),("Tanya Paul",3,"Good experience, although the pro shop had limited stock.")]},
    {"slug":"meadowbrook","name":"Meadowbrook Golf & Country Club","city":"Delhi","state":"Delhi","course":"Meadowbrook Parkland","holes":18,"par":72,"price":4100,"rating":4.6,"reviews":73,"feature":"A parkland layout with a pro shop, restaurant and golf academy.","cleanliness":9.0,"cleanliness_note":"Daily clubhouse cleaning and well-maintained changing rooms; peak-hour dining can get crowded.","facilities":["Parkland championship course","Golf academy","Restaurant","Pro shop","Gym","Locker rooms","Caddie service","Valet parking"],"nearest":[("Indira Gandhi International Airport","18 km"),("New Delhi Railway Station","14 km"),("Central Business District","5 km")],"availability":"Busy on weekends and corporate-event days; weekday afternoons have better availability.","slots":[("06:30 AM",4100,"Limited"),("07:40 AM",4300,"Limited"),("01:10 PM",3900,"Available"),("03:30 PM",3800,"Available")],"cancellation":"Full refund up to 48 hours before play; 50% refund within 24–48 hours; no refund within 24 hours.","reviews_data":[("Rakesh Suri",5,"Excellent academy and well-kept parkland course."),("Ira Malhotra",5,"Professional staff and clean locker rooms."),("Dev Arora",4,"Great corporate venue, but weekends are crowded."),("Nitin Khanna",3,"Premium pricing and busy dining area during events.")]},
    {"slug":"copper-canyon","name":"Copper Canyon Golf Resort","city":"Nashik","state":"Maharashtra","course":"Copper Canyon Valley Course","holes":9,"par":36,"price":1700,"rating":4.1,"reviews":16,"feature":"A scenic nine-hole option with beginner packages and equipment rental.","cleanliness":7.8,"cleanliness_note":"Course is playable and scenic; washrooms and rental storage need more frequent cleaning.","facilities":["Nine-hole valley course","Beginner packages","Club rental","Putting green","Small cafe","Changing rooms"],"nearest":[("Nashik Road Railway Station","13 km"),("Nashik Airport","24 km"),("Valley View Inn","2 km")],"availability":"Usually easy to book, with the most choice on weekday afternoons.","slots":[("06:40 AM",1700,"Available"),("08:30 AM",1800,"Available"),("12:40 PM",1500,"Available"),("03:20 PM",1600,"Available")],"cancellation":"Full refund up to 12 hours before play; 50% refund within 12 hours; no refund for no-shows.","reviews_data":[("Omkar Patil",4,"Affordable beginner course with nice valley scenery."),("Priti Deshmukh",4,"Easy booking and helpful rental staff."),("Sameer Kulkarni",3,"Good value, but washrooms need better cleaning."),("Asha Rao",2,"Basic facilities and limited food options.")]},
]

def _greeter_sites() -> list[dict]:
    """Public-style websites for the clubs The Greeter works with. All fictional. Their sample tee times are
    deliberately a static snapshot: a scraped page, which is not the same as the live tee sheet."""
    from app.services.tee_sheet import GOLF
    symbols = {"USD": "$", "GBP": "£", "AED": "AED ", "CAD": "CA$", "AUD": "A$", "EUR": "€"}
    countries = {"California": ("USA", "US"), "Colorado": ("USA", "US"), "Florida": ("USA", "US"), "Texas": ("USA", "US"), "Hawaii": ("USA", "US"),
                 "Scotland": ("United Kingdom", "GB"), "Maine": ("USA", "US"), "New York": ("USA", "US"), "Arizona": ("USA", "US"), "Andalusia": ("Spain", "ES"), "Mendoza": ("Argentina", "AR"), "Dubai": ("United Arab Emirates", "AE"), "Ontario": ("Canada", "CA"), "New South Wales": ("Australia", "AU"), "Virginia": ("USA", "US"), "Illinois": ("USA", "US")}
    out = []
    for i, g in enumerate(GOLF):
        country, cc = countries[g["region"]]
        base = g["price"]
        out.append({
            "slug": g["slug"], "name": g["name"], "city": g["city"], "state": g["region"], "course": f"{g['name']} Course", "holes": g["holes"], "par": g["par"],
            "price": base, "rating": g["rating"], "reviews": 18 + i * 7, "country": country, "cc": cc, "sym": symbols[g["cur"]],
            "feature": g["rules"].get("access") or g["rules"].get("ballot") or g["rules"].get("walk_up") or f"A {g['holes']}-hole course, {g['transport'].lower()}.",
            "cleanliness": round(8.2 + (i % 7) * 0.2, 1), "cleanliness_note": "Well-kept clubhouse and locker rooms (fictional note).",
            "facilities": ["Driving range", "Putting green", "Pro shop", "Clubhouse"] + (["Club rental"] if i % 2 == 0 else []),
            "nearest": [(g["transport"], f"{g['km']} km from the resort")],
            "availability": "Sample snapshot only. Check the club's live tee sheet before planning.",
            "slots": [("07:30 AM", base, "Available"), ("09:10 AM", round(base * 1.15), "Limited"), ("11:00 AM", round(base * 1.1), "Available"), ("02:30 PM", round(base * 0.8), "Available")],
            "cancellation": g["rules"]["cancellation"],
            "reviews_data": [("Demo golfer", 5, "Well-kept course and a friendly pro shop."), ("Demo guest", 4, "Good value; the morning tee times go first."), ("Demo visitor", 3, "Lovely layout, but the pace of play was slow.")],
        })
    return out


SITES = SITES + _greeter_sites()

PHOTO_URLS = {
    "fairway-escape": [
        "https://images.unsplash.com/photo-1671904942522-8e2a0dbb709f?auto=format&fit=crop&w=1600&q=85",
        "Robert Ruggiero · Unsplash"
    ],
    "green-valley": [
        "https://images.unsplash.com/photo-1724280984306-e94ad29d092a?auto=format&fit=crop&w=1600&q=85",
        "Logan Voss · Unsplash"
    ],
    "eagle-ridge": [
        "https://images.unsplash.com/photo-1699394426296-9c549c27fcaf?auto=format&fit=crop&w=1600&q=85",
        "Cristina Anne Costello · Unsplash"
    ],
    "sunrise-links": [
        "https://images.unsplash.com/photo-1742498626135-67a7d3501eff?auto=format&fit=crop&w=1600&q=85",
        "Keith Tanner · Unsplash"
    ],
    "royal-oaks": [
        "https://images.unsplash.com/photo-1722452848316-c6c26ebeeb09?auto=format&fit=crop&w=1600&q=85",
        "Maksim Shutov · Unsplash"
    ],
    "birdie-bay": [
        "https://images.unsplash.com/photo-1677138055562-483b824b6348?auto=format&fit=crop&w=1600&q=85",
        "Frugal Flyer · Unsplash"
    ],
    "pinecrest": [
        "https://images.unsplash.com/photo-1768659117444-31950a4b7894?auto=format&fit=crop&w=1600&q=85",
        "You Le · Unsplash"
    ],
    "desert-flag": [
        "https://images.unsplash.com/photo-1716464968470-c2162dd998e4?auto=format&fit=crop&w=1600&q=85",
        "Tom Schaeffer · Unsplash"
    ],
    "riverbend": [
        "https://images.unsplash.com/photo-1687730824562-bcee4645bd15?auto=format&fit=crop&w=1600&q=85",
        "Steven Van Elk · Unsplash"
    ],
    "blue-heron": [
        "https://images.unsplash.com/photo-1739558454008-ee884bde6bc9?auto=format&fit=crop&w=1600&q=85",
        "Caleb Bennetts · Unsplash"
    ],
    "meadowbrook": [
        "https://images.unsplash.com/photo-1783095260961-b85d8cee49ef?auto=format&fit=crop&w=1600&q=85",
        "Joseph Malone · Unsplash"
    ],
    "copper-canyon": [
        "https://images.unsplash.com/photo-1742498626081-a64f9677f468?auto=format&fit=crop&w=1600&q=85",
        "Keith Tanner · Unsplash"
    ]
}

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
        for person, rating, body in site["reviews_data"]
    )
    common_head = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{name} | {escape(page.replace('.html','').replace('-',' ').title())}</title>
    <meta name="description" content="{feature} Golf course, tee times, facilities and player reviews in {city}.">
    <script type="application/ld+json">{{
      "@context":"https://schema.org","@type":"SportsActivityLocation","name":"{name}",
      "address":{{"@type":"PostalAddress","addressLocality":"{city}","addressRegion":"{escape(site['state'])}","addressCountry":"{escape(site.get('cc', 'IN'))}"}},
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
    </style></head><body><header><h1>{name}</h1><p>{title} · {city}, {escape(site.get('country', 'India'))}</p><span class="pill">Fictional demo website — test data only</span></header>
    <nav>{nav}</nav><main>"""
    footer = f"""</main><footer>© 2026 {name} · Fictional demo data for VenueInsight AI testing.</footer></body></html>"""
    hero_image = (PHOTO_URLS.get(slug) or PHOTO_URLS["fairway-escape"])[0]
    hero = f'<section class="hero"><img src="{hero_image}" alt="Representative photographic golf-course landscape for {name}"><div class="pad"><h2>{title}</h2><p>{feature}</p><small>Representative course photography · Unsplash</small></div></section>'
    if page in ("", "index.html"):
        body = hero + f"""<section class="grid">
        <article><h2>Course at a glance</h2><p>{site['holes']} holes · Par {site['par']} · {city}</p></article>
        <article><h2>Player rating</h2><p>{site['rating']} out of 5 from {site['reviews']} demo reviews</p></article>
        <article><h2>Green fee</h2><p>From {site.get('sym', '₹')}{site['price']:,} per player</p></article>
        <article><h2>Cleanliness</h2><p>{site['cleanliness']}/10 guest cleanliness score</p></article></section>
        <section class="panel"><h2>Welcome to {name}</h2><p>{feature} Compare course size, rates, cleanliness, facilities, nearby landmarks, tee-time availability and cancellation terms across our fictional demo clubs.</p><p><a href="course.html">Course & facilities</a> · <a href="tee-times.html">View tee times</a> · <a href="reviews.html">Read reviews</a></p></section>{reviews}"""
    elif page == "course.html":
        body = hero + f"""<section class="panel"><h2>Course information</h2><p>{title} is an {site['holes']}-hole, par {site['par']} layout in {city}, {escape(site['state'])}. {feature}</p>
        <ul><li>Course type: {escape(site['feature'])}</li><li>Holes: {site['holes']}</li><li>Par: {site['par']}</li><li>Green fee from: {site.get('sym', '₹')}{site['price']:,} per player</li><li>Cleanliness score: {site['cleanliness']}/10</li><li>Cleanliness details: {escape(site['cleanliness_note'])}</li><li>Facilities: {escape(', '.join(site['facilities']))}</li><li>Dress code: Collared golf shirt and golf shoes recommended</li></ul></section>
        <section class="panel"><h2>Nearby places and distances</h2><ul>{''.join(f'<li>{escape(place)} — {escape(distance)}</li>' for place, distance in site['nearest'])}</ul></section>"""
    elif page == "tee-times.html":
        slots = site["slots"]
        body = hero + '<section class="panel"><h2>Sample tee-time availability</h2><p>Fictional schedule for scraper testing; not real reservations. Availability can vary by day.</p><p><strong>Overall availability:</strong> ' + escape(site["availability"]) + '</p><table><tr><th>Time</th><th>Green fee</th><th>Status</th></tr>' + "".join(f"<tr><td>{t}</td><td>₹{price:,}</td><td>{status}</td></tr>" for t,price,status in slots) + '</table><h3>Cancellation policy</h3><p>' + escape(site["cancellation"]) + '</p><p>Booking note: Arrive 20 minutes before your tee time. All slots and prices are fictional demo data.</p></section>'
    elif page == "reviews.html":
        body = hero + f'<section class="panel"><h2>Player reviews</h2><p>Sample feedback from fictional golfers. Aggregate score: {site["rating"]}/5 based on {site["reviews"]} demo reviews. Review themes are intentionally different across demo clubs.</p>{reviews}</section>'
    elif page == "gallery.html":
        body = hero + '<section class="panel"><h2>Course gallery</h2><div class="grid">' + "".join(f'<article><img style="width:100%;height:190px;object-fit:cover;border-radius:8px" src="{image_url}" alt="Golf course photograph {i} for {name}"><p>Course photograph {i}</p></article>' for i, image_url in enumerate([PHOTO_URLS[slug][0], PHOTO_URLS["eagle-ridge"][0], PHOTO_URLS["royal-oaks"][0]], start=1)) + '</div><p><small>Representative photography. Images do not depict the fictional demo club itself.</small></p></section>'
    elif page == "about.html":
        body = hero + f'<section class="panel"><h2>About the club</h2><p>{name} is a fictional golf destination created for website-ingestion and AI-chat testing. Our sample team supports golfers of different experience levels.</p><h3>Contact</h3><p>Email: hello@{slug}.demo.test</p><p>Phone: +91 90000 12345 (fictional)</p><p>Location: {city}, {escape(site["state"])}, India (fictional listing)</p></section>'
    elif page == "faq.html":
        # Keep the FAQ focused on questions and answers: don't repeat the
        # venue hero/title between the site header and the FAQ content.
        body = f"""<section class="panel">
        <h2>Frequently asked questions</h2>
        <h3>Can beginners play?</h3><p>Yes. Beginner coaching and introductory sessions are available in this demo.</p>
        <h3>Can I rent clubs?</h3><p>Rental clubs are available subject to sample availability.</p>
        <h3>How early should I arrive?</h3><p>Please arrive 20 minutes before your tee time.</p>
        <h3>What is the cleanliness score?</h3><p>{site["cleanliness"]}/10. {escape(site["cleanliness_note"])}</p>
        <h3>What is the cancellation policy?</h3><p>{escape(site["cancellation"])}</p>
        <h3>Where is the nearest transport?</h3><p>{escape(site["nearest"][0][0])} is {escape(site["nearest"][0][1])} away.</p>
        <h3>Are prices and tee times real?</h3><p>No. All rates, slots, ratings and reviews are fictional test data.</p>
        </section>"""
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

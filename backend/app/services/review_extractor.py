
import json


def extract_reviews(soup, page_url):
    reviews = []
    seen_reviews = set()

    def process_data(data):
        if isinstance(data, list):
            for item in data:
                process_data(item)

        elif isinstance(data, dict):
            review_type = data.get("@type", [])

            if isinstance(review_type, str):
                review_type = [review_type]

            if "Review" in review_type:
                author = data.get("author")
                if isinstance(author, dict):
                    author = author.get("name")

                rating = data.get("reviewRating")
                if isinstance(rating, dict):
                    rating = rating.get("ratingValue")

                review_text = data.get("reviewBody")

                if review_text:
                    key = (str(author), str(review_text))

                    if key not in seen_reviews:
                        seen_reviews.add(key)

                        reviews.append({
                            "reviewer_name": author,
                            "rating": rating,
                            "review_text": review_text,
                            "review_date": data.get("datePublished"),
                            "source_url": page_url
                        })

            # Handle nested structures and @graph
            for value in data.values():
                if isinstance(value, (dict, list)):
                    process_data(value)

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):
        try:
            data = json.loads(script.string or script.get_text())
            process_data(data)
        except (json.JSONDecodeError, TypeError):
            continue

    return reviews

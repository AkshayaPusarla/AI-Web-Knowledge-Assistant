from bs4 import BeautifulSoup
from app.services.review_extractor import extract_reviews

html = """
<html>
<head>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Sample Laptop",
        "review": {
            "@type": "Review",
            "author": {
                "@type": "Person",
                "name": "John"
            },
            "reviewRating": {
                "@type": "Rating",
                "ratingValue": "5"
            },
            "reviewBody": "Excellent laptop with great performance.",
            "datePublished": "2026-11-20"
        }
    }
    </script>
</head>
<body>
    <h1>Sample Laptop</h1>
</body>
</html>
"""

soup = BeautifulSoup(html, "html.parser")

reviews = extract_reviews(
    soup,
    "https://www.bestbuy.com/site/searchpage.jsp?st=laptop"
)

print("Extracted Reviews:")

for review in reviews:
    print(review)

print("Total Reviews:", len(reviews))

from app.services.scraper import scrape_website


#url = "https://www.bestbuy.com/product/hp-googlebook-14-3k-oled-touchscreen-snapdragon-x-elite-x1e-80-100-2024-16gb-memory-512gb-storage-atmospheric-blue/J3PPHVH9QX/sku/6687893"
url="https://www.bestbuy.com/site/searchpage.jsp?st=laptop"

try:
    result = scrape_website(url)

    print("\n========== SCRAPING RESULT ==========")

    print("\nWebsite Title:")
    print(result["title"])

    print("\nMeta Description:")
    print(result["description"])

    print("\nHeadings:")
    for heading in result["headings"]:
        print("-", heading)

    print("\nExtracted Content:")
    print(result["content"])

    print("\nExtracted Images:")

    for image in result["images"]:
        print("\nImage URL:", image["image_url"])
        print("Alt Text:", image["alt_text"])
        print("Caption:", image["caption"])
        print("Image Title:", image["image_title"])

    print("\nTotal Images:", len(result["images"]))

except Exception as e:
    print("Error:", e)

print("\nExtracted Reviews:")

for review in result["reviews"]:
    print("\nReviewer:", review["reviewer_name"])
    print("Rating:", review["rating"])
    print("Review:", review["review_text"])
    print("Date:", review["review_date"])
    print("Source:", review["source_url"])

print("\nTotal Reviews:", len(result["reviews"]))
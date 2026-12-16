import unittest
from unittest.mock import patch, MagicMock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.website import Website
from app.models.scraped_page import ScrapedPage
from app.models.product import Product
from app.models.review import Review
from app.services.chat_service import (
    retrieve_website_knowledge,
    chat_with_website,
    understand_question,
)


class ChatServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        self.website = Website(
            url="https://example.test/",
            domain="example.test",
            status="completed",
        )
        self.db.add(self.website)
        self.db.commit()
        self.db.refresh(self.website)

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_retrieves_relevant_page_product_and_review(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/golf",
            title="Golf course information",
            content="The golf course has an 18-hole championship layout and practice range.",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Premium golf lesson",
            product_url="https://example.test/lesson",
            price="$80",
            description="A private golf lesson with a professional instructor.",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url="https://example.test/reviews",
            reviewer_name="Taylor",
            rating=5,
            review_text="Excellent golf lesson and friendly instructor.",
        ))
        self.db.commit()

        results = retrieve_website_knowledge(
            self.db, self.website.id, "golf course lesson instructor"
        )

        self.assertEqual({item["type"] for item in results}, {"page", "product", "review"})
        self.assertTrue(all(item["score"] > 0 for item in results))

    def test_filters_records_that_only_match_product_name(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="All products",
            content="A Light in the Attic £51.77 In stock.",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light-in-the-attic",
            price="£51.77",
            availability="In stock",
        ))
        self.db.commit()

        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What is the delivery time and return policy for A Light in the Attic?",
        )

        self.assertEqual(results, [])

    def test_product_field_labels_help_retrieve_price_and_availability(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light-in-the-attic",
            price="£51.77",
            availability="In stock",
        ))
        self.db.commit()

        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What is the price and availability of A Light in the Attic?",
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["type"], "product")
        self.assertIn("Price: £51.77", results[0]["text"])
        self.assertIn("Availability: In stock", results[0]["text"])

    def test_product_entity_excludes_other_products_and_finds_listing_page(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="All products",
            content=(
                "A Light in the ... £51.77 In stock "
                "Tipping the Velvet £53.74 In stock"
            ),
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light-in-the-attic",
            price=None,
            availability=None,
            description="A collection of poetry and drawings.",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Tipping the Velvet",
            product_url="https://example.test/tipping-the-velvet",
            price="£53.74",
            availability="In stock",
        ))
        self.db.commit()

        plan = {
            "intent": "product_attributes",
            "entities": ["A Light in the Attic"],
            "keywords": ["price", "availability", "A Light in the Attic"],
            "semantic_terms": ["cost", "stock", "A Light in the Attic"],
            "requested_fields": ["price", "availability"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What is the price and availability of A Light in the Attic?",
            query_plan=plan,
        )

        self.assertTrue(any(item["type"] == "page" for item in results))
        self.assertFalse(any(item.get("title") == "Tipping the Velvet" for item in results))

    def test_named_product_excludes_other_product_detail_page_with_recently_viewed_title(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/catalogue/tipping-the-velvet_999/",
            title="Tipping the Velvet | Example",
            content=(
                "Nan King is captivated by Kitty Butler. "
                "Products you recently viewed: A Light in the Attic."
            ),
        ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/catalogue/a-light-in-the-attic_1000/",
            title="A Light in the Attic | Example",
            content="A Light in the Attic is a collection of poetry and drawings.",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/catalogue/a-light-in-the-attic_1000/index.html",
            description="A collection of poetry and drawings.",
        ))
        self.db.commit()

        plan = {
            "intent": "general",
            "entities": ["A Light in the Attic"],
            "keywords": ["A Light in the Attic"],
            "semantic_terms": ["poetry", "drawings"],
            "requested_fields": ["description"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "Tell me about A Light in the Attic.",
            query_plan=plan,
        )

        self.assertTrue(any(
            item["title"] == "A Light in the Attic | Example"
            for item in results
        ))
        self.assertFalse(any(
            item["title"].startswith("Tipping the Velvet")
            for item in results
        ))

    def test_policy_question_does_not_retrieve_product_without_policy_evidence(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light-in-the-attic",
            description="A collection of poetry and drawings.",
        ))
        self.db.commit()

        plan = {
            "intent": "policy",
            "entities": ["A Light in the Attic"],
            "keywords": ["delivery", "return", "policy"],
            "semantic_terms": ["shipping", "refund", "exchange"],
            "requested_fields": ["delivery", "returns"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What is the delivery time and return policy for A Light in the Attic?",
            query_plan=plan,
        )

        self.assertEqual(results, [])

    def test_understand_question_uses_fallback_without_api_key(self):
        import os
        with patch.dict(os.environ, {}, clear=True):
            plan = understand_question(
                "What is the price and availability of A Light in the Attic?"
            )

        self.assertIn("price", plan["requested_fields"])
        self.assertIn("availability", plan["requested_fields"])
        self.assertIn("light", plan["keywords"])

    def test_fallback_recognizes_strengths_and_weaknesses_as_review_queries(self):
        import os
        with patch.dict(os.environ, {}, clear=True):
            plan = understand_question(
                "What are the main strengths and weaknesses of this product?"
            )

        self.assertIn("reviews", plan["requested_fields"])
        self.assertEqual(plan["intent"], "reviews")

    def test_strengths_and_weaknesses_question_retrieves_all_review_records(self):
        source_url = "https://example.test/product/1"
        expected_reviews = [
            ("Priya S.", "Does exactly what it says on the box. Setup took two minutes."),
            ("Diego R.", "Works fine, though the box was a little beat up on arrival."),
            ("Marcus T.", "Solid build quality for the price. Would buy again."),
            ("Aiko N.", "Battery life is better than I expected going in."),
        ]
        for reviewer, review_text in expected_reviews:
            self.db.add(Review(
                website_id=self.website.id,
                source_url=source_url,
                reviewer_name=reviewer,
                review_text=review_text,
            ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Test site",
            content="Product catalogue and general website information.",
        ))
        self.db.commit()

        with patch.dict("os.environ", {}, clear=True):
            plan = understand_question(
                "What are the main strengths and weaknesses of this product?"
            )

        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What are the main strengths and weaknesses of this product?",
            query_plan=plan,
        )
        self.assertEqual(len(results), 4)
        self.assertTrue(all(item["type"] == "review" for item in results))
        self.assertEqual(
            {item["title"] for item in results},
            {f"Review by {reviewer}" for reviewer, _ in expected_reviews},
        )

    def test_fallback_recognizes_customer_opinion_questions_as_review_queries(self):
        import os
        with patch.dict(os.environ, {}, clear=True):
            plan = understand_question(
                "What do customers think about this product?"
            )

        self.assertIn("reviews", plan["requested_fields"])
        self.assertEqual(plan["intent"], "reviews")

    def test_unknown_named_product_does_not_retrieve_unrelated_products_or_categories(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="Tipping the Velvet",
            product_url="https://example.test/tipping-the-velvet",
            price="£53.74",
            availability="In stock",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light-in-the-attic",
            price="£51.77",
            availability="In stock",
        ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/category/travel",
            title="Travel",
            content=(
                "The Great Railway Bazaar £30.54 In stock. "
                "Other travel books and prices are listed here."
            ),
        ))
        self.db.commit()

        plan = {
            "intent": "product_attributes",
            "entities": ["The Great Gatsby"],
            "keywords": ["price", "availability", "Great Gatsby"],
            "semantic_terms": ["cost", "stock", "Great Gatsby"],
            "requested_fields": ["price", "availability"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What is the price and availability of The Great Gatsby?",
            query_plan=plan,
        )

        self.assertEqual(results, [])

    def test_strengths_followup_retrieves_only_linked_product_reviews(self):
        alpha_url = "https://example.test/product/alpha"
        beta_url = "https://example.test/product/beta"
        self.db.add(Product(
            website_id=self.website.id,
            title="Demo Product Alpha",
            product_url=alpha_url,
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Demo Product Beta",
            product_url=beta_url,
        ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Website home",
            content="Browse Demo Product Alpha and Demo Product Beta. Product catalogue.",
        ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/scraping",
            title="Scraping documentation",
            content="This page explains website scraping and ecommerce product pages.",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url=beta_url,
            reviewer_name="Reviewer B",
            rating=4,
            review_text="Good quality, but the battery drains quickly.",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url=beta_url,
            reviewer_name="Reviewer A",
            rating=5,
            review_text="Excellent performance and very easy to use.",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url=beta_url,
            reviewer_name="Reviewer C",
            rating=2,
            review_text="The product stopped working after two days.",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url=alpha_url,
            reviewer_name="Alpha Reviewer",
            rating=3,
            review_text="Works as expected.",
        ))
        self.db.commit()

        # Simulate the LLM planner omitting the review field. The deterministic
        # query signals and product identity from the conversation must still win.
        plan = {
            "intent": "general",
            "entities": ["Demo Product Beta"],
            "keywords": ["strengths", "weaknesses"],
            "semantic_terms": ["pros", "cons"],
            "requested_fields": [],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What are its strengths and weaknesses?",
            query_plan=plan,
        )

        self.assertEqual(len(results), 3)
        self.assertTrue(all(item["type"] == "review" for item in results))
        self.assertEqual(
            {item["title"] for item in results},
            {"Review by Reviewer A", "Review by Reviewer B", "Review by Reviewer C"},
        )
        self.assertTrue(all(beta_url in item["url"] for item in results))

    def test_review_theme_answer_prompt_summarizes_strengths_and_weaknesses(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="Strengths and weaknesses summarized.")
            )]
        )
        knowledge = [
            {
                "type": "review",
                "title": "Review by Reviewer B",
                "url": "https://example.test/product/beta",
                "excerpt": "Customer review Product: Demo Product Beta Rating: 4.0/5 Good quality, but the battery drains quickly.",
            },
            {
                "type": "review",
                "title": "Review by Reviewer A",
                "url": "https://example.test/product/beta",
                "excerpt": "Customer review Product: Demo Product Beta Rating: 5.0/5 Excellent performance and very easy to use.",
            },
        ]

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion
                answer = generate_grounded_answer(
                    "What are its strengths and weaknesses?",
                    knowledge,
                )

        self.assertEqual(answer, "Strengths and weaknesses summarized.")
        prompt = groq_client.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ][-1]["content"]
        self.assertIn("summarize the supplied reviews", prompt)
        self.assertIn("Strengths and Weaknesses/Complaints", prompt)
        self.assertIn("Do not include unrelated website pages", prompt)

    def test_product_question_retrieves_only_reviews_linked_to_that_product(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/catalogue/a-light-in-the-attic_1000/",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Tipping the Velvet",
            product_url="https://example.test/catalogue/tipping-the-velvet_999/",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url="https://example.test/catalogue/a-light-in-the-attic_1000/index.html",
            reviewer_name="Taylor",
            rating=5,
            review_text="Beautiful poetry collection.",
        ))
        self.db.add(Review(
            website_id=self.website.id,
            source_url="https://example.test/catalogue/tipping-the-velvet_999/",
            reviewer_name="Morgan",
            rating=1,
            review_text="The story was not enjoyable.",
        ))
        self.db.commit()

        plan = {
            "intent": "reviews",
            "entities": ["A Light in the Attic"],
            "keywords": ["reviews", "customer feedback", "A Light in the Attic"],
            "semantic_terms": ["customer opinions", "A Light in the Attic"],
            "requested_fields": ["reviews"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "What do customers think about A Light in the Attic?",
            query_plan=plan,
        )

        review_results = [item for item in results if item["type"] == "review"]
        self.assertEqual(len(review_results), 1)
        self.assertIn("Beautiful poetry collection", review_results[0]["text"])
        self.assertIn("Product: A Light in the Attic", review_results[0]["text"])
        self.assertNotIn("not enjoyable", review_results[0]["text"])

    def test_review_question_retrieves_all_reviews_from_single_source_group(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Test site",
            content="Product reviews, ratings, categories, and scraping documentation.",
        ))
        source_url = "https://example.test/product/1"
        expected_reviews = [
            ("Priya S.", 3, "Does exactly what it says on the box."),
            ("Marcus T.", 1, "Solid build quality for the price."),
            ("Aiko N.", 3, "Battery life is better than expected."),
            ("Diego R.", 1, "The box was a little beat up on arrival."),
        ]
        for reviewer, rating, review_text in expected_reviews:
            self.db.add(Review(
                website_id=self.website.id,
                source_url=source_url,
                reviewer_name=reviewer,
                rating=rating,
                review_text=review_text,
            ))
        self.db.commit()

        plan = {
            "intent": "reviews",
            "entities": [],
            "keywords": ["customers", "reviews", "reviewers", "rating", "complete"],
            "semantic_terms": ["customer feedback", "opinions"],
            "requested_fields": ["reviews"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "List all customer reviews for this product, including each reviewer's name, rating, and complete review text.",
            query_plan=plan,
        )

        review_results = [item for item in results if item["type"] == "review"]
        self.assertEqual(len(review_results), 4)
        self.assertEqual(
            {item["title"] for item in review_results},
            {f"Review by {reviewer}" for reviewer, _, _ in expected_reviews},
        )
        self.assertEqual({item["url"] for item in review_results}, {source_url})
        self.assertFalse(any(item["type"] == "page" for item in results))

        query_plan = {
            "intent": "reviews",
            "entities": [],
            "keywords": ["reviews", "customers"],
            "semantic_terms": ["customer feedback"],
            "requested_fields": ["reviews"],
        }
        with patch(
            "app.services.chat_service.understand_question",
            return_value=query_plan,
        ), patch(
            "app.services.chat_service.generate_grounded_answer",
            return_value="All four reviews are available.",
        ):
            response = chat_with_website(
                self.db,
                self.website.id,
                "List all customer reviews.",
            )

        self.assertEqual(response["retrieved_items"], 4)
        self.assertEqual(len(response["sources"]), 4)
        self.assertEqual(
            {source["review_id"] for source in response["sources"]},
            {review.id for review in self.db.query(Review).filter(
                Review.website_id == self.website.id
            ).all()},
        )
        self.assertEqual(
            {source["url"] for source in response["sources"]},
            {source_url},
        )
        self.assertTrue(all(source["type"] == "review" for source in response["sources"]))

    def test_rating_question_retrieves_all_review_records_and_numeric_values(self):
        source_url = "https://example.test/product/1"
        expected_reviews = [
            ("Priya S.", 3, "Does exactly what it says on the box."),
            ("Marcus T.", 1, "Solid build quality for the price."),
            ("Aiko N.", 3, "Battery life is better than expected."),
            ("Diego R.", 1, "The box was a little beat up on arrival."),
        ]
        for reviewer, rating, review_text in expected_reviews:
            self.db.add(Review(
                website_id=self.website.id,
                source_url=source_url,
                reviewer_name=reviewer,
                rating=rating,
                review_text=review_text,
            ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Test site",
            content="This site includes product ratings and review documentation.",
        ))
        self.db.commit()

        plan = {
            "intent": "reviews",
            "entities": [],
            "keywords": ["average", "numerical", "rating", "reviews"],
            "semantic_terms": ["mean score", "customer review ratings"],
            "requested_fields": ["rating"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "Calculate the average numerical rating across all four reviews.",
            query_plan=plan,
        )

        self.assertEqual(len(results), 4)
        self.assertTrue(all(item["type"] == "review" for item in results))
        self.assertEqual(
            {item["title"] for item in results},
            {f"Review by {reviewer}" for reviewer, _, _ in expected_reviews},
        )
        self.assertTrue(all("Rating:" in item["text"] for item in results))
        self.assertTrue(all("rating" in item["matched_fields"] for item in results))
        self.assertEqual(
            {item["source_id"] for item in results},
            {review.id for review in self.db.query(Review).filter(
                Review.website_id == self.website.id
            ).all()},
        )

    def test_no_matching_knowledge_returns_empty_list(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Golf course",
            content="An 18-hole golf course.",
        ))
        self.db.commit()

        results = retrieve_website_knowledge(
            self.db, self.website.id, "airport shuttle service"
        )
        self.assertEqual(results, [])

    def test_followup_product_reference_uses_most_recent_user_named_product_only(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/catalogue/a-light-in-the-attic_1000/",
            title="A Light in the Attic | Example",
            content="A Light in the Attic. In stock (22 available).",
        ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/catalogue/tipping-the-velvet_999/",
            title="Tipping the Velvet | Example",
            content="Tipping the Velvet. In stock (20 available).",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/catalogue/a-light-in-the-attic_1000/index.html",
            price="£51.77",
            availability="In stock (22 available)",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Tipping the Velvet",
            product_url="https://example.test/catalogue/tipping-the-velvet_999/index.html",
            price="£53.74",
            availability="In stock (20 available)",
        ))
        self.db.commit()

        history = [
            {"role": "user", "content": "Tell me about A Light in the Attic."},
            {"role": "assistant", "content": "A Light in the Attic is a book by Shel Silverstein."},
            {"role": "user", "content": "What is its price?"},
            {"role": "assistant", "content": "It costs £51.77."},
        ]

        # Simulate query analysis failing to resolve the pronoun to a product.
        with patch(
            "app.services.chat_service.understand_question",
            return_value={
                "intent": "product_attributes",
                "entities": [],
                "keywords": ["availability"],
                "semantic_terms": ["stock"],
                "requested_fields": ["availability"],
            },
        ), patch(
            "app.services.chat_service.generate_grounded_answer",
            return_value="The book is in stock, with 22 copies available.",
        ):
            response = chat_with_website(
                self.db,
                self.website.id,
                "What is its availability?",
                history,
            )

        self.assertEqual(response["retrieved_items"], 2)
        source_titles = {source["title"] for source in response["sources"]}
        self.assertEqual(
            source_titles,
            {"A Light in the Attic | Example", "A Light in the Attic"},
        )
        self.assertFalse(any("Tipping the Velvet" in title for title in source_titles))

    def test_ambiguous_pronoun_after_comparing_two_products_asks_for_clarification(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light",
            price="£51.77",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Tipping the Velvet",
            product_url="https://example.test/tipping",
            price="£53.74",
        ))
        self.db.commit()

        history = [
            {"role": "user", "content": "Compare A Light in the Attic and Tipping the Velvet."},
            {"role": "assistant", "content": "A Light in the Attic costs £51.77 and Tipping the Velvet costs £53.74."},
        ]
        with patch(
            "app.services.chat_service.understand_question",
            return_value={
                "intent": "product_attributes",
                "entities": ["A Light in the Attic"],
                "keywords": ["price"],
                "semantic_terms": ["cost"],
                "requested_fields": ["price"],
            },
        ), patch("app.services.chat_service.generate_grounded_answer") as generate:
            response = chat_with_website(
                self.db, self.website.id, "What is its price?", history
            )

        self.assertIn("Which product", response["answer"])
        self.assertIn("A Light in the Attic", response["answer"])
        self.assertIn("Tipping the Velvet", response["answer"])
        self.assertEqual(response["sources"], [])
        self.assertEqual(response["retrieved_items"], 0)
        generate.assert_not_called()

    def test_ambiguous_product_attribute_question_asks_user_to_choose(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="A Light in the Attic",
            product_url="https://example.test/a-light",
        ))
        self.db.add(Product(
            website_id=self.website.id,
            title="Tipping the Velvet",
            product_url="https://example.test/tipping",
        ))
        self.db.commit()

        with patch(
            "app.services.chat_service.understand_question",
            return_value={
                "intent": "product_attributes",
                "entities": [],
                "keywords": ["price"],
                "semantic_terms": ["cost"],
                "requested_fields": ["price"],
            },
        ), patch("app.services.chat_service.generate_grounded_answer") as generate:
            response = chat_with_website(
                self.db, self.website.id, "What is the price?"
            )

        self.assertIn("Which product", response["answer"])
        self.assertIn("A Light in the Attic", response["answer"])
        self.assertIn("Tipping the Velvet", response["answer"])
        self.assertEqual(response["sources"], [])
        self.assertEqual(response["retrieved_items"], 0)
        generate.assert_not_called()

    def test_chat_returns_sources_and_uses_groq_answer(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/golf",
            title="Golf course",
            content="The course has 18 holes and a practice range.",
        ))
        self.db.commit()

        with patch(
            "app.services.chat_service.understand_question",
            return_value={
                "intent": "general",
                "entities": [],
                "keywords": ["holes", "course"],
                "semantic_terms": ["holes", "course"],
                "requested_fields": [],
            },
        ), patch(
            "app.services.chat_service.generate_grounded_answer",
            return_value="The course has 18 holes and a practice range.",
        ) as generate:
            response = chat_with_website(
                self.db,
                self.website.id,
                "How many holes does the course have?",
                [{"role": "user", "content": "Tell me about the course."}],
            )

        self.assertIn("18 holes", response["answer"])
        self.assertEqual(response["retrieved_items"], 1)
        self.assertEqual(response["sources"][0]["url"], "https://example.test/golf")
        self.assertIn("matched_fields", response["sources"][0])
        self.assertEqual(generate.call_args.kwargs["history"][0]["role"], "user")

    def test_chat_rejects_website_that_has_not_been_ingested(self):
        self.website.status = "pending"
        self.db.commit()

        with self.assertRaisesRegex(ValueError, "not been successfully ingested"):
            chat_with_website(
                self.db, self.website.id, "What is available?"
            )

    def test_chat_rejects_unknown_website(self):
        with self.assertRaisesRegex(ValueError, "Website not found"):
            chat_with_website(self.db, 9999, "What is available?")


    def test_sentiment_request_adds_per_review_classification_instructions(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="Sentiment analysis complete.")
            )]
        )
        knowledge = [
            {
                "type": "review",
                "title": "Review by Marcus T.",
                "url": "https://example.test/product/1",
                "excerpt": "Customer review Marcus T. Rating: 1.0/5 Solid build quality. Would buy again.",
            },
            {
                "type": "review",
                "title": "Review by Diego R.",
                "url": "https://example.test/product/1",
                "excerpt": "Customer review Diego R. Rating: 1.0/5 Works fine, but the box was damaged.",
            },
        ]

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion
                answer = generate_grounded_answer(
                    "Classify the written sentiment of each review and count positive, negative, and mixed.",
                    knowledge,
                )

        self.assertEqual(answer, "Sentiment analysis complete.")
        prompt = groq_client.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ][-1]["content"]
        self.assertIn("analyze EVERY supplied review record individually", prompt)
        self.assertIn("NOT from its numerical rating", prompt)
        self.assertIn(
            "provide Positive, Negative, and Mixed counts and percentages", prompt
        )
        self.assertIn("Do not omit, merge, or duplicate any review", prompt)

    def test_multi_product_sentiment_prompt_has_complete_compact_output_budget(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="Complete sentiment analysis.")
            )]
        )
        knowledge = [
            {
                "type": "review",
                "title": f"Review by Reviewer {index}",
                "url": f"https://example.test/product/{index // 4}",
                "excerpt": (
                    f"Customer review Product: Demo Product {index // 4} "
                    f"Reviewer {index} Rating: 4.0/5 Useful product feedback."
                ),
            }
            for index in range(16)
        ]

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion
                answer = generate_grounded_answer(
                    "Classify the sentiment of every review across all five products.",
                    knowledge,
                )

        self.assertEqual(answer, "Complete sentiment analysis.")
        call_kwargs = groq_client.return_value.chat.completions.create.call_args.kwargs
        prompt = call_kwargs["messages"][-1]["content"]
        self.assertIn("one row per review", prompt)
        self.assertIn("per-product count summary", prompt)
        self.assertIn("Do not omit, merge, or duplicate any review", prompt)
        self.assertEqual(call_kwargs["max_completion_tokens"], 3780)

    def test_all_products_review_comparison_retrieves_every_product_without_clarification(self):
        products = [
            ("Demo Product Alpha", "https://example.test/product/alpha"),
            ("Demo Product Beta", "https://example.test/product/beta"),
            ("Demo Product Gamma", "https://example.test/product/gamma"),
        ]
        for title, url in products:
            self.db.add(Product(
                website_id=self.website.id,
                title=title,
                product_url=url,
            ))
            for index in range(2):
                self.db.add(Review(
                    website_id=self.website.id,
                    source_url=url,
                    reviewer_name=f"{title.split()[-1]} Reviewer {index + 1}",
                    rating=5 - index,
                    review_text=f"{title} review {index + 1} feedback.",
                ))
        self.db.commit()

        query = (
            "Compare all five products based on customer reviews. "
            "For each product, provide the average rating and overall sentiment."
        )
        plan = {
            "intent": "reviews",
            "entities": ["all five products"],
            "keywords": ["compare", "products", "customer", "reviews", "average", "rating"],
            "semantic_terms": ["product comparison", "customer feedback"],
            "requested_fields": ["reviews", "rating"],
        }

        with patch(
            "app.services.chat_service.understand_question",
            return_value=plan,
        ), patch(
            "app.services.chat_service.generate_grounded_answer",
            return_value="Product comparison complete.",
        ) as generate:
            response = chat_with_website(self.db, self.website.id, query)

        self.assertEqual(response["answer"], "Product comparison complete.")
        self.assertEqual(response["retrieved_items"], 6)
        self.assertEqual(len(response["sources"]), 6)
        self.assertEqual(
            {source["url"] for source in response["sources"]},
            {url for _, url in products},
        )
        self.assertTrue(all(source["type"] == "review" for source in response["sources"]))
        self.assertEqual(
            {source["review_id"] for source in response["sources"]},
            {review.id for review in self.db.query(Review).all()},
        )
        generate.assert_called_once()

    def test_all_products_comparison_prompt_groups_and_ranks_all_evidence_products(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="All-product comparison complete.")
            )]
        )
        knowledge = [
            {
                "type": "review",
                "title": "Review by Gamma reviewer",
                "url": "https://example.test/product/gamma",
                "excerpt": "Customer review Product: Demo Product Gamma Rating: 5.0/5 Clear sound.",
            },
            {
                "type": "review",
                "title": "Review by Delta reviewer",
                "url": "https://example.test/product/delta",
                "excerpt": "Customer review Product: Demo Product Delta Rating: 3.0/5 Slow syncing.",
            },
        ]

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion
                answer = generate_grounded_answer(
                    "Compare all five products based on customer reviews.",
                    knowledge,
                )

        self.assertEqual(answer, "All-product comparison complete.")
        prompt = groq_client.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ][-1]["content"]
        self.assertIn("every distinct Product: label", prompt)
        self.assertIn("Do not ask the user to choose one product", prompt)
        self.assertIn("rank every represented product", prompt)

    def test_review_comparison_adds_complete_per_product_analysis_instructions(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="Comparison complete.")
            )]
        )
        knowledge = [
            {
                "type": "review",
                "title": "Review by Alpha reviewer",
                "url": "https://example.test/product/1",
                "excerpt": "Customer review Product: Demo Product Alpha Rating: 3.0/5 Good setup.",
            },
            {
                "type": "review",
                "title": "Review by Beta reviewer",
                "url": "https://example.test/product/2",
                "excerpt": "Customer review Product: Demo Product Beta Rating: 5.0/5 Easy to use.",
            },
        ]

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion
                answer = generate_grounded_answer(
                    "Compare Demo Product Alpha and Demo Product Beta based on customer reviews.",
                    knowledge,
                )

        self.assertEqual(answer, "Comparison complete.")
        call_kwargs = groq_client.return_value.chat.completions.create.call_args.kwargs
        prompt = call_kwargs["messages"][-1]["content"]
        self.assertIn("For EACH product", prompt)
        self.assertIn("arithmetic average", prompt)
        self.assertIn("never mix reviews between products", prompt)
        self.assertIn("do not stop after the first product", prompt)
        self.assertEqual(call_kwargs["max_completion_tokens"], 2200)

    def test_generate_grounded_answer_calls_groq_with_selected_model(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="The venue has 18 holes.")
            )]
        )

        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-key",
            "GROQ_MODEL": "openai/gpt-oss-20b",
        }):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion

                answer = generate_grounded_answer(
                    "How many holes?",
                    [{
                        "type": "page",
                        "title": "Course details",
                        "url": "https://example.test/course",
                        "excerpt": "The venue has 18 holes.",
                    }],
                )

        self.assertEqual(answer, "The venue has 18 holes.")
        call_kwargs = groq_client.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual(call_kwargs["model"], "openai/gpt-oss-20b")
        self.assertEqual(call_kwargs["messages"][0]["role"], "system")
        self.assertIn("ONLY", call_kwargs["messages"][0]["content"])
        self.assertIn("The venue has 18 holes.", call_kwargs["messages"][-1]["content"])

    def test_grounded_answer_does_not_reuse_previous_assistant_claims(self):
        import os
        from types import SimpleNamespace
        from app.services.chat_service import generate_grounded_answer

        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="The collected evidence does not state the fee.")
            )]
        )

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("groq.Groq") as groq_client:
                groq_client.return_value.chat.completions.create.return_value = fake_completion
                answer = generate_grounded_answer(
                    "What is the green fee?",
                    [],
                    history=[
                        {"role": "user", "content": "Tell me about this golf course."},
                        {"role": "assistant", "content": "The green fee is ₹900."},
                    ],
                )

        self.assertIn("does not state the fee", answer)
        messages = groq_client.return_value.chat.completions.create.call_args.kwargs["messages"]
        self.assertTrue(any(
            item["role"] == "user" and item["content"] == "Tell me about this golf course."
            for item in messages
        ))
        self.assertFalse(any(
            "₹900" in item["content"] for item in messages
        ))

    def test_generate_grounded_answer_requires_api_key(self):
        import os
        from app.services.chat_service import generate_grounded_answer

        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "GROQ_API_KEY is not configured"):
                generate_grounded_answer("Question", [])


    def test_broad_website_question_retrieves_overview_pages(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Example Store",
            meta_description="An online store for home and lifestyle products.",
            content="Browse home decor, kitchen tools and everyday essentials.",
        ))
        self.db.commit()

        results = retrieve_website_knowledge(
            self.db, self.website.id, "Tell me about this website"
        )

        self.assertTrue(results)
        self.assertTrue(any(item["type"] == "page" for item in results))
        self.assertEqual(results[0]["url"], "https://example.test/")

    def test_summary_question_across_website_retrieves_overview_pages(self):
        self.db.add_all([
            ScrapedPage(
                website_id=self.website.id,
                page_url="https://example.test/",
                title="Example Store",
                meta_description="An online store for home and lifestyle products.",
                content="Browse home decor, kitchen tools and everyday essentials.",
            ),
            ScrapedPage(
                website_id=self.website.id,
                page_url="https://example.test/about",
                title="About our store",
                content="We help customers find useful household goods and accessories.",
            ),
        ])
        self.db.commit()

        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "Summarize the most important information across this website",
        )

        self.assertTrue(results)
        self.assertTrue(all(item["type"] == "page" for item in results))
        self.assertGreaterEqual(len(results), 2)

    def test_budget_product_question_returns_only_real_matching_products_and_links(self):
        self.db.add_all([
            Product(
                website_id=self.website.id,
                title="Cotton Socks",
                product_url="https://example.test/products/cotton-socks",
                price="₹99",
                availability="In stock",
            ),
            Product(
                website_id=self.website.id,
                title="Premium T-shirt",
                product_url="https://example.test/products/premium-tshirt",
                price="₹199",
            ),
            Product(
                website_id=self.website.id,
                title="Notebook",
                product_url="https://example.test/products/notebook",
                price="₹79",
            ),
        ])
        self.db.commit()

        response = chat_with_website(
            self.db, self.website.id, "Give me some products for 99/-"
        )

        self.assertEqual(response["retrieved_items"], 2)
        self.assertIn("Cotton Socks", response["answer"])
        self.assertIn("Notebook", response["answer"])
        self.assertNotIn("Premium T-shirt", response["answer"])
        self.assertEqual(
            {source["url"] for source in response["sources"]},
            {
                "https://example.test/products/cotton-socks",
                "https://example.test/products/notebook",
            },
        )

    def test_budget_product_question_does_not_treat_promotional_page_as_product(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Example Store",
            content="Products from ₹99. Lowest prices ever.",
        ))
        self.db.commit()

        response = chat_with_website(
            self.db, self.website.id, "Give me some products for 99/-"
        )

        self.assertEqual(response["retrieved_items"], 0)
        self.assertEqual(response["sources"], [])
        self.assertIn("individual product details and prices", response["answer"])


    def test_rejects_request_for_another_retailer(self):
        response = chat_with_website(
            self.db,
            self.website.id,
            "Give me a Samsung phone link from Amazon",
        )

        self.assertIn("amazon", response["answer"].lower())
        self.assertIn("example.test", response["answer"])
        self.assertEqual(response["sources"], [])

    def test_product_link_question_returns_exact_saved_product_url(self):
        self.db.add(Product(
            website_id=self.website.id,
            title="Samsung Galaxy S26 FE",
            product_url="https://example.test/products/samsung-galaxy-s26-fe",
            price="₹79,999",
        ))
        self.db.commit()

        response = chat_with_website(
            self.db,
            self.website.id,
            "Give me Samsung phone link",
        )

        self.assertEqual(response["retrieved_items"], 1)
        self.assertEqual(
            response["sources"][0]["url"],
            "https://example.test/products/samsung-galaxy-s26-fe",
        )
        self.assertIn(
            "https://example.test/products/samsung-galaxy-s26-fe",
            response["answer"],
        )


    def test_website_services_and_summary_questions_use_site_level_retrieval(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/services",
            title="Services and activities",
            meta_description="Discover the services and activities available on this platform.",
            content=(
                "The platform offers court booking, coaching programmes, tournaments, "
                "corporate events, school partnerships, and local sports communities."
            ),
        ))
        self.db.commit()

        questions = [
            "What services does Playall offer?",
            "Summarize the most important information on this website.",
        ]
        for question in questions:
            with self.subTest(question=question):
                plan = {
                    "intent": "product_attributes",
                    "entities": ["Playall"],
                    "keywords": ["services", "website"],
                    "semantic_terms": ["offerings", "activities", "platform"],
                    "requested_fields": ["description"],
                }
                results = retrieve_website_knowledge(
                    self.db,
                    self.website.id,
                    question,
                    query_plan=plan,
                )
                self.assertTrue(results)
                self.assertTrue(any(item["type"] == "page" for item in results))
                self.assertIn(
                    "court booking",
                    " ".join(item["text"] for item in results).lower(),
                )

    def test_broad_website_overview_is_not_blocked_by_website_name_entity(self):
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Playall - Sports and Venue Booking",
            meta_description="Discover and book sports venues and activities with Playall.",
            content="Playall helps users discover sports venues, explore activities, and book sessions.",
        ))
        self.db.commit()

        # The query planner may identify the selected website name as an entity
        # and classify "about" as a description field. That must not trigger
        # the guard intended for unknown product-specific questions.
        plan = {
            "intent": "general",
            "entities": ["Playall"],
            "keywords": ["Playall"],
            "semantic_terms": ["website overview", "sports venues", "booking"],
            "requested_fields": ["description"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "Can you tell me about the Playall website?",
            query_plan=plan,
        )

        self.assertTrue(results)
        self.assertTrue(any(item["type"] == "page" for item in results))
        self.assertIn("Playall", " ".join(item["text"] for item in results))

    def test_greeting_returns_conversational_response_without_retrieval(self):
        with patch("app.services.chat_service.retrieve_website_knowledge") as retrieve:
            result = chat_with_website(
                self.db,
                self.website.id,
                "Heyy",
            )

        self.assertIn("Hey!", result["answer"])
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["retrieved_items"], 0)
        retrieve.assert_not_called()

    def test_thanks_returns_conversational_response_without_retrieval(self):
        with patch("app.services.chat_service.retrieve_website_knowledge") as retrieve:
            result = chat_with_website(
                self.db,
                self.website.id,
                "Thank you!",
            )

        self.assertIn("welcome", result["answer"].lower())
        retrieve.assert_not_called()


if __name__ == "__main__":
    unittest.main()


    def test_catalogue_comparison_retrieves_all_saved_venues_despite_generic_query_plan(self):
        for name, price in [
            ("Championship Course", "₹4,500"),
            ("Executive 9-Hole Course", "₹2,000"),
            ("Golf Academy & Practice Centre", "₹1,500"),
        ]:
            self.db.add(Product(
                website_id=self.website.id,
                title=name,
                product_url=f"https://example.test/{name.lower().replace(' ', '-')}",
                price=price,
                description=f"{name} with golf facilities and booking information.",
                availability="Afternoon slots available",
            ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Golf club home",
            content="Welcome to our golf club. Explore our courses, facilities, tee times and services.",
        ))
        self.db.add(ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/courses",
            title="Golf courses and venues",
            content="Championship Course, Executive 9-Hole Course, Golf Academy & Practice Centre.",
        ))
        self.db.commit()

        # Simulate the LLM planner returning generic entities/fields that
        # previously caused all venue records to be filtered out.
        plan = {
            "intent": "general",
            "entities": ["products", "services", "venues", "websites"],
            "keywords": ["compare", "products", "services", "venues"],
            "semantic_terms": ["offerings", "courses", "facilities"],
            "requested_fields": ["description", "category"],
        }
        results = retrieve_website_knowledge(
            self.db,
            self.website.id,
            "Compare the products, services or venues offered by these websites.",
            query_plan=plan,
        )

        product_results = [item for item in results if item["type"] == "product"]
        self.assertEqual(
            {item["title"] for item in product_results},
            {
                "Championship Course",
                "Executive 9-Hole Course",
                "Golf Academy & Practice Centre",
            },
        )

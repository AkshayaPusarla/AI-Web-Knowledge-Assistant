import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.chat_routes import router
from app.database.database import Base, get_db
from app.models.website import Website


class WebsiteComparisonAccuracyTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = override_get_db
        self.app = app
        self.client = TestClient(app)

        db = self.SessionLocal()
        self.websites = [
            Website(
                url="https://alpha.example/",
                domain="alpha.example",
                title="Alpha Golf Club",
                status="completed",
            ),
            Website(
                url="https://beta.example/",
                domain="beta.example",
                title="Beta Golf Resort",
                status="completed",
            ),
        ]
        db.add_all(self.websites)
        db.commit()
        for website in self.websites:
            db.refresh(website)
        self.website_ids = [website.id for website in self.websites]
        db.close()

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_general_chat_refuses_unverified_business_facts_without_calling_groq(self):
        response = self.client.post(
            "/chat/general",
            json={"message": "What is the exact green fee for 9 holes at DGS?"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("can't verify current real-world business", body["answer"])
        self.assertEqual(body["sources"], [])
        self.assertEqual(body["retrieved_items"], 0)

    def test_general_chat_does_not_reuse_previous_assistant_answers_as_context(self):
        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="A golf handicap measures playing ability.")
            )]
        )
        with patch("groq.Groq") as groq_client:
            groq_client.return_value.chat.completions.create.return_value = fake_completion
            response = self.client.post(
                "/chat/general",
                json={
                    "message": "What is a golf handicap?",
                    "history": [
                        {"role": "user", "content": "Tell me about golf."},
                        {"role": "assistant", "content": "DGS charges ₹900 for nine holes."},
                    ],
                },
            )

        self.assertEqual(response.status_code, 200)
        messages = groq_client.return_value.chat.completions.create.call_args.kwargs["messages"]
        self.assertTrue(any(
            item["role"] == "user" and item["content"] == "Tell me about golf."
            for item in messages
        ))
        self.assertFalse(any(
            "₹900" in item["content"] for item in messages
        ))

    def test_comparison_uses_semantic_query_plan_and_conversation_context(self):
        query_plan = {
            "intent": "comparison",
            "entities": ["golf course"],
            "keywords": ["tee times", "course fees"],
            "semantic_terms": ["booking slots", "green fees"],
            "requested_fields": ["price", "availability"],
        }
        knowledge = [
            {
                "type": "page",
                "title": "Booking and fees",
                "url": "https://alpha.example/booking",
                "text": "RAW PAGE CONTENT SHOULD NOT BE SENT TWICE " * 20,
                "excerpt": "Tee times can be booked online. Green fees start at ₹2,000.",
                "matched_fields": ["price", "availability"],
            }
        ]
        fake_completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content="Here is the evidence-based comparison.")
            )]
        )

        with patch(
            "app.api.chat_routes.understand_question",
            return_value=query_plan,
        ) as understand, patch(
            "app.api.chat_routes.retrieve_website_knowledge",
            side_effect=[knowledge, knowledge],
        ) as retrieve, patch("groq.Groq") as groq_client:
            groq_client.return_value.chat.completions.create.return_value = fake_completion

            response = self.client.post(
                "/websites/chat/compare",
                json={
                    "website_ids": self.website_ids,
                    "message": "Which club has lower green fees?",
                    "conversation_history": [
                        {"role": "user", "content": "Compare these two golf clubs."},
                        {"role": "assistant", "content": "We are comparing Alpha and Beta."},
                    ],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Here is the evidence-based comparison.")
        understand.assert_called_once_with(
            "Which club has lower green fees?",
            history=[
                {"role": "user", "content": "Compare these two golf clubs."},
            ],
        )
        self.assertEqual(retrieve.call_count, 2)
        for call in retrieve.call_args_list:
            self.assertEqual(call.kwargs["query_plan"], query_plan)

        prompt = groq_client.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ][-1]["content"]
        self.assertIn("Tee times can be booked online", prompt)
        self.assertNotIn("RAW PAGE CONTENT SHOULD NOT BE SENT TWICE", prompt)
        self.assertIn("Matched fields: price, availability", prompt)


if __name__ == "__main__":
    unittest.main()

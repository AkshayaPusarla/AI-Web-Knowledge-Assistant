import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.conversation_routes import router
from app.database.database import Base, get_db


class ConversationRouteTests(unittest.TestCase):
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

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_create_and_retrieve_conversation(self):
        created = self.client.post(
            "/chat/conversations/",
            json={"chat_type": "comparison", "website_ids": [1, 2, 2]},
        )
        self.assertEqual(created.status_code, 201)
        conversation = created.json()
        self.assertEqual(conversation["chat_type"], "comparison")
        self.assertEqual(conversation["website_ids"], [1, 2])

        retrieved = self.client.get(f"/chat/conversations/{conversation['id']}")
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.json()["messages"], [])

    def test_append_messages_and_update_summary(self):
        created = self.client.post(
            "/chat/conversations/",
            json={"chat_type": "general", "website_ids": []},
        )
        conversation_id = created.json()["id"]

        user_message = self.client.post(
            f"/chat/conversations/{conversation_id}/messages",
            json={"role": "user", "content": "Compare the three golf clubs."},
        )
        assistant_message = self.client.post(
            f"/chat/conversations/{conversation_id}/messages",
            json={
                "role": "assistant",
                "content": "Here is the comparison.",
                "sources": [{"type": "page", "url": "https://example.com"}],
            },
        )
        self.assertEqual(user_message.status_code, 201)
        self.assertEqual(assistant_message.status_code, 201)

        detail = self.client.get(
            f"/chat/conversations/{conversation_id}"
        ).json()
        self.assertEqual(
            [item["role"] for item in detail["messages"]],
            ["user", "assistant"],
        )
        self.assertEqual(
            detail["messages"][1]["sources"][0]["url"],
            "https://example.com",
        )
        self.assertEqual(detail["title"], "Compare the three golf clubs.")

        summary = self.client.patch(
            f"/chat/conversations/{conversation_id}/summary",
            json={"summary": "The user is comparing three golf clubs."},
        )
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(
            summary.json()["summary"],
            "The user is comparing three golf clubs.",
        )

    def test_list_conversations_and_unknown_id(self):
        created = self.client.post(
            "/chat/conversations/",
            json={"chat_type": "website", "website_ids": [7]},
        )
        self.assertEqual(created.status_code, 201)

        listed = self.client.get("/chat/conversations/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 1)

        missing = self.client.get("/chat/conversations/not-a-real-id")
        self.assertEqual(missing.status_code, 404)

    def test_message_cannot_be_added_to_unknown_conversation(self):
        response = self.client.post(
            "/chat/conversations/not-a-real-id/messages",
            json={"role": "user", "content": "Hello"},
        )
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()

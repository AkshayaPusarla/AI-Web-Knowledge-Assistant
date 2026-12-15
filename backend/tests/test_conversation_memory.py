import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.conversation import Conversation, ConversationMessage
from app.services.conversation_memory import save_chat_exchange


class ConversationMemoryTests(unittest.TestCase):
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
        self.db = self.SessionLocal()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_creates_conversation_and_saves_exchange(self):
        conversation_id = save_chat_exchange(
            db=self.db,
            conversation_id=None,
            chat_type="general",
            website_ids=[],
            question="Hello Cookie",
            answer="Hello! How can I help?",
            sources=[],
        )

        conversation = self.db.query(Conversation).filter_by(id=conversation_id).one()
        messages = (
            self.db.query(ConversationMessage)
            .filter_by(conversation_id=conversation_id)
            .order_by(ConversationMessage.id)
            .all()
        )

        self.assertEqual(conversation.chat_type, "general")
        self.assertEqual(conversation.title, "Hello Cookie")
        self.assertEqual([item.role for item in messages], ["user", "assistant"])
        self.assertEqual(messages[1].content, "Hello! How can I help?")

    def test_appends_exchange_to_existing_matching_conversation(self):
        conversation_id = save_chat_exchange(
            self.db, None, "website", [7], "First question", "First answer", []
        )
        returned_id = save_chat_exchange(
            self.db, conversation_id, "website", [7], "Follow-up", "Follow-up answer",
            [{"type": "page", "title": "About", "url": "https://example.com/about"}],
        )

        messages = (
            self.db.query(ConversationMessage)
            .filter_by(conversation_id=conversation_id)
            .order_by(ConversationMessage.id)
            .all()
        )
        self.assertEqual(returned_id, conversation_id)
        self.assertEqual(len(messages), 4)
        self.assertEqual(messages[-1].sources[0]["title"], "About")

    def test_rejects_conversation_with_different_chat_context(self):
        conversation_id = save_chat_exchange(
            self.db, None, "website", [7], "Question", "Answer", []
        )

        with self.assertRaises(HTTPException) as context:
            save_chat_exchange(
                self.db, conversation_id, "website", [8], "Another question",
                "Another answer", [],
            )

        self.assertEqual(context.exception.status_code, 409)
        self.assertEqual(
            self.db.query(ConversationMessage)
            .filter_by(conversation_id=conversation_id)
            .count(),
            2,
        )


if __name__ == "__main__":
    unittest.main()

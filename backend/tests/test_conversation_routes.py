import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.conversation_routes import router
from app.database.database import Base, get_db
from app.models.conversation import Conversation, ConversationMessage


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_create_and_retrieve_conversation(client):
    created = client.post(
        "/chat/conversations/",
        json={"chat_type": "comparison", "website_ids": [1, 2, 2]},
    )
    assert created.status_code == 201
    conversation = created.json()
    assert conversation["chat_type"] == "comparison"
    assert conversation["website_ids"] == [1, 2]

    retrieved = client.get(f"/chat/conversations/{conversation['id']}")
    assert retrieved.status_code == 200
    assert retrieved.json()["messages"] == []


def test_append_messages_and_update_summary(client):
    created = client.post(
        "/chat/conversations/",
        json={"chat_type": "general", "website_ids": []},
    )
    conversation_id = created.json()["id"]

    user_message = client.post(
        f"/chat/conversations/{conversation_id}/messages",
        json={"role": "user", "content": "Compare the three golf clubs."},
    )
    assistant_message = client.post(
        f"/chat/conversations/{conversation_id}/messages",
        json={
            "role": "assistant",
            "content": "Here is the comparison.",
            "sources": [{"type": "page", "url": "https://example.com"}],
        },
    )
    assert user_message.status_code == 201
    assert assistant_message.status_code == 201

    detail = client.get(f"/chat/conversations/{conversation_id}").json()
    assert [item["role"] for item in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["sources"][0]["url"] == "https://example.com"
    assert detail["title"] == "Compare the three golf clubs."

    summary = client.patch(
        f"/chat/conversations/{conversation_id}/summary",
        json={"summary": "The user is comparing three golf clubs."},
    )
    assert summary.status_code == 200
    assert summary.json()["summary"] == "The user is comparing three golf clubs."


def test_list_conversations_and_unknown_id(client):
    created = client.post(
        "/chat/conversations/",
        json={"chat_type": "website", "website_ids": [7]},
    )
    assert created.status_code == 201

    listed = client.get("/chat/conversations/")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    missing = client.get("/chat/conversations/not-a-real-id")
    assert missing.status_code == 404


def test_message_cannot_be_added_to_unknown_conversation(client):
    response = client.post(
        "/chat/conversations/not-a-real-id/messages",
        json={"role": "user", "content": "Hello"},
    )
    assert response.status_code == 404

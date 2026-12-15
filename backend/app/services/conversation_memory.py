from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.conversation import Conversation, ConversationMessage


def save_chat_exchange(
    db: Session,
    conversation_id: str | None,
    chat_type: str,
    website_ids: list[int],
    question: str,
    answer: str,
    sources: list[dict] | None = None,
) -> str:
    """Create or update a conversation and persist one successful exchange."""
    normalized_website_ids = list(dict.fromkeys(website_ids))
    conversation = None

    if conversation_id:
        conversation = (
            db.query(Conversation)
            .filter(Conversation.id == conversation_id)
            .first()
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        if conversation.chat_type != chat_type or conversation.website_ids != normalized_website_ids:
            raise HTTPException(
                status_code=409,
                detail="Conversation context does not match this chat request.",
            )
    else:
        conversation = Conversation(
            id=str(uuid4()),
            chat_type=chat_type,
            website_ids=normalized_website_ids,
        )
        db.add(conversation)
        db.flush()

    if not conversation.title:
        conversation.title = question.strip()[:80]

    conversation.updated_at = datetime.now(timezone.utc)
    db.add_all([
        ConversationMessage(
            conversation_id=conversation.id,
            role="user",
            content=question,
            sources=[],
        ),
        ConversationMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            sources=sources or [],
        ),
    ])
    db.commit()
    return conversation.id

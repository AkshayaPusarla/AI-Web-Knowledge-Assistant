from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.conversation import Conversation, ConversationMessage
from app.schemas.conversation_schema import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationMessageCreate,
    ConversationMessageResponse,
    ConversationResponse,
    ConversationSummaryUpdate,
)

router = APIRouter(prefix="/chat/conversations", tags=["Conversation Memory"])


@router.post("/", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(request: ConversationCreate, db: Session = Depends(get_db)):
    conversation = Conversation(
        id=str(uuid4()),
        title=request.title,
        chat_type=request.chat_type,
        website_ids=request.website_ids,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/", response_model=list[ConversationResponse])
def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return (
        db.query(Conversation)
        .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_conversation_message(
    conversation_id: str,
    request: ConversationMessageCreate,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    message = ConversationMessage(
        conversation_id=conversation_id,
        role=request.role,
        content=request.content,
        sources=request.sources,
    )
    conversation.updated_at = datetime.now(timezone.utc)
    if request.role == "user" and not conversation.title:
        conversation.title = request.content.strip()[:80]
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


@router.patch("/{conversation_id}/summary", response_model=ConversationResponse)
def update_conversation_summary(
    conversation_id: str,
    request: ConversationSummaryUpdate,
    db: Session = Depends(get_db),
):
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    conversation.summary = request.summary.strip()
    conversation.summary_updated_at = datetime.now(timezone.utc)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conversation)
    db.commit()
    return {"message": "Conversation deleted.", "conversation_id": conversation_id}


@router.delete("/")
def clear_conversation_history(db: Session = Depends(get_db)):
    conversations = db.query(Conversation).all()
    deleted_count = len(conversations)
    for conversation in conversations:
        db.delete(conversation)
    db.commit()
    return {"message": "Chat history cleared.", "deleted_count": deleted_count}

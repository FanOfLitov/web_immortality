from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc
from typing import List, Optional
from app.database import get_db
from app.models.user import User
from app.models.message import Message, Chat, ChatParticipant
from app.schemas.message import ChatCreate, ChatResponse, MessageCreate, MessageResponse, ChatParticipantResponse
from app.services.auth import get_current_user
from app.services.encryption import encryption_service
from app.services.email import email_service
import asyncio

router = APIRouter(prefix="/api/chats", tags=["messages"])


def get_or_create_direct_chat(db: Session, user1_id: str, user2_id: str) -> Chat:
    """Get existing direct chat or create new one."""
    # Find existing chat with both participants
    chat_ids = db.query(ChatParticipant.chat_id).filter(
        ChatParticipant.user_id == user1_id
    ).all()
    chat_ids = [c[0] for c in chat_ids]
    
    if chat_ids:
        # Check if user2 is also in any of these chats
        for chat_id in chat_ids:
            participants = db.query(ChatParticipant).filter(
                ChatParticipant.chat_id == chat_id
            ).all()
            participant_ids = [p.user_id for p in participants]
            if user2_id in participant_ids and len(participants) == 2:
                chat = db.query(Chat).filter(Chat.id == chat_id).first()
                if chat:
                    return chat
    
    # Create new chat
    chat = Chat(chat_type="direct")
    db.add(chat)
    db.flush()
    
    # Add participants
    for user_id in [user1_id, user2_id]:
        participant = ChatParticipant(chat_id=chat.id, user_id=user_id)
        db.add(participant)
    
    db.commit()
    db.refresh(chat)
    return chat


def build_chat_response(db: Session, chat: Chat, current_user: User) -> ChatResponse:
    """Build ChatResponse with participants, last message, and unread count."""
    participants = db.query(ChatParticipant).filter(
        ChatParticipant.chat_id == chat.id
    ).all()
    
    participant_responses = []
    for p in participants:
        user = db.query(User).filter(User.id == p.user_id).first()
        if user:
            participant_responses.append(ChatParticipantResponse(
                user_id=user.id,
                username=user.username,
                display_name=user.display_name,
                avatar_url=user.avatar_url,
                last_read_at=p.last_read_at
            ))
    
    # Get last message
    last_message = db.query(Message).filter(
        Message.chat_id == chat.id
    ).order_by(desc(Message.created_at)).first()
    
    last_message_response = None
    if last_message:
        sender = db.query(User).filter(User.id == last_message.sender_id).first()
        content = last_message.content
        if last_message.content_encrypted:
            try:
                content = encryption_service.decrypt(last_message.content_encrypted)
            except Exception:
                pass
        last_message_response = MessageResponse(
            id=last_message.id,
            chat_id=last_message.chat_id,
            sender_id=last_message.sender_id,
            sender_username=sender.username if sender else None,
            content=content,
            is_read=last_message.is_read,
            is_delivered=last_message.is_delivered,
            created_at=last_message.created_at
        )
    
    # Count unread messages
    unread_count = db.query(Message).filter(
        and_(
            Message.chat_id == chat.id,
            Message.sender_id != current_user.id,
            Message.is_read == False
        )
    ).count()
    
    return ChatResponse(
        id=chat.id,
        chat_type=chat.chat_type,
        name=chat.name,
        participants=participant_responses,
        last_message=last_message_response,
        unread_count=unread_count,
        created_at=chat.created_at,
        updated_at=chat.updated_at
    )


@router.get("", response_model=List[ChatResponse])
def get_chats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all chats for current user."""
    participations = db.query(ChatParticipant).filter(
        ChatParticipant.user_id == current_user.id
    ).all()
    
    chats = []
    for p in participations:
        chat = db.query(Chat).filter(Chat.id == p.chat_id).first()
        if chat:
            chats.append(build_chat_response(db, chat, current_user))
    
    # Sort by last message time
    chats.sort(
        key=lambda c: c.last_message.created_at if c.last_message else c.updated_at,
        reverse=True
    )
    
    return chats


@router.post("", response_model=ChatResponse)
def create_or_get_chat(
    chat_data: ChatCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new chat or get existing direct chat."""
    if len(chat_data.participant_ids) == 1:
        # Direct message - get or create
        target_user_id = chat_data.participant_ids[0]
        if target_user_id == current_user.id:
            raise HTTPException(status_code=400, detail="Cannot chat with yourself")
        
        target_user = db.query(User).filter(User.id == target_user_id).first()
        if not target_user:
            raise HTTPException(status_code=404, detail="User not found")
        
        chat = get_or_create_direct_chat(db, current_user.id, target_user_id)
    else:
        # Group chat
        chat = Chat(chat_type="group", name=chat_data.name)
        db.add(chat)
        db.flush()
        
        # Add all participants
        all_participants = chat_data.participant_ids + [current_user.id]
        for user_id in all_participants:
            participant = ChatParticipant(chat_id=chat.id, user_id=user_id)
            db.add(participant)
        
        db.commit()
        db.refresh(chat)
    
    return build_chat_response(db, chat, current_user)


@router.get("/{chat_id}", response_model=ChatResponse)
def get_chat(
    chat_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific chat."""
    # Verify user is participant
    participation = db.query(ChatParticipant).filter(
        and_(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    ).first()
    
    if not participation:
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    chat = db.query(Chat).filter(Chat.id == chat_id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    return build_chat_response(db, chat, current_user)


@router.get("/{chat_id}/messages", response_model=List[MessageResponse])
def get_messages(
    chat_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get messages from a chat."""
    # Verify user is participant
    participation = db.query(ChatParticipant).filter(
        and_(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    ).first()
    
    if not participation:
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    messages = db.query(Message).filter(
        Message.chat_id == chat_id
    ).order_by(Message.created_at).offset(offset).limit(limit).all()
    
    results = []
    for msg in messages:
        sender = db.query(User).filter(User.id == msg.sender_id).first()
        content = msg.content
        if msg.content_encrypted:
            try:
                content = encryption_service.decrypt(msg.content_encrypted)
            except Exception:
                pass
        
        results.append(MessageResponse(
            id=msg.id,
            chat_id=msg.chat_id,
            sender_id=msg.sender_id,
            sender_username=sender.username if sender else None,
            content=content,
            is_read=msg.is_read,
            is_delivered=msg.is_delivered,
            created_at=msg.created_at
        ))
    
    return results


@router.post("/{chat_id}/send", response_model=MessageResponse)
def send_message(
    chat_id: str,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a message to a chat."""
    # Verify user is participant
    participation = db.query(ChatParticipant).filter(
        and_(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    ).first()
    
    if not participation:
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    # Encrypt content
    content = message_data.content
    content_encrypted = None
    if current_user.encryption_enabled:
        content_encrypted = encryption_service.encrypt(content)
    
    message = Message(
        chat_id=chat_id,
        sender_id=current_user.id,
        content=content,
        content_encrypted=content_encrypted,
        is_delivered=False
    )
    db.add(message)
    
    # Update chat timestamp
    chat = db.query(Chat).filter(Chat.id == chat_id).first()
    chat.updated_at = message.created_at
    
    # Get other participants for notification
    other_participants = db.query(ChatParticipant).filter(
        and_(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id != current_user.id
        )
    ).all()
    
    db.commit()
    db.refresh(message)
    
    # Send email notifications asynchronously
    for p in other_participants:
        user = db.query(User).filter(User.id == p.user_id).first()
        if user and user.email_notifications:
            asyncio.create_task(
                email_service.send_new_message(
                    to=user.email,
                    username=user.username,
                    sender_name=current_user.display_name or current_user.username,
                    message_preview=message_data.content
                )
            )
    
    return MessageResponse(
        id=message.id,
        chat_id=message.chat_id,
        sender_id=message.sender_id,
        sender_username=current_user.username,
        content=content,
        is_read=message.is_read,
        is_delivered=message.is_delivered,
        created_at=message.created_at
    )


@router.put("/{chat_id}/read")
def mark_as_read(
    chat_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark all messages in chat as read."""
    # Verify user is participant
    participation = db.query(ChatParticipant).filter(
        and_(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == current_user.id
        )
    ).first()
    
    if not participation:
        raise HTTPException(status_code=403, detail="Not a participant of this chat")
    
    # Mark messages as read
    db.query(Message).filter(
        and_(
            Message.chat_id == chat_id,
            Message.sender_id != current_user.id,
            Message.is_read == False
        )
    ).update({"is_read": True})
    
    # Update last read timestamp
    participation.last_read_at = message.created_at if 'message' in dir() else None
    
    db.commit()
    
    return {"message": "Messages marked as read"}

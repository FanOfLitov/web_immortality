from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class ChatCreate(BaseModel):
    participant_ids: List[str] = Field(..., min_items=1)
    name: Optional[str] = None  # For group chats


class ChatParticipantResponse(BaseModel):
    user_id: str
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    last_read_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class ChatResponse(BaseModel):
    id: str
    chat_type: str
    name: Optional[str] = None
    participants: List[ChatParticipantResponse] = []
    last_message: Optional["MessageResponse"] = None
    unread_count: int = 0
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class MessageResponse(BaseModel):
    id: str
    chat_id: str
    sender_id: str
    sender_username: Optional[str] = None
    content: str
    is_read: bool
    is_delivered: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Update forward references
ChatResponse.model_rebuild()

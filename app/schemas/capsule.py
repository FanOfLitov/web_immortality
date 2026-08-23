from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class CapsuleType(str, Enum):
    MESSAGE = "message"
    WALL_POST = "wall_post"
    POLL = "poll"


class CapsuleCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    unlock_at: datetime
    capsule_type: CapsuleType = CapsuleType.MESSAGE
    target_user_id: Optional[str] = None
    poll_id: Optional[str] = None


class CapsuleResponse(BaseModel):
    id: str
    author_id: str
    author_username: Optional[str] = None
    author_display_name: Optional[str] = None
    content: str
    unlock_at: datetime
    unlocked: bool
    unlocked_at: Optional[datetime] = None
    capsule_type: str
    target_user_id: Optional[str] = None
    created_at: datetime
    
    class Config:
        from_attributes = True

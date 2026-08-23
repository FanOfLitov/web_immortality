from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    wall_owner_id: Optional[str] = None
    is_anonymous: bool = False


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    is_anonymous: bool = False


class AuthorInfo(BaseModel):
    id: str
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    is_anonymous: bool = False


class CommentResponse(BaseModel):
    id: str
    author: AuthorInfo
    content: str
    is_anonymous: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class ReactionInfo(BaseModel):
    type: str
    count: int
    user_reacted: bool


class PostResponse(BaseModel):
    id: str
    author: AuthorInfo
    wall_owner: Optional[AuthorInfo] = None
    content: str
    is_anonymous: bool
    is_from_capsule: bool
    capsule_unlock_date: Optional[datetime] = None
    reactions: List[ReactionInfo] = []
    comments_count: int = 0
    created_at: datetime
    
    class Config:
        from_attributes = True

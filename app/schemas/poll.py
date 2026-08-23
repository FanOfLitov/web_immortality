from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from datetime import datetime


class PollCreate(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    options: List[str] = Field(..., min_items=2, max_items=10)
    category: Optional[str] = None
    closes_at: datetime
    points_stake: int = Field(default=0, ge=0)


class PollResponse(BaseModel):
    id: str
    author_id: str
    author_username: Optional[str] = None
    author_display_name: Optional[str] = None
    question: str
    options: List[str]
    category: Optional[str] = None
    closes_at: datetime
    is_closed: bool
    total_votes: int = 0
    user_vote: Optional[int] = None  # Option index if user voted
    results: Optional[List[int]] = None  # Vote counts per option
    created_at: datetime
    
    class Config:
        from_attributes = True


class PollVoteCreate(BaseModel):
    option_index: int = Field(..., ge=0)
    points_stake: int = Field(default=0, ge=0)


class PollResults(BaseModel):
    poll_id: str
    question: str
    options: List[str]
    total_votes: int
    results: List[int]  # Vote counts per option
    percentages: List[float]  # Percentage per option
    winner_index: Optional[int] = None
    is_closed: bool
    closes_at: datetime
    
    class Config:
        from_attributes = True

import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, Integer, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base


class Poll(Base):
    __tablename__ = "polls"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    author_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    question = Column(Text, nullable=False)
    options = Column(JSON, nullable=False)  # List of option strings
    category = Column(String(50), nullable=True)  # sports, politics, tech, entertainment, other
    closes_at = Column(DateTime, nullable=False, index=True)
    is_closed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    author = relationship("User", back_populates="polls")
    votes = relationship("PollVote", back_populates="poll")
    capsule = relationship("Capsule", back_populates="poll", uselist=False)
    
    def __repr__(self):
        return f"<Poll {self.id[:8]}>"


class PollVote(Base):
    __tablename__ = "poll_votes"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    poll_id = Column(String(36), ForeignKey("polls.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    option_index = Column(Integer, nullable=False)
    points_stake = Column(Integer, default=0)  # Optional reputation points stake
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    poll = relationship("Poll", back_populates="votes")
    user = relationship("User", back_populates="votes")
    
    def __repr__(self):
        return f"<PollVote {self.poll_id[:8]} by {self.user_id[:8]}>"

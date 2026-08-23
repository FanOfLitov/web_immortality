import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime, Text, ForeignKey, Enum
from sqlalchemy.orm import relationship
from app.database import Base
import enum


class CapsuleType(str, enum.Enum):
    MESSAGE = "message"
    WALL_POST = "wall_post"
    POLL = "poll"


class Capsule(Base):
    __tablename__ = "capsules"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    author_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    content_encrypted = Column(Text, nullable=True)
    unlock_at = Column(DateTime, nullable=False, index=True)
    unlocked = Column(Boolean, default=False, index=True)
    unlocked_at = Column(DateTime, nullable=True)
    capsule_type = Column(String(20), default=CapsuleType.MESSAGE.value)
    target_user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    poll_id = Column(String(36), ForeignKey("polls.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    author = relationship("User", back_populates="capsules", foreign_keys=[author_id])
    target_user = relationship("User", foreign_keys=[target_user_id])
    poll = relationship("Poll", back_populates="capsule")
    
    def __repr__(self):
        return f"<Capsule {self.id[:8]} unlocked={self.unlocked}>"

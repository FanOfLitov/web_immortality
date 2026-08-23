import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, Integer, DateTime, Text, Enum
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import relationship
from app.database import Base
import enum


class PrivacyLevel(str, enum.Enum):
    PUBLIC = "public"
    HIDDEN = "hidden"
    ANONYMOUS = "anonymous"


class User(Base):
    __tablename__ = "users"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False)
    email_encrypted = Column(Text, nullable=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(100), nullable=True)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    is_anonymous = Column(Boolean, default=False)
    privacy_level = Column(String(20), default=PrivacyLevel.PUBLIC.value)
    encryption_enabled = Column(Boolean, default=True)
    reputation = Column(Integer, default=0)
    email_notifications = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    capsules = relationship("Capsule", back_populates="author", foreign_keys="Capsule.author_id")
    polls = relationship("Poll", back_populates="author")
    posts = relationship("Post", back_populates="author", foreign_keys="Post.author_id")
    comments = relationship("Comment", back_populates="author")
    votes = relationship("PollVote", back_populates="user")
    messages = relationship("Message", back_populates="sender")
    sent_messages = relationship("ChatParticipant", back_populates="user")
    wall_posts = relationship("Post", back_populates="wall_owner", foreign_keys="Post.wall_owner_id")
    
    def __repr__(self):
        return f"<User {self.username}>"


class Follow(Base):
    __tablename__ = "follows"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    follower_id = Column(String(36), nullable=False, index=True)
    following_id = Column(String(36), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

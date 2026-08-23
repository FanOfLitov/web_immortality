import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey, JSON, Boolean
from sqlalchemy.orm import relationship
from app.database import Base


class Post(Base):
    __tablename__ = "posts"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    author_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    wall_owner_id = Column(String(36), ForeignKey("users.id"), nullable=True)  # NULL = own wall
    content = Column(Text, nullable=False)
    is_anonymous = Column(Boolean, default=False)
    is_from_capsule = Column(Boolean, default=False)
    capsule_id = Column(String(36), ForeignKey("capsules.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    author = relationship("User", back_populates="posts", foreign_keys=[author_id])
    wall_owner = relationship("User", foreign_keys=[wall_owner_id])
    comments = relationship("Comment", back_populates="post", cascade="all, delete-orphan")
    reactions = relationship("Reaction", back_populates="post", cascade="all, delete-orphan")
    capsule = relationship("Capsule")
    
    def __repr__(self):
        return f"<Post {self.id[:8]}>"


class Comment(Base):
    __tablename__ = "comments"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False, index=True)
    author_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False)
    is_anonymous = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    post = relationship("Post", back_populates="comments")
    author = relationship("User", back_populates="comments")
    
    def __repr__(self):
        return f"<Comment {self.id[:8]}>"


class Reaction(Base):
    __tablename__ = "reactions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    reaction_type = Column(String(20), default="like")  # like, love, wow, sad, angry
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    post = relationship("Post", back_populates="reactions")
    user = relationship("User")
    
    def __repr__(self):
        return f"<Reaction {self.reaction_type} on {self.post_id[:8]}>"

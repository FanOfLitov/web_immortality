from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc, func
from datetime import datetime, timedelta
from app.models.user import User, Follow
from app.models.capsule import Capsule
from app.models.poll import Poll, PollVote
from app.models.post import Post, Reaction
from app.config import get_settings

settings = get_settings()


class RecommendationService:
    """Service for generating content recommendations."""
    
    @staticmethod
    def get_unlocked_capsules_feed(
        db: Session,
        user_id: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> List[dict]:
        """Get feed of unlocked capsules for recommendations."""
        capsules = db.query(Capsule).filter(
            Capsule.unlocked == True
        ).order_by(
            desc(Capsule.unlocked_at)
        ).offset(offset).limit(limit).all()
        
        results = []
        for capsule in capsules:
            author = db.query(User).filter(User.id == capsule.author_id).first()
            results.append({
                "id": capsule.id,
                "type": "capsule",
                "content": capsule.content,
                "author": {
                    "id": author.id if author else None,
                    "username": author.username if author else "unknown",
                    "display_name": author.display_name,
                    "avatar_url": author.avatar_url,
                    "is_anonymous": author.is_anonymous if author else True
                },
                "created_at": capsule.created_at,
                "unlocked_at": capsule.unlocked_at,
                "is_from_past": True
            })
        
        return results
    
    @staticmethod
    def get_active_polls(
        db: Session,
        user_id: Optional[str] = None,
        limit: int = 10
    ) -> List[dict]:
        """Get active prediction polls for recommendations."""
        now = datetime.utcnow()
        polls = db.query(Poll).filter(
            and_(
                Poll.is_closed == False,
                Poll.closes_at > now
            )
        ).order_by(
            desc(Poll.closes_at)
        ).limit(limit).all()
        
        results = []
        for poll in polls:
            author = db.query(User).filter(User.id == poll.author_id).first()
            
            # Check if user has voted
            user_vote = None
            if user_id:
                vote = db.query(PollVote).filter(
                    and_(
                        PollVote.poll_id == poll.id,
                        PollVote.user_id == user_id
                    )
                ).first()
                user_vote = vote.option_index if vote else None
            
            # Count total votes
            total_votes = db.query(PollVote).filter(
                PollVote.poll_id == poll.id
            ).count()
            
            results.append({
                "id": poll.id,
                "type": "poll",
                "question": poll.question,
                "options": poll.options,
                "category": poll.category,
                "closes_at": poll.closes_at,
                "author": {
                    "id": author.id if author else None,
                    "username": author.username if author else "unknown",
                    "display_name": author.display_name,
                    "is_anonymous": author.is_anonymous if author else True
                },
                "total_votes": total_votes,
                "user_vote": user_vote
            })
        
        return results
    
    @staticmethod
    def get_wall_posts_feed(
        db: Session,
        user_id: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> List[dict]:
        """Get feed of wall posts for recommendations."""
        posts = db.query(Post).filter(
            Post.capsule_id.is_(None)  # Exclude capsule-generated posts
        ).order_by(
            desc(Post.created_at)
        ).offset(offset).limit(limit).all()
        
        results = []
        for post in posts:
            author = db.query(User).filter(User.id == post.author_id).first()
            wall_owner = db.query(User).filter(User.id == post.wall_owner_id).first() if post.wall_owner_id else None
            
            # Count reactions and comments
            reactions_count = db.query(Reaction).filter(Reaction.post_id == post.id).count()
            comments_count = db.query(Post).filter(
                Post.capsule_id == post.id  # This is wrong, need Comment count
            ).count()
            
            # Get reaction breakdown
            reactions = db.query(
                Reaction.reaction_type,
                func.count(Reaction.id).label("count")
            ).filter(Reaction.post_id == post.id).group_by(
                Reaction.reaction_type
            ).all()
            
            results.append({
                "id": post.id,
                "type": "post",
                "content": post.content,
                "author": {
                    "id": author.id if author else None,
                    "username": author.username if author else "unknown",
                    "display_name": author.display_name,
                    "avatar_url": author.avatar_url,
                    "is_anonymous": post.is_anonymous
                },
                "wall_owner": {
                    "id": wall_owner.id if wall_owner else None,
                    "username": wall_owner.username if wall_owner else None
                } if wall_owner else None,
                "reactions": [{"type": r[0], "count": r[1]} for r in reactions],
                "reactions_count": reactions_count,
                "comments_count": 0,
                "created_at": post.created_at,
                "is_from_past": post.is_from_capsule
            })
        
        return results
    
    @staticmethod
    def get_recommended_users(
        db: Session,
        user_id: str,
        limit: int = 10
    ) -> List[dict]:
        """Get recommended users to follow based on connections."""
        # Get users that current user's followers follow
        following_ids = db.query(Follow.following_id).filter(
            Follow.follower_id == user_id
        ).all()
        following_ids = [f[0] for f in following_ids]
        
        # Get users followed by people the user follows
        suggested_ids = db.query(Follow.following_id).filter(
            and_(
                Follow.follower_id.in_(following_ids),
                Follow.following_id != user_id,
                ~Follow.following_id.in_(following_ids)
            )
        ).group_by(Follow.following_id).limit(limit).all()
        suggested_ids = [s[0] for s in suggested_ids]
        
        # If not enough suggestions, get popular users
        if len(suggested_ids) < limit:
            popular_ids = db.query(User.id).order_by(
                desc(User.reputation)
            ).limit(limit * 2).all()
            popular_ids = [p[0] for p in popular_ids]
            suggested_ids = list(set(suggested_ids + popular_ids))[:limit]
        
        users = db.query(User).filter(User.id.in_(suggested_ids)).all()
        
        results = []
        for user in users:
            followers_count = db.query(Follow).filter(
                Follow.following_id == user.id
            ).count()
            
            results.append({
                "id": user.id,
                "username": user.username,
                "display_name": user.display_name,
                "avatar_url": user.avatar_url,
                "bio": user.bio[:100] if user.bio else None,
                "reputation": user.reputation,
                "followers_count": followers_count,
                "is_anonymous": user.is_anonymous
            })
        
        return results
    
    @staticmethod
    def get_user_feed(
        db: Session,
        user_id: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> List[dict]:
        """Get personalized feed for a user."""
        feed = []
        
        # Add unlocked capsules
        capsules = RecommendationService.get_unlocked_capsules_feed(db, user_id, limit, offset)
        feed.extend(capsules)
        
        # Add active polls
        polls = RecommendationService.get_active_polls(db, user_id, 5)
        feed.extend(polls)
        
        # Add wall posts
        posts = RecommendationService.get_wall_posts_feed(db, user_id, limit, offset)
        feed.extend(posts)
        
        # Sort by date (most recent first)
        def get_date(item):
            if item["type"] == "poll":
                return item.get("closes_at", datetime.min)
            return item.get("created_at", item.get("unlocked_at", datetime.min))
        
        feed.sort(key=get_date, reverse=True)
        
        return feed[:limit]

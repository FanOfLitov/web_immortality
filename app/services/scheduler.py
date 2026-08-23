from datetime import datetime
from typing import Optional, Callable, Any
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.database import SessionLocal
from app.models.capsule import Capsule
from app.models.poll import Poll, PollVote
from app.models.user import User
from app.services.email import email_service
import asyncio

scheduler = AsyncIOScheduler()


def unlock_capsules():
    """Check and unlock capsules that have reached their unlock time."""
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        # Find capsules that should be unlocked
        capsules = db.query(Capsule).filter(
            and_(
                Capsule.unlocked == False,
                Capsule.unlock_at <= now
            )
        ).all()
        
        for capsule in capsules:
            capsule.unlocked = True
            capsule.unlocked_at = now
            
            # If it's a wall post, create the post
            if capsule.capsule_type == "wall_post":
                from app.models.post import Post
                post = Post(
                    author_id=capsule.author_id,
                    wall_owner_id=capsule.target_user_id,
                    content=capsule.content,
                    is_from_capsule=True,
                    capsule_id=capsule.id
                )
                db.add(post)
            
            # Send email notification to author
            if capsule.author and capsule.author.email_notifications:
                asyncio.create_task(
                    email_service.send_capsule_unlocked(
                        to=capsule.author.email,
                        username=capsule.author.username,
                        capsule_preview=capsule.content
                    )
                )
            
            # If targeted, notify target user
            if capsule.target_user_id:
                target = db.query(User).filter(User.id == capsule.target_user_id).first()
                if target and target.email_notifications:
                    asyncio.create_task(
                        email_service.send_capsule_unlocked(
                            to=target.email,
                            username=target.username,
                            capsule_preview=capsule.content
                        )
                    )
        
        db.commit()
        
    except Exception as e:
        print(f"[Scheduler] Error unlocking capsules: {e}")
        db.rollback()
    finally:
        db.close()


def close_expired_polls():
    """Close polls that have reached their end time."""
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        # Find polls that should be closed
        polls = db.query(Poll).filter(
            and_(
                Poll.is_closed == False,
                Poll.closes_at <= now
            )
        ).all()
        
        for poll in polls:
            poll.is_closed = True
            
            # Find the winning option
            votes = db.query(PollVote).filter(PollVote.poll_id == poll.id).all()
            if votes:
                vote_counts = {}
                for vote in votes:
                    vote_counts[vote.option_index] = vote_counts.get(vote.option_index, 0) + 1
                winner_index = max(vote_counts, key=vote_counts.get)
                
                # Reward the author with reputation
                if poll.author:
                    poll.author.reputation += 10
                
                # Reward correct predictors
                correct_predictors = [v for v in votes if v.option_index == winner_index]
                for correct_vote in correct_predictors:
                    if correct_vote.user:
                        points_earned = 10 + correct_vote.points_stake * 2
                        correct_vote.user.reputation += points_earned
            
            # Send email notification to author
            if poll.author and poll.author.email_notifications:
                winner_option = poll.options[winner_index] if votes else "No votes"
                asyncio.create_task(
                    email_service.send_poll_results(
                        to=poll.author.email,
                        username=poll.author.username,
                        poll_question=poll.question,
                        winner_option=winner_option
                    )
                )
        
        db.commit()
        
    except Exception as e:
        print(f"[Scheduler] Error closing polls: {e}")
        db.rollback()
    finally:
        db.close()


class SchedulerService:
    """Service for managing scheduled tasks."""
    
    @staticmethod
    def start():
        """Start the scheduler."""
        # Add capsule unlock job
        scheduler.add_job(
            unlock_capsules,
            IntervalTrigger(seconds=60),
            id="unlock_capsules",
            replace_existing=True
        )
        
        # Add poll closing job
        scheduler.add_job(
            close_expired_polls,
            IntervalTrigger(seconds=300),
            id="close_expired_polls",
            replace_existing=True
        )
        
        scheduler.start()
        print("[Scheduler] Started")
    
    @staticmethod
    def stop():
        """Stop the scheduler."""
        scheduler.shutdown()
        print("[Scheduler] Stopped")

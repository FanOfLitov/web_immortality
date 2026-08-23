from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc, func
from typing import List
from datetime import datetime
from app.database import get_db
from app.models.user import User
from app.models.poll import Poll, PollVote
from app.schemas.poll import PollCreate, PollResponse, PollVoteCreate, PollResults
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/polls", tags=["polls"])


@router.post("", response_model=PollResponse)
def create_poll(
    poll_data: PollCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new prediction poll."""
    # Validate close time
    if poll_data.closes_at <= datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Poll must close in the future"
        )
    
    # Validate options
    if len(poll_data.options) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Poll must have at least 2 options"
        )
    
    # Check reputation
    if poll_data.points_stake > current_user.reputation:
        raise HTTPException(
            status_code=400,
            detail="Not enough reputation points for stake"
        )
    
    poll = Poll(
        author_id=current_user.id,
        question=poll_data.question,
        options=poll_data.options,
        category=poll_data.category,
        closes_at=poll_data.closes_at
    )
    db.add(poll)
    
    # Deduct reputation if staking
    if poll_data.points_stake > 0:
        current_user.reputation -= poll_data.points_stake
    
    db.commit()
    db.refresh(poll)
    
    return PollResponse(
        id=poll.id,
        author_id=poll.author_id,
        author_username=current_user.username,
        author_display_name=current_user.display_name,
        question=poll.question,
        options=poll.options,
        category=poll.category,
        closes_at=poll.closes_at,
        is_closed=poll.is_closed,
        total_votes=0,
        user_vote=None,
        results=None,
        created_at=poll.created_at
    )


@router.get("", response_model=List[PollResponse])
def get_polls(
    active_only: bool = True,
    category: str = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get list of polls."""
    query = db.query(Poll)
    
    if active_only:
        query = query.filter(
            and_(
                Poll.is_closed == False,
                Poll.closes_at > datetime.utcnow()
            )
        )
    
    if category:
        query = query.filter(Poll.category == category)
    
    polls = query.order_by(desc(Poll.created_at)).offset(offset).limit(limit).all()
    
    results = []
    for poll in polls:
        author = db.query(User).filter(User.id == poll.author_id).first()
        
        # Check if user voted
        user_vote = db.query(PollVote).filter(
            and_(
                PollVote.poll_id == poll.id,
                PollVote.user_id == current_user.id
            )
        ).first()
        
        # Count votes
        total_votes = db.query(PollVote).filter(
            PollVote.poll_id == poll.id
        ).count()
        
        results.append(PollResponse(
            id=poll.id,
            author_id=poll.author_id,
            author_username=author.username if author else None,
            author_display_name=author.display_name if author else None,
            question=poll.question,
            options=poll.options,
            category=poll.category,
            closes_at=poll.closes_at,
            is_closed=poll.is_closed,
            total_votes=total_votes,
            user_vote=user_vote.option_index if user_vote else None,
            results=None,
            created_at=poll.created_at
        ))
    
    return results


@router.get("/categories")
def get_categories():
    """Get list of poll categories."""
    return [
        {"id": "sports", "name": "Sports", "icon": "🏆"},
        {"id": "politics", "name": "Politics", "icon": "🏛️"},
        {"id": "tech", "name": "Technology", "icon": "💻"},
        {"id": "entertainment", "name": "Entertainment", "icon": "🎬"},
        {"id": "science", "name": "Science", "icon": "🔬"},
        {"id": "other", "name": "Other", "icon": "📊"}
    ]


@router.get("/{poll_id}", response_model=PollResponse)
def get_poll(
    poll_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific poll."""
    poll = db.query(Poll).filter(Poll.id == poll_id).first()
    
    if not poll:
        raise HTTPException(status_code=404, detail="Poll not found")
    
    author = db.query(User).filter(User.id == poll.author_id).first()
    
    # Check if user voted
    user_vote = db.query(PollVote).filter(
        and_(
            PollVote.poll_id == poll.id,
            PollVote.user_id == current_user.id
        )
    ).first()
    
    # Count votes
    total_votes = db.query(PollVote).filter(
        PollVote.poll_id == poll.id
    ).count()
    
    # Get results if poll is closed or user voted
    results = None
    if poll.is_closed or user_vote:
        votes = db.query(PollVote).filter(PollVote.poll_id == poll.id).all()
        vote_counts = [0] * len(poll.options)
        for vote in votes:
            if 0 <= vote.option_index < len(vote_counts):
                vote_counts[vote.option_index] += 1
        results = vote_counts
    
    return PollResponse(
        id=poll.id,
        author_id=poll.author_id,
        author_username=author.username if author else None,
        author_display_name=author.display_name if author else None,
        question=poll.question,
        options=poll.options,
        category=poll.category,
        closes_at=poll.closes_at,
        is_closed=poll.is_closed,
        total_votes=total_votes,
        user_vote=user_vote.option_index if user_vote else None,
        results=results,
        created_at=poll.created_at
    )


@router.post("/{poll_id}/vote", response_model=PollResponse)
def vote(
    poll_id: str,
    vote_data: PollVoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Vote on a poll."""
    poll = db.query(Poll).filter(Poll.id == poll_id).first()
    
    if not poll:
        raise HTTPException(status_code=404, detail="Poll not found")
    
    if poll.is_closed:
        raise HTTPException(status_code=400, detail="Poll is closed")
    
    if poll.closes_at <= datetime.utcnow():
        raise HTTPException(status_code=400, detail="Poll voting period has ended")
    
    # Check if already voted
    existing_vote = db.query(PollVote).filter(
        and_(
            PollVote.poll_id == poll.id,
            PollVote.user_id == current_user.id
        )
    ).first()
    
    if existing_vote:
        raise HTTPException(status_code=400, detail="Already voted on this poll")
    
    # Validate option index
    if vote_data.option_index < 0 or vote_data.option_index >= len(poll.options):
        raise HTTPException(status_code=400, detail="Invalid option index")
    
    # Check reputation for stake
    if vote_data.points_stake > current_user.reputation:
        raise HTTPException(status_code=400, detail="Not enough reputation points")
    
    # Create vote
    vote = PollVote(
        poll_id=poll.id,
        user_id=current_user.id,
        option_index=vote_data.option_index,
        points_stake=vote_data.points_stake
    )
    db.add(vote)
    
    # Deduct reputation if staking
    if vote_data.points_stake > 0:
        current_user.reputation -= vote_data.points_stake
    
    db.commit()
    db.refresh(poll)
    
    # Return updated poll
    author = db.query(User).filter(User.id == poll.author_id).first()
    total_votes = db.query(PollVote).filter(
        PollVote.poll_id == poll.id
    ).count()
    
    # Calculate results
    votes = db.query(PollVote).filter(PollVote.poll_id == poll.id).all()
    vote_counts = [0] * len(poll.options)
    for v in votes:
        if 0 <= v.option_index < len(vote_counts):
            vote_counts[v.option_index] += 1
    
    return PollResponse(
        id=poll.id,
        author_id=poll.author_id,
        author_username=author.username if author else None,
        author_display_name=author.display_name if author else None,
        question=poll.question,
        options=poll.options,
        category=poll.category,
        closes_at=poll.closes_at,
        is_closed=poll.is_closed,
        total_votes=total_votes,
        user_vote=vote_data.option_index,
        results=vote_counts,
        created_at=poll.created_at
    )


@router.get("/{poll_id}/results", response_model=PollResults)
def get_results(
    poll_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get detailed poll results."""
    poll = db.query(Poll).filter(Poll.id == poll_id).first()
    
    if not poll:
        raise HTTPException(status_code=404, detail="Poll not found")
    
    # Get all votes
    votes = db.query(PollVote).filter(PollVote.poll_id == poll.id).all()
    vote_counts = [0] * len(poll.options)
    for vote in votes:
        if 0 <= vote.option_index < len(vote_counts):
            vote_counts[vote.option_index] += 1
    
    # Calculate percentages
    total = sum(vote_counts) or 1
    percentages = [round((count / total) * 100, 1) for count in vote_counts]
    
    # Find winner
    winner_index = None
    if poll.is_closed or total > 0:
        winner_index = vote_counts.index(max(vote_counts))
    
    return PollResults(
        poll_id=poll.id,
        question=poll.question,
        options=poll.options,
        total_votes=total,
        results=vote_counts,
        percentages=percentages,
        winner_index=winner_index,
        is_closed=poll.is_closed,
        closes_at=poll.closes_at
    )

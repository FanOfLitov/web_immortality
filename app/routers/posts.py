from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc, func
from typing import List, Optional
from app.database import get_db
from app.models.user import User
from app.models.post import Post, Comment, Reaction
from app.schemas.post import PostCreate, PostResponse, CommentCreate, CommentResponse, AuthorInfo
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/posts", tags=["posts"])


@router.post("", response_model=PostResponse)
def create_post(
    post_data: PostCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new wall post."""
    # Validate wall owner if specified
    wall_owner_id = post_data.wall_owner_id
    if wall_owner_id:
        wall_owner = db.query(User).filter(User.id == wall_owner_id).first()
        if not wall_owner:
            raise HTTPException(status_code=404, detail="Wall owner not found")
    
    post = Post(
        author_id=current_user.id,
        wall_owner_id=wall_owner_id,
        content=post_data.content,
        is_anonymous=post_data.is_anonymous or current_user.is_anonymous
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    
    # Build author info
    author_info = AuthorInfo(
        id=current_user.id,
        username=current_user.username,
        display_name=current_user.display_name,
        avatar_url=current_user.avatar_url,
        is_anonymous=post.is_anonymous
    )
    
    wall_owner_info = None
    if wall_owner_id:
        wall_owner = db.query(User).filter(User.id == wall_owner_id).first()
        wall_owner_info = AuthorInfo(
            id=wall_owner.id,
            username=wall_owner.username,
            display_name=wall_owner.display_name,
            avatar_url=wall_owner.avatar_url,
            is_anonymous=wall_owner.is_anonymous
        )
    
    return PostResponse(
        id=post.id,
        author=author_info,
        wall_owner=wall_owner_info,
        content=post.content,
        is_anonymous=post.is_anonymous,
        is_from_capsule=post.is_from_capsule,
        capsule_unlock_date=None,
        reactions=[],
        comments_count=0,
        created_at=post.created_at
    )


@router.get("", response_model=List[PostResponse])
def get_posts(
    wall_owner_id: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get wall posts, optionally filtered by owner."""
    query = db.query(Post).filter(Post.capsule_id.is_(None))  # Exclude capsule posts
    
    if wall_owner_id:
        query = query.filter(Post.wall_owner_id == wall_owner_id)
    
    posts = query.order_by(desc(Post.created_at)).offset(offset).limit(limit).all()
    
    return [_build_post_response(db, post) for post in posts]


@router.get("/{post_id}", response_model=PostResponse)
def get_post(
    post_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    return _build_post_response(db, post)


@router.delete("/{post_id}")
def delete_post(
    post_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a post."""
    post = db.query(Post).filter(
        and_(
            Post.id == post_id,
            Post.author_id == current_user.id
        )
    ).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found or not authorized")
    
    db.delete(post)
    db.commit()
    
    return {"message": "Post deleted"}


@router.post("/{post_id}/react")
def react_to_post(
    post_id: str,
    reaction_type: str = Query("like"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add or toggle reaction to a post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    # Check existing reaction
    existing = db.query(Reaction).filter(
        and_(
            Reaction.post_id == post_id,
            Reaction.user_id == current_user.id
        )
    ).first()
    
    if existing:
        if existing.reaction_type == reaction_type:
            # Toggle off
            db.delete(existing)
            message = "Reaction removed"
        else:
            # Change reaction
            existing.reaction_type = reaction_type
            message = "Reaction updated"
    else:
        # New reaction
        reaction = Reaction(
            post_id=post_id,
            user_id=current_user.id,
            reaction_type=reaction_type
        )
        db.add(reaction)
        message = "Reaction added"
    
    db.commit()
    
    return {"message": message}


@router.post("/{post_id}/comment", response_model=CommentResponse)
def add_comment(
    post_id: str,
    comment_data: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add a comment to a post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    comment = Comment(
        post_id=post_id,
        author_id=current_user.id,
        content=comment_data.content,
        is_anonymous=comment_data.is_anonymous or current_user.is_anonymous
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    
    author_info = AuthorInfo(
        id=current_user.id,
        username=current_user.username,
        display_name=current_user.display_name,
        avatar_url=current_user.avatar_url,
        is_anonymous=comment.is_anonymous
    )
    
    return CommentResponse(
        id=comment.id,
        author=author_info,
        content=comment.content,
        is_anonymous=comment.is_anonymous,
        created_at=comment.created_at
    )


@router.get("/{post_id}/comments", response_model=List[CommentResponse])
def get_comments(
    post_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get comments for a post."""
    comments = db.query(Comment).filter(
        Comment.post_id == post_id
    ).order_by(Comment.created_at).offset(offset).limit(limit).all()
    
    results = []
    for comment in comments:
        author = db.query(User).filter(User.id == comment.author_id).first()
        author_info = AuthorInfo(
            id=author.id,
            username=author.username,
            display_name=author.display_name,
            avatar_url=author.avatar_url,
            is_anonymous=comment.is_anonymous
        )
        results.append(CommentResponse(
            id=comment.id,
            author=author_info,
            content=comment.content,
            is_anonymous=comment.is_anonymous,
            created_at=comment.created_at
        ))
    
    return results


def _build_post_response(db: Session, post: Post) -> PostResponse:
    """Build a PostResponse from a Post model."""
    author = db.query(User).filter(User.id == post.author_id).first()
    
    author_info = AuthorInfo(
        id=author.id if author else None,
        username=author.username if author else "unknown",
        display_name=author.display_name if author and not post.is_anonymous else None,
        avatar_url=author.avatar_url if author else None,
        is_anonymous=post.is_anonymous
    )
    
    wall_owner_info = None
    if post.wall_owner_id:
        wall_owner = db.query(User).filter(User.id == post.wall_owner_id).first()
        if wall_owner:
            wall_owner_info = AuthorInfo(
                id=wall_owner.id,
                username=wall_owner.username,
                display_name=wall_owner.display_name if not wall_owner.is_anonymous else None,
                avatar_url=wall_owner.avatar_url,
                is_anonymous=wall_owner.is_anonymous
            )
    
    # Get reactions
    reactions_query = db.query(
        Reaction.reaction_type,
        func.count(Reaction.id).label("count")
    ).filter(Reaction.post_id == post.id).group_by(Reaction.reaction_type).all()
    
    from app.schemas.post import ReactionInfo
    reactions = [
        ReactionInfo(
            type=r[0],
            count=r[1],
            user_reacted=False  # Would need current user check
        )
        for r in reactions_query
    ]
    
    # Get comments count
    comments_count = db.query(Comment).filter(Comment.post_id == post.id).count()
    
    return PostResponse(
        id=post.id,
        author=author_info,
        wall_owner=wall_owner_info,
        content=post.content,
        is_anonymous=post.is_anonymous,
        is_from_capsule=post.is_from_capsule,
        capsule_unlock_date=None,
        reactions=reactions,
        comments_count=comments_count,
        created_at=post.created_at
    )


# Wall router
wall_router = APIRouter(prefix="/api/wall", tags=["wall"])


@wall_router.get("/{username}", response_model=List[PostResponse])
def get_user_wall(
    username: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a user's wall posts."""
    user = db.query(User).filter(User.username == username).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check privacy
    if user.privacy_level == "hidden" and user.id != current_user.id:
        raise HTTPException(status_code=403, detail="This wall is hidden")
    
    posts = db.query(Post).filter(
        and_(
            Post.wall_owner_id == user.id,
            Post.capsule_id.is_(None)
        )
    ).order_by(desc(Post.created_at)).offset(offset).limit(limit).all()
    
    return [_build_post_response(db, post) for post in posts]

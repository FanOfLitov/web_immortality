from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, and_
from typing import List, Optional
from datetime import datetime
from app.database import get_db
from app.models.user import User
from app.models.capsule import Capsule
from app.schemas.capsule import CapsuleCreate, CapsuleResponse
from app.services.auth import get_current_user
from app.services.encryption import encryption_service

router = APIRouter(prefix="/api/capsules", tags=["capsules"])


@router.post("", response_model=CapsuleResponse)
def create_capsule(
    capsule_data: CapsuleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new time capsule."""
    # Validate unlock time
    if capsule_data.unlock_at <= datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unlock time must be in the future"
        )
    
    # Encrypt content if encryption is enabled
    content = capsule_data.content
    if current_user.encryption_enabled:
        content = encryption_service.encrypt(content)
    
    capsule = Capsule(
        author_id=current_user.id,
        content=content,
        content_encrypted=content if current_user.encryption_enabled else None,
        unlock_at=capsule_data.unlock_at,
        capsule_type=capsule_data.capsule_type.value,
        target_user_id=capsule_data.target_user_id,
        poll_id=capsule_data.poll_id
    )
    db.add(capsule)
    db.commit()
    db.refresh(capsule)
    
    return CapsuleResponse(
        id=capsule.id,
        author_id=capsule.author_id,
        author_username=current_user.username,
        author_display_name=current_user.display_name,
        content=capsule_data.content,  # Return original content
        unlock_at=capsule.unlock_at,
        unlocked=capsule.unlocked,
        unlocked_at=capsule.unlocked_at,
        capsule_type=capsule.capsule_type,
        target_user_id=capsule.target_user_id,
        created_at=capsule.created_at
    )


@router.get("", response_model=List[CapsuleResponse])
def get_my_capsules(
    include_locked: bool = True,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current user's capsules."""
    query = db.query(Capsule).filter(Capsule.author_id == current_user.id)
    
    if not include_locked:
        query = query.filter(Capsule.unlocked == True)
    
    capsules = query.order_by(desc(Capsule.created_at)).offset(offset).limit(limit).all()
    
    results = []
    for capsule in capsules:
        content = capsule.content
        if capsule.content_encrypted and current_user.encryption_enabled:
            try:
                content = encryption_service.decrypt(capsule.content_encrypted)
            except Exception:
                pass
        
        results.append(CapsuleResponse(
            id=capsule.id,
            author_id=capsule.author_id,
            author_username=current_user.username,
            author_display_name=current_user.display_name,
            content=content,
            unlock_at=capsule.unlock_at,
            unlocked=capsule.unlocked,
            unlocked_at=capsule.unlocked_at,
            capsule_type=capsule.capsule_type,
            target_user_id=capsule.target_user_id,
            created_at=capsule.created_at
        ))
    
    return results


@router.get("/unlocked", response_model=List[CapsuleResponse])
def get_unlocked_capsules(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all unlocked capsules (public feed)."""
    capsules = db.query(Capsule).filter(
        Capsule.unlocked == True
    ).order_by(desc(Capsule.unlocked_at)).offset(offset).limit(limit).all()
    
    results = []
    for capsule in capsules:
        author = db.query(User).filter(User.id == capsule.author_id).first()
        content = capsule.content
        if capsule.content_encrypted:
            try:
                content = encryption_service.decrypt(capsule.content_encrypted)
            except Exception:
                pass
        
        results.append(CapsuleResponse(
            id=capsule.id,
            author_id=capsule.author_id,
            author_username=author.username if author else None,
            author_display_name=author.display_name if author else None,
            content=content,
            unlock_at=capsule.unlock_at,
            unlocked=capsule.unlocked,
            unlocked_at=capsule.unlocked_at,
            capsule_type=capsule.capsule_type,
            target_user_id=capsule.target_user_id,
            created_at=capsule.created_at
        ))
    
    return results


@router.get("/pending", response_model=List[CapsuleResponse])
def get_pending_capsules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current user's pending (locked) capsules."""
    capsules = db.query(Capsule).filter(
        and_(
            Capsule.author_id == current_user.id,
            Capsule.unlocked == False
        )
    ).order_by(Capsule.unlock_at).all()
    
    results = []
    for capsule in capsules:
        results.append(CapsuleResponse(
            id=capsule.id,
            author_id=capsule.author_id,
            author_username=current_user.username,
            author_display_name=current_user.display_name,
            content="[Locked]",  # Don't reveal content until unlocked
            unlock_at=capsule.unlock_at,
            unlocked=capsule.unlocked,
            unlocked_at=capsule.unlocked_at,
            capsule_type=capsule.capsule_type,
            target_user_id=capsule.target_user_id,
            created_at=capsule.created_at
        ))
    
    return results


@router.get("/{capsule_id}", response_model=CapsuleResponse)
def get_capsule(
    capsule_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific capsule."""
    capsule = db.query(Capsule).filter(Capsule.id == capsule_id).first()
    
    if not capsule:
        raise HTTPException(status_code=404, detail="Capsule not found")
    
    # Check access
    if not capsule.unlocked and capsule.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Capsule is still locked")
    
    author = db.query(User).filter(User.id == capsule.author_id).first()
    content = capsule.content
    
    if capsule.unlocked and capsule.content_encrypted:
        try:
            content = encryption_service.decrypt(capsule.content_encrypted)
        except Exception:
            pass
    
    return CapsuleResponse(
        id=capsule.id,
        author_id=capsule.author_id,
        author_username=author.username if author else None,
        author_display_name=author.display_name if author else None,
        content=content,
        unlock_at=capsule.unlock_at,
        unlocked=capsule.unlocked,
        unlocked_at=capsule.unlocked_at,
        capsule_type=capsule.capsule_type,
        target_user_id=capsule.target_user_id,
        created_at=capsule.created_at
    )


@router.delete("/{capsule_id}")
def delete_capsule(
    capsule_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a capsule."""
    capsule = db.query(Capsule).filter(
        and_(
            Capsule.id == capsule_id,
            Capsule.author_id == current_user.id
        )
    ).first()
    
    if not capsule:
        raise HTTPException(status_code=404, detail="Capsule not found")
    
    if capsule.unlocked:
        raise HTTPException(status_code=400, detail="Cannot delete unlocked capsules")
    
    db.delete(capsule)
    db.commit()
    
    return {"message": "Capsule deleted"}

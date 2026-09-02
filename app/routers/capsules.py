"""Создание, просмотр и наблюдение за капсулами."""
from __future__ import annotations

from datetime import timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import blind_index, capsule_slug, random_token
from ..db import get_db
from ..models import Capsule, CapsuleStatus, Comment, Observer, Privacy, User, rank_for
from ..schemas import (
    CapsuleCreate,
    CapsuleCreated,
    CapsuleListOut,
    CapsuleOut,
    CommentCreate,
    CommentOut,
    ObserverCreate,
    ObserverResult,
)
from ..services.capsules import capsule_url, serialize_capsule
from ..services.security import get_current_user, get_optional_user

router = APIRouter(prefix="/api/capsules", tags=["capsules"])

ALLOWED_IMAGE_TYPES = {"jpeg", "png", "gif", "webp"}

# imghdr удалён в Python 3.13, поэтому определяем формат по сигнатуре сами.
_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)


def detect_image_type(data: bytes) -> str | None:
    for magic, kind in _MAGIC:
        if data.startswith(magic):
            return kind
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _get_capsule_or_404(db: Session, slug: str) -> Capsule:
    capsule = db.scalar(select(Capsule).where(Capsule.slug == slug))
    if capsule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Капсула не найдена")
    return capsule


def _manage_token_for(capsule: Capsule) -> str:
    """Секрет управления, выводимый из данных капсулы: хранить его не нужно."""
    return blind_index(f"manage:{capsule.slug}:{capsule.sealed_at.isoformat()}")[:32]


def _manage_token_ok(request: Request, capsule: Capsule) -> bool:
    """Анонимный автор управляет капсулой по токену из заголовка или куки."""
    import hmac

    token = request.headers.get("X-Manage-Token") or request.cookies.get(f"mt_{capsule.slug}")
    if not token:
        return False
    return hmac.compare_digest(token, _manage_token_for(capsule))


@router.post("", response_model=CapsuleCreated, status_code=status.HTTP_201_CREATED)
def create_capsule(
    payload: CapsuleCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> CapsuleCreated:
    """Создать капсулу. Регистрация не требуется."""
    capsule = Capsule(
        slug=capsule_slug(),
        title=payload.title,
        body=payload.body,
        owner_name=payload.owner_name or (user.display_name if user else None),
        notify_email_encrypted=payload.notify_email,
        image_path=payload.image_path,
        category=payload.category,
        privacy=payload.privacy,
        open_at=payload.open_at,
        dogecoin_protected=payload.dogecoin_protected,
        owner_id=user.id if user else None,
    )
    db.add(capsule)
    db.commit()
    db.refresh(capsule)

    base = str(request.base_url).rstrip("/")
    return CapsuleCreated(
        slug=capsule.slug,
        url=f"{base}{capsule_url(capsule.slug)}",
        open_at=capsule.open_at,
        manage_token=None if user else _manage_token_for(capsule),
    )


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_image(file: UploadFile = File(...)) -> dict[str, str]:
    """Загрузка картинки к капсуле (до 5 МБ, только изображения)."""
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Файл больше 5 МБ")
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Пустой файл")

    kind = detect_image_type(content)
    if kind not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Только JPG, PNG, GIF или WEBP")

    name = f"{random_token(20)}.{'jpg' if kind == 'jpeg' else kind}"
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    (settings.upload_dir / name).write_bytes(content)
    return {"image_path": name, "image_url": f"/media/{name}"}


@router.get("", response_model=CapsuleListOut)
def list_capsules(
    db: Session = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),
    state: str = Query("opened", pattern="^(opened|upcoming|featured)$"),
    category: str | None = None,
    limit: int = Query(12, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> CapsuleListOut:
    """Публичные витрины: вскрытые, ожидающие и избранные капсулы."""
    query = select(Capsule).where(Capsule.privacy == Privacy.PUBLIC)
    count_q = select(func.count(Capsule.id)).where(Capsule.privacy == Privacy.PUBLIC)

    if state == "opened":
        cond = Capsule.status == CapsuleStatus.OPENED
        query = query.where(cond).order_by(Capsule.opened_at.desc(), Capsule.id.desc())
    elif state == "upcoming":
        cond = Capsule.status == CapsuleStatus.SEALED
        query = query.where(cond).order_by(Capsule.open_at.asc())
    else:
        cond = Capsule.is_featured.is_(True)
        query = query.where(cond).order_by(Capsule.open_at.asc())

    count_q = count_q.where(cond)

    if category:
        query = query.where(Capsule.category == category)
        count_q = count_q.where(Capsule.category == category)

    total = int(db.scalar(count_q) or 0)
    rows = db.scalars(query.limit(limit).offset(offset)).all()
    return CapsuleListOut(
        items=[serialize_capsule(c, viewer=viewer, db=db) for c in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/mine", response_model=CapsuleListOut)
def my_capsules(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> CapsuleListOut:
    base = select(Capsule).where(Capsule.owner_id == user.id)
    total = int(
        db.scalar(select(func.count(Capsule.id)).where(Capsule.owner_id == user.id)) or 0
    )
    rows = db.scalars(
        base.order_by(Capsule.open_at.asc()).limit(limit).offset(offset)
    ).all()
    return CapsuleListOut(
        items=[serialize_capsule(c, viewer=user, db=db) for c in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{slug}", response_model=CapsuleOut)
def get_capsule(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),
) -> CapsuleOut:
    """Капсула по уникальной ссылке. Приватные тоже доступны — ссылка и есть ключ."""
    capsule = _get_capsule_or_404(db, slug)
    capsule.views += 1
    db.commit()
    db.refresh(capsule)
    return serialize_capsule(
        capsule, viewer=viewer, manage_token_ok=_manage_token_ok(request, capsule), db=db
    )


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
def delete_capsule(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),
):
    capsule = _get_capsule_or_404(db, slug)
    is_owner = viewer and capsule.owner_id and viewer.id == capsule.owner_id
    if not (is_owner or _manage_token_ok(request, capsule)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет прав на эту капсулу")
    if capsule.status is CapsuleStatus.OPENED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Вскрытую капсулу удалить нельзя")

    db.delete(capsule)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Наблюдатели ------------------------------------------------------------

@router.post("/{slug}/observers", response_model=ObserverResult, status_code=status.HTTP_201_CREATED)
def add_observer(
    slug: str, payload: ObserverCreate, db: Session = Depends(get_db)
) -> ObserverResult:
    """Стать наблюдателем: письмо придёт в момент вскрытия."""
    capsule = _get_capsule_or_404(db, slug)
    if capsule.status is CapsuleStatus.OPENED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Капсула уже вскрыта")

    limit = settings.max_observers_vip if _owner_is_vip(db, capsule) else settings.max_observers_free
    if capsule.observer_count >= limit:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Достигнут лимит наблюдателей ({limit})")

    email_idx = blind_index(payload.email)
    existing = db.scalar(
        select(Observer).where(
            Observer.capsule_id == capsule.id, Observer.email_index == email_idx
        )
    )
    if existing:
        return ObserverResult(
            observing=True,
            observer_count=capsule.observer_count,
            rank=rank_for(capsule.observer_count),
        )

    db.add(
        Observer(
            capsule_id=capsule.id,
            email_index=email_idx,
            email_encrypted=payload.email,
        )
    )
    capsule.observer_count += 1
    db.commit()
    db.refresh(capsule)
    return ObserverResult(
        observing=True,
        observer_count=capsule.observer_count,
        rank=rank_for(capsule.observer_count),
    )


def _owner_is_vip(db: Session, capsule: Capsule) -> bool:
    if not capsule.owner_id:
        return False
    owner = db.get(User, capsule.owner_id)
    return bool(owner and owner.is_vip)


# --- Комментарии ------------------------------------------------------------

@router.get("/{slug}/comments", response_model=list[CommentOut])
def list_comments(slug: str, db: Session = Depends(get_db)) -> list[CommentOut]:
    capsule = _get_capsule_or_404(db, slug)
    rows = db.scalars(
        select(Comment).where(Comment.capsule_id == capsule.id).order_by(Comment.created_at.desc())
    ).all()
    return [
        CommentOut(
            id=c.id,
            author_name=c.author_name,
            body=c.body,
            created_at=c.created_at if c.created_at.tzinfo else c.created_at.replace(tzinfo=timezone.utc),
        )
        for c in rows
    ]


@router.post("/{slug}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(slug: str, payload: CommentCreate, db: Session = Depends(get_db)) -> CommentOut:
    """Комментировать можно только вскрытые капсулы."""
    capsule = _get_capsule_or_404(db, slug)
    if capsule.status is not CapsuleStatus.OPENED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Капсула ещё запечатана")

    comment = Comment(
        capsule_id=capsule.id, author_name=payload.author_name, body=payload.body
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return CommentOut(
        id=comment.id,
        author_name=comment.author_name,
        body=comment.body,
        created_at=comment.created_at
        if comment.created_at.tzinfo
        else comment.created_at.replace(tzinfo=timezone.utc),
    )

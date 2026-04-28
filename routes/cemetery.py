"""
Cyber Cemetery - Cemetery & Explore Routes
墓园管理 + 探索公开墓碑
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from models import User, Cemetery, Grave, GraveMember, Burial, get_db
from schemas import CemeteryOut, CemeteryUpdate, GraveOut
from routes.auth import get_current_user

router = APIRouter(tags=["cemetery"])


def grave_to_out_simple(grave: Grave, user_id: str) -> dict:
    is_owner = any(m.user_id == user_id and m.role == "owner" for m in grave.members) if grave.members else False
    return {
        "id": grave.id,
        "cemetery_id": grave.cemetery_id,
        "title": grave.title,
        "epitaph": grave.epitaph,
        "grave_type": grave.grave_type,
        "privacy": grave.privacy,
        "theme": grave.theme,
        "bg_image": grave.bg_image,
        "created_at": grave.created_at,
        "expires_at": grave.expires_at,
        "burial_count": len(grave.burials) if grave.burials else 0,
        "visit_count": len(grave.visits) if grave.visits else 0,
        "is_owner": is_owner,
    }


# ── My Cemetery ──────────────────────────────────────

@router.get("/api/cemetery", response_model=CemeteryOut)
def get_my_cemetery(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """获取我的墓园。"""
    cemetery = db.query(Cemetery).filter(Cemetery.user_id == user.id).first()
    if not cemetery:
        cemetery = Cemetery(user_id=user.id, name=f"{user.username}的墓园")
        db.add(cemetery)
        db.commit()
        db.refresh(cemetery)

    grave_count = db.query(Grave).filter(Grave.cemetery_id == cemetery.id).count()
    return CemeteryOut(
        id=cemetery.id,
        user_id=cemetery.user_id,
        name=cemetery.name,
        description=cemetery.description,
        bg_theme=cemetery.bg_theme,
        created_at=cemetery.created_at,
        grave_count=grave_count,
    )


@router.put("/api/cemetery", response_model=CemeteryOut)
def update_cemetery(
    data: CemeteryUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """更新墓园信息。"""
    cemetery = db.query(Cemetery).filter(Cemetery.user_id == user.id).first()
    if not cemetery:
        cemetery = Cemetery(user_id=user.id)
        db.add(cemetery)

    if data.name is not None:
        cemetery.name = data.name
    if data.description is not None:
        cemetery.description = data.description
    if data.bg_theme is not None:
        cemetery.bg_theme = data.bg_theme

    db.commit()
    db.refresh(cemetery)

    grave_count = db.query(Grave).filter(Grave.cemetery_id == cemetery.id).count()
    return CemeteryOut(
        id=cemetery.id,
        user_id=cemetery.user_id,
        name=cemetery.name,
        description=cemetery.description,
        bg_theme=cemetery.bg_theme,
        created_at=cemetery.created_at,
        grave_count=grave_count,
    )


@router.get("/api/cemetery/{user_id}", response_model=CemeteryOut)
def get_user_cemetery(
    user_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """查看他人的墓园。"""
    cemetery = db.query(Cemetery).filter(Cemetery.user_id == user_id).first()
    if not cemetery:
        raise HTTPException(status_code=404, detail="墓园不存在")

    # Only count public graves for visitors
    grave_count = (
        db.query(Grave)
        .filter(Grave.cemetery_id == cemetery.id, Grave.privacy == "public")
        .count()
    )
    return CemeteryOut(
        id=cemetery.id,
        user_id=cemetery.user_id,
        name=cemetery.name,
        description=cemetery.description,
        bg_theme=cemetery.bg_theme,
        created_at=cemetery.created_at,
        grave_count=grave_count,
    )


# ── Explore ──────────────────────────────────────────

@router.get("/api/explore", response_model=List[GraveOut])
def explore_public_graves(
    theme: Optional[str] = None,
    mood: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """探索公开墓碑。可按主题/情绪过滤。"""
    query = db.query(Grave).filter(Grave.privacy == "public")

    if theme:
        query = query.filter(Grave.theme == theme)
    if mood:
        # Filter by burial mood tags
        query = query.filter(
            Grave.id.in_(
                db.query(Burial.grave_id).filter(Burial.mood_tag == mood)
            )
        )

    graves = (
        query.order_by(Grave.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return [GraveOut.model_validate(grave_to_out_simple(g, user.id)) for g in graves]

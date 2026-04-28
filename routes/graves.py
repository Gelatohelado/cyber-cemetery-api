"""
Cyber Cemetery - Grave Routes
墓碑 CRUD + 埋葬 + 祭拜 + 多人墓成员管理
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List
import uuid
import os
import shutil

from models import User, Grave, Burial, Visit, GraveMember, Cemetery, get_db
from models import GraveType, Privacy, MemberRole
from schemas import (
    GraveCreate, GraveUpdate, GraveOut,
    BurialCreate, BurialOut,
    VisitCreate, VisitOut,
    MemberInvite, MemberOut,
)
from routes.auth import get_current_user
from telegram_notify import notify_visit_sync, notify_burial_sync

router = APIRouter(prefix="/api/graves", tags=["graves"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")


def save_upload(file: UploadFile, subdir: str) -> str:
    """Save uploaded file, return relative URL."""
    os.makedirs(os.path.join(UPLOAD_DIR, subdir), exist_ok=True)
    ext = os.path.splitext(file.filename or "file")[1] or ".bin"
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_DIR, subdir, filename)
    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return f"/uploads/{subdir}/{filename}"


def check_grave_access(grave: Grave, user: User, require_owner: bool = False) -> bool:
    """Check if user can access/act on a grave."""
    # Owner can do anything
    is_owner = any(m.user_id == user.id and m.role == "owner" for m in grave.members)
    if is_owner:
        return True
    if require_owner:
        return False
    # Public graves: anyone
    if grave.privacy == "public":
        return True
    # Shared_only: members only
    if grave.privacy == "shared_only":
        return any(m.user_id == user.id for m in grave.members)
    # Private
    return False


def grave_to_out(grave: Grave, user: User) -> dict:
    """Convert Grave model to output dict with counts."""
    is_owner = any(m.user_id == user.id and m.role == "owner" for m in grave.members)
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


# ── Grave CRUD ───────────────────────────────────────

@router.post("", response_model=GraveOut)
def create_grave(data: GraveCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """创建新墓碑。自动放在用户的墓园里。"""
    # Get or create cemetery
    cemetery = db.query(Cemetery).filter(Cemetery.user_id == user.id).first()
    if not cemetery:
        cemetery = Cemetery(user_id=user.id, name=f"{user.username}的墓园")
        db.add(cemetery)
        db.flush()

    grave = Grave(
        cemetery_id=cemetery.id,
        title=data.title,
        epitaph=data.epitaph,
        grave_type=data.grave_type,
        privacy=data.privacy,
        theme=data.theme,
        bg_image=data.bg_image,
        expires_at=data.expires_at,
    )
    db.add(grave)
    db.flush()

    # Auto-add creator as owner member
    member = GraveMember(grave_id=grave.id, user_id=user.id, role="owner")
    db.add(member)
    db.commit()
    db.refresh(grave)
    return GraveOut.model_validate(grave_to_out(grave, user))


@router.get("/my", response_model=List[GraveOut])
def list_my_graves(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """我的墓碑列表（我创建的 + 我是成员的多人墓）。"""
    member_grave_ids = (
        db.query(GraveMember.grave_id)
        .filter(GraveMember.user_id == user.id)
        .subquery()
    )
    graves = (
        db.query(Grave)
        .filter(Grave.id.in_(db.query(member_grave_ids.c.grave_id)))
        .order_by(Grave.created_at.desc())
        .all()
    )
    return [GraveOut.model_validate(grave_to_out(g, user)) for g in graves]


@router.get("/{grave_id}", response_model=GraveOut)
def get_grave(grave_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """查看墓碑详情。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="这个墓碑是私密的")

    # Record silent visit
    existing_visit = db.query(Visit).filter(
        Visit.grave_id == grave_id, 
        Visit.visitor_id == user.id
    ).first()
    if not existing_visit:
        visit = Visit(
            grave_id=grave_id,
            visitor_id=user.id,
            message="",
            flower_type="ghost_flower",
        )
        db.add(visit)
        db.commit()

    return GraveOut.model_validate(grave_to_out(grave, user))


@router.put("/{grave_id}", response_model=GraveOut)
def update_grave(
    grave_id: str,
    data: GraveUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """编辑墓碑（仅墓主）。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user, require_owner=True):
        raise HTTPException(status_code=403, detail="只有墓主可以编辑墓碑")

    for field, val in data.model_dump(exclude_none=True).items():
        setattr(grave, field, val)
    db.commit()
    db.refresh(grave)
    return GraveOut.model_validate(grave_to_out(grave, user))


@router.delete("/{grave_id}")
def delete_grave(grave_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """删除墓碑（仅墓主）。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user, require_owner=True):
        raise HTTPException(status_code=403, detail="只有墓主可以删除")

    db.delete(grave)
    db.commit()
    return {"detail": "墓碑已安息"}


# ── Burials (埋葬) ───────────────────────────────────

@router.post("/{grave_id}/burials", response_model=BurialOut)
def bury_content(
    grave_id: str,
    data: BurialCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """埋葬内容到墓碑中。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="你无法在此墓碑埋葬")

    burial = Burial(
        grave_id=grave_id,
        user_id=user.id,
        content_type=data.content_type,
        content_text=data.content_text,
        mood_tag=data.mood_tag,
        is_anonymous=data.is_anonymous,
    )
    db.add(burial)
    db.commit()
    db.refresh(burial)

    # Notify grave owner for shared graves
    if grave.grave_type == "shared":
        owner = (
            db.query(User)
            .join(GraveMember, GraveMember.user_id == User.id)
            .filter(GraveMember.grave_id == grave_id, GraveMember.role == "owner")
            .first()
        )
        if owner and owner.telegram_id and owner.id != user.id:
            notify_burial_sync(owner.telegram_id, user.username, grave.title, grave_id)

    return BurialOut(
        id=burial.id,
        grave_id=burial.grave_id,
        content_type=burial.content_type,
        content_text=burial.content_text,
        content_url=burial.content_url,
        mood_tag=burial.mood_tag,
        is_anonymous=burial.is_anonymous,
        created_at=burial.created_at,
        username="匿名" if burial.is_anonymous else user.username,
    )


@router.post("/{grave_id}/burials/upload")
async def bury_file(
    grave_id: str,
    file: UploadFile = File(...),
    content_text: str = "",
    mood_tag: str = None,
    is_anonymous: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """埋葬图片或音频内容。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="你无法在此墓碑埋葬")

    # Determine type and save
    mime = file.content_type or ""
    if "image" in mime:
        content_type = "image"
        url = save_upload(file, "images")
    elif "audio" in mime:
        content_type = "audio"
        url = save_upload(file, "audio")
    else:
        content_type = "text"
        url = None

    burial = Burial(
        grave_id=grave_id,
        user_id=user.id,
        content_type=content_type,
        content_text=content_text,
        content_url=url,
        mood_tag=mood_tag,
        is_anonymous=is_anonymous,
    )
    db.add(burial)
    db.commit()
    db.refresh(burial)

    return BurialOut(
        id=burial.id,
        grave_id=burial.grave_id,
        content_type=burial.content_type,
        content_text=burial.content_text,
        content_url=burial.content_url,
        mood_tag=burial.mood_tag,
        is_anonymous=burial.is_anonymous,
        created_at=burial.created_at,
        username="匿名" if burial.is_anonymous else user.username,
    )


@router.get("/{grave_id}/burials", response_model=List[BurialOut])
def list_burials(
    grave_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看墓碑中的所有埋葬物。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="这个墓碑是私密的")

    burials = (
        db.query(Burial)
        .filter(Burial.grave_id == grave_id)
        .order_by(Burial.created_at.desc())
        .all()
    )
    return [
        BurialOut(
            id=b.id,
            grave_id=b.grave_id,
            content_type=b.content_type,
            content_text=b.content_text,
            content_url=b.content_url,
            mood_tag=b.mood_tag,
            is_anonymous=b.is_anonymous,
            created_at=b.created_at,
            username="匿名" if b.is_anonymous else (b.author.username if b.author else "未知"),
        )
        for b in burials
    ]


@router.delete("/{grave_id}/burials/{burial_id}")
def dig_up_burial(
    grave_id: str,
    burial_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """挖出（删除）埋葬物。仅所有者可操作。"""
    burial = db.query(Burial).filter(
        Burial.id == burial_id,
        Burial.grave_id == grave_id,
    ).first()
    if not burial:
        raise HTTPException(status_code=404, detail="埋葬物不存在")
    if burial.user_id != user.id:
        raise HTTPException(status_code=403, detail="只能挖出自己的埋葬物")

    db.delete(burial)
    db.commit()
    return {"detail": "已挖出"}


# ── Visits (祭拜) ─────────────────────────────────────

@router.post("/{grave_id}/visit", response_model=VisitOut)
def visit_grave(
    grave_id: str,
    data: VisitCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """祭拜墓碑，留言送花。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="无法祭拜私密墓碑")

    visit = Visit(
        grave_id=grave_id,
        visitor_id=user.id,
        message=data.message,
        flower_type=data.flower_type,
    )
    db.add(visit)
    db.commit()
    db.refresh(visit)

    # Send Telegram notification to grave owner
    from models import GraveMember
    owner = (
        db.query(User)
        .join(GraveMember, GraveMember.user_id == User.id)
        .filter(GraveMember.grave_id == grave_id, GraveMember.role == "owner")
        .first()
    )
    if owner and owner.telegram_id and owner.id != user.id:
        notify_visit_sync(owner.telegram_id, user.username, grave.title, grave_id)

    return VisitOut(
        id=visit.id,
        grave_id=visit.grave_id,
        message=visit.message,
        flower_type=visit.flower_type,
        created_at=visit.created_at,
        visitor_name=user.username,
    )


@router.get("/{grave_id}/visits", response_model=List[VisitOut])
def list_visits(
    grave_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看祭拜记录。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="墓碑是私密的")

    visits = (
        db.query(Visit)
        .filter(Visit.grave_id == grave_id)
        .order_by(Visit.created_at.desc())
        .all()
    )
    return [
        VisitOut(
            id=v.id,
            grave_id=v.grave_id,
            message=v.message,
            flower_type=v.flower_type,
            created_at=v.created_at,
            visitor_name=v.visitor.username if v.visitor else "未知",
        )
        for v in visits
    ]


# ── Members (多人墓) ─────────────────────────────────

@router.post("/{grave_id}/members", response_model=MemberOut)
def invite_member(
    grave_id: str,
    data: MemberInvite,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """邀请用户加入多人墓（仅墓主）。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if grave.grave_type != "shared":
        raise HTTPException(status_code=400, detail="只有多人墓可以添加成员")
    if not check_grave_access(grave, user, require_owner=True):
        raise HTTPException(status_code=403, detail="只有墓主可以邀请")

    # Find the invited user
    invited = db.query(User).filter(User.username == data.username).first()
    if not invited:
        raise HTTPException(status_code=404, detail="用户不存在")

    # Check if already a member
    existing = db.query(GraveMember).filter(
        GraveMember.grave_id == grave_id,
        GraveMember.user_id == invited.id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="已经是墓园成员")

    member = GraveMember(grave_id=grave_id, user_id=invited.id, role="member")
    db.add(member)
    db.commit()
    db.refresh(member)

    return MemberOut(
        id=member.id,
        user_id=invited.id,
        username=invited.username,
        role=member.role,
        joined_at=member.joined_at,
    )


@router.get("/{grave_id}/members", response_model=List[MemberOut])
def list_members(
    grave_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看多人墓的成员列表。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user):
        raise HTTPException(status_code=403, detail="无法访问")

    members = (
        db.query(GraveMember, User.username)
        .join(User, GraveMember.user_id == User.id)
        .filter(GraveMember.grave_id == grave_id)
        .all()
    )
    return [
        MemberOut(
            id=m.GraveMember.id,
            user_id=m.GraveMember.user_id,
            username=m.username,
            role=m.GraveMember.role,
            joined_at=m.GraveMember.joined_at,
        )
        for m in members
    ]


@router.delete("/{grave_id}/members/{member_user_id}")
def remove_member(
    grave_id: str,
    member_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """移除成员（仅墓主）。"""
    grave = db.query(Grave).filter(Grave.id == grave_id).first()
    if not grave:
        raise HTTPException(status_code=404, detail="墓碑不存在")
    if not check_grave_access(grave, user, require_owner=True):
        raise HTTPException(status_code=403, detail="只有墓主可以移除成员")

    member = db.query(GraveMember).filter(
        GraveMember.grave_id == grave_id,
        GraveMember.user_id == member_user_id,
    ).first()
    if not member:
        raise HTTPException(status_code=404, detail="该用户不是成员")
    if member.role == "owner":
        raise HTTPException(status_code=400, detail="不能移除墓主")

    db.delete(member)
    db.commit()
    return {"detail": "已移出墓园"}

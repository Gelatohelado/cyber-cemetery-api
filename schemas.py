"""
Cyber Cemetery - Pydantic Schemas
Request/response validation models
"""
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List
from datetime import datetime


# ── Auth ─────────────────────────────────────────────

class UserRegister(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    email: Optional[str] = None
    password: str = Field(min_length=6, max_length=100)

class UserLogin(BaseModel):
    username: str
    password: str

class UserOut(BaseModel):
    id: str
    username: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ── Cemetery ─────────────────────────────────────────

class CemeteryOut(BaseModel):
    id: str
    user_id: str
    name: str
    description: str
    bg_theme: str
    created_at: datetime
    grave_count: int = 0

    class Config:
        from_attributes = True

class CemeteryUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    bg_theme: Optional[str] = None


# ── Grave ────────────────────────────────────────────

class GraveCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    epitaph: str = ""
    grave_type: str = "single"     # single | shared
    privacy: str = "public"         # public | private | shared_only
    theme: str = "dark_oak"        # dark_oak | cyberpunk | minimal | cherry_blossom
    bg_image: Optional[str] = None
    expires_at: Optional[datetime] = None  # 可设自动风化时间

class GraveUpdate(BaseModel):
    title: Optional[str] = None
    epitaph: Optional[str] = None
    privacy: Optional[str] = None
    theme: Optional[str] = None
    bg_image: Optional[str] = None
    expires_at: Optional[datetime] = None

class GraveOut(BaseModel):
    id: str
    cemetery_id: str
    title: str
    epitaph: str
    grave_type: str
    privacy: str
    theme: str
    bg_image: Optional[str] = None
    created_at: datetime
    expires_at: Optional[datetime] = None
    burial_count: int = 0
    visit_count: int = 0
    is_owner: bool = False

    class Config:
        from_attributes = True


# ── Burial ───────────────────────────────────────────

class BurialCreate(BaseModel):
    content_type: str = "text"    # text | image | audio
    content_text: str = ""
    mood_tag: Optional[str] = None
    is_anonymous: bool = False

class BurialOut(BaseModel):
    id: str
    grave_id: str
    content_type: str
    content_text: str
    content_url: Optional[str] = None
    mood_tag: Optional[str] = None
    is_anonymous: bool
    created_at: datetime
    username: str = "匿名"     # resolved from user

    class Config:
        from_attributes = True


# ── Visit (祭拜) ─────────────────────────────────────

class VisitCreate(BaseModel):
    message: str = ""
    flower_type: str = "white_lily"

class VisitOut(BaseModel):
    id: str
    grave_id: str
    message: str
    flower_type: str
    created_at: datetime
    visitor_name: str

    class Config:
        from_attributes = True


# ── Member ───────────────────────────────────────────

class MemberInvite(BaseModel):
    username: str

class MemberOut(BaseModel):
    id: str
    user_id: str
    username: str
    role: str
    joined_at: datetime

    class Config:
        from_attributes = True

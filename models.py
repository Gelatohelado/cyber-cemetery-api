"""
Cyber Cemetery - Data Models
SQLAlchemy models for the cyber graveyard
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Integer, 
    Boolean, Enum as SAEnum, create_engine, UniqueConstraint
)
from sqlalchemy.orm import DeclarativeBase, relationship, Session
from sqlalchemy.dialects.sqlite import JSON
import enum


class Base(DeclarativeBase):
    pass


# ── Enums ────────────────────────────────────────────

class GraveType(str, enum.Enum):
    single = "single"    # 单人墓
    shared = "shared"    # 多人墓


class Privacy(str, enum.Enum):
    public = "public"
    private = "private"
    shared_only = "shared_only"  # 仅墓园成员可见


class ContentType(str, enum.Enum):
    text = "text"
    image = "image"
    audio = "audio"


class GraveTheme(str, enum.Enum):
    dark_oak = "dark_oak"
    cyberpunk = "cyberpunk"
    minimal = "minimal"
    cherry_blossom = "cherry_blossom"


class MemberRole(str, enum.Enum):
    owner = "owner"
    member = "member"


class FlowerType(str, enum.Enum):
    white_lily = "white_lily"
    red_rose = "red_rose"
    forget_me_not = "forget_me_not"
    chrysanthemum = "chrysanthemum"
    pixel_rose = "pixel_rose"
    neon_orchid = "neon_orchid"
    ghost_flower = "ghost_flower"


# ── Models ───────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=True)
    password_hash = Column(String(256), nullable=False)
    avatar_url = Column(String(500), nullable=True)
    telegram_id = Column(String(50), nullable=True)   # Telegram user ID for notifications
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    cemetery = relationship("Cemetery", back_populates="owner", uselist=False)
    graves_owned = relationship("GraveMember", back_populates="user", foreign_keys="GraveMember.user_id")
    burials = relationship("Burial", back_populates="author")
    visits = relationship("Visit", back_populates="visitor")


class Cemetery(Base):
    __tablename__ = "cemeteries"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), unique=True, nullable=False)
    name = Column(String(100), default="无名墓园")
    description = Column(Text, default="")
    bg_theme = Column(String(20), default="dark_oak")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    owner = relationship("User", back_populates="cemetery")
    graves = relationship("Grave", back_populates="cemetery", order_by="Grave.created_at.desc()")


class Grave(Base):
    __tablename__ = "graves"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    cemetery_id = Column(String(36), ForeignKey("cemeteries.id"), nullable=False)
    title = Column(String(200), nullable=False)
    epitaph = Column(Text, default="")          # 墓志铭
    grave_type = Column(String(10), default="single")
    privacy = Column(String(15), default="public")
    theme = Column(String(20), default="dark_oak")
    bg_image = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime(timezone=True), nullable=True)  # 自动风化时间

    cemetery = relationship("Cemetery", back_populates="graves")
    members = relationship("GraveMember", back_populates="grave", cascade="all, delete-orphan")
    burials = relationship("Burial", back_populates="grave", order_by="Burial.created_at.desc()")
    visits = relationship("Visit", back_populates="grave", order_by="Visit.created_at.desc()")


class GraveMember(Base):
    __tablename__ = "grave_members"
    __table_args__ = (
        UniqueConstraint("grave_id", "user_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    grave_id = Column(String(36), ForeignKey("graves.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    role = Column(String(10), default="member")
    joined_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    grave = relationship("Grave", back_populates="members")
    user = relationship("User", back_populates="graves_owned", foreign_keys=[user_id])


class Burial(Base):
    __tablename__ = "burials"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    grave_id = Column(String(36), ForeignKey("graves.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    content_type = Column(String(10), default="text")
    content_text = Column(Text, default="")
    content_url = Column(String(500), nullable=True)  # 图片/音频URL
    mood_tag = Column(String(50), nullable=True)  # 情绪标签: "regret", "acceptance", "anger"...
    is_anonymous = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    grave = relationship("Grave", back_populates="burials")
    author = relationship("User", back_populates="burials")


class Visit(Base):
    __tablename__ = "visits"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    grave_id = Column(String(36), ForeignKey("graves.id"), nullable=False)
    visitor_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    message = Column(Text, default="")
    flower_type = Column(String(20), default="white_lily")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    grave = relationship("Grave", back_populates="visits")
    visitor = relationship("User", back_populates="visits")


# ── DB Helpers ───────────────────────────────────────

def create_engine_and_tables(db_url: str = "sqlite:///./cyber_cemetery.db"):
    """Create engine and all tables."""
    engine = create_engine(db_url, connect_args={"check_same_thread": False} if "sqlite" in db_url else {})
    Base.metadata.create_all(engine)
    return engine


def get_db() -> Session:
    """Generator for FastAPI dependency injection."""
    from main import engine
    db = Session(engine)
    try:
        yield db
    finally:
        db.close()

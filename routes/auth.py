"""
Cyber Cemetery - Auth Routes
"""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
import jwt

from models import User, get_db
from schemas import UserRegister, UserLogin, TokenOut, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])

JWT_SECRET = os.getenv("JWT_SECRET", "cyber-cemetery-jwt-secret-key-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 72


def hash_password(password: str) -> str:
    salt = "cyber_cemetery_salt_"
    return hashlib.sha256((salt + password).encode()).hexdigest()


def verify_password(password: str, hashed: str) -> bool:
    return hash_password(password) == hashed


def create_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {"sub": user_id, "exp": expire, "iat": datetime.now(timezone.utc)}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> str:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload["sub"]
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token已过期，请重新登录")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="无效的Token")


def get_current_user(
    authorization: str = Header(None),
    db: Session = Depends(get_db)
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录")
    token = authorization.split(" ", 1)[1]
    user_id = decode_token(token)
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user


@router.post("/register", response_model=TokenOut)
def register(data: UserRegister, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.username == data.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="用户名已被占用")
    user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_token(user.id)
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(data: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == data.username).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_token(user.id)
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/link-telegram")
def link_telegram(
    data: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """关联网页账号到 Telegram。Body: {"telegram_id": "123456789"}"""
    from pydantic import BaseModel
    class TelegramLink(BaseModel):
        telegram_id: str
    
    try:
        parsed = TelegramLink(**data)
    except:
        raise HTTPException(status_code=400, detail="需要提供 telegram_id")
    
    user.telegram_id = parsed.telegram_id
    db.commit()
    return {"detail": "Telegram 账号已关联", "telegram_id": parsed.telegram_id}


# ── WeChat Login ──────────────────────────────────────

# WeChat Mini Program AppID and Secret (set in environment)
WECHAT_APPID = os.getenv("WECHAT_APPID", "wxcf6d2076ff1f2ad6")
WECHAT_SECRET = os.getenv("WECHAT_SECRET", "8fae6cb25069d7f7161ee0d4a39a6cad")


@router.post("/wechat-login")
def wechat_login(data: dict, db: Session = Depends(get_db)):
    """微信小程序登录。用 wx.login() 的 code 换取 JWT。
    Body: {"code": "xxx", "nickName": "", "avatarUrl": ""}
    """
    code = data.get("code", "")
    if not code:
        raise HTTPException(status_code=400, detail="缺少登录 code")

    # 调用微信接口获取 openid
    openid = None
    if WECHAT_APPID and WECHAT_SECRET:
        try:
            import urllib.request, json as jmod
            url = (
                f"https://api.weixin.qq.com/sns/jscode2session"
                f"?appid={WECHAT_APPID}&secret={WECHAT_SECRET}"
                f"&js_code={code}&grant_type=authorization_code"
            )
            resp = urllib.request.urlopen(url, timeout=10)
            wx_data = jmod.loads(resp.read())
            openid = wx_data.get("openid")
        except Exception:
            pass

    if not openid:
        # 开发模式: 用 code 作为 openid
        openid = f"wx_dev_{code[:16]}"

    # 查找或创建用户
    username = f"wx_{openid[:20]}"
    user = db.query(User).filter(User.username == username).first()
    if not user:
        user = User(
            username=username,
            password_hash=hash_password(f"wxpass_{openid}"),
            telegram_id=data.get("nickName", ""),  # 存微信昵称（临时）
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    # 如果提供了昵称和头像，更新
    if data.get("nickName"):
        user.avatar_url = data.get("avatarUrl", "")
        db.commit()

    token = create_token(user.id)
    return {
        "token": token,
        "user": UserOut.model_validate(user).model_dump(),
    }

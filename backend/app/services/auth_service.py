import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Cookie, Depends, HTTPException
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db_session
from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: uuid.UUID) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": str(user_id), "exp": expire},
        settings.SECRET_KEY,
        algorithm="HS256",
    )


async def get_current_user(
    access_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db_session),
) -> User:
    if not access_token:
        raise HTTPException(
            status_code=401,
            detail={"error": "unauthorized", "message": "Not authenticated"},
        )
    try:
        payload = jwt.decode(access_token, settings.SECRET_KEY, algorithms=["HS256"])
        user_id: str | None = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=401, detail={"error": "unauthorized", "message": "Invalid token"}
            )
    except JWTError:
        raise HTTPException(
            status_code=401, detail={"error": "unauthorized", "message": "Invalid token"}
        )

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=401, detail={"error": "unauthorized", "message": "User not found"}
        )
    return user


async def register_user(email: str, password: str, db: AsyncSession) -> User:
    result = await db.execute(select(User).where(User.email == email.lower()))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail={"error": "email_taken", "message": "Email already registered"},
        )
    user = User(email=email.lower(), hashed_password=hash_password(password))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def login_user(email: str, password: str, db: AsyncSession) -> User:
    result = await db.execute(select(User).where(User.email == email.lower()))
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail={"error": "invalid_credentials", "message": "Invalid email or password"},
        )
    return user


async def login_with_google(credential: str, db: AsyncSession) -> User:
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail={"error": "google_not_configured", "message": "Google login is not configured"},
        )

    try:
        token_payload = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )
    except ValueError:
        raise HTTPException(
            status_code=401,
            detail={"error": "invalid_google_token", "message": "Invalid Google credential"},
        )

    email = str(token_payload.get("email", "")).lower().strip()
    email_verified = bool(token_payload.get("email_verified"))

    if not email or not email_verified:
        raise HTTPException(
            status_code=401,
            detail={"error": "invalid_google_account", "message": "Google account email is not verified"},
        )

    if not email.endswith("@amzur.com"):
        raise HTTPException(
            status_code=403,
            detail={"error": "forbidden_domain", "message": "Only Amzur employee accounts are allowed"},
        )

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user:
        return user

    user = User(email=email, hashed_password=hash_password(uuid.uuid4().hex))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user

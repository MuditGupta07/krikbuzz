import asyncio
import uuid
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_db
from app.models import Match, User

bearer_scheme = HTTPBearer(auto_error=False)


def _hash_password_sync(password: str) -> str:
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def _verify_password_sync(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hash_password_sync, password)


async def verify_password(password: str, password_hash: str) -> bool:
    return await asyncio.to_thread(_verify_password_sync, password, password_hash)


def create_access_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )
    try:
        user_uuid = uuid.UUID(sub)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def require_role(required_role: str):
    async def _role_checker(user: User = Depends(get_current_user)) -> User:
        if user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {required_role} role",
            )
        return user

    return _role_checker


async def seed_initial_data(db: AsyncSession) -> None:
    settings = get_settings()

    # Seed admin user idempotently
    admin_email = settings.ADMIN_EMAIL.strip().lower()
    res_admin = await db.execute(select(User).where(User.email == admin_email))
    if res_admin.scalar_one_or_none() is None:
        admin_hash = await hash_password(settings.ADMIN_PASSWORD)
        db.add(
            User(
                email=admin_email,
                name="Krikbuzz Admin",
                password_hash=admin_hash,
                role="admin",
            )
        )

    # Seed fan user idempotently
    fan_email = settings.FAN_EMAIL.strip().lower()
    res_fan = await db.execute(select(User).where(User.email == fan_email))
    if res_fan.scalar_one_or_none() is None:
        fan_hash = await hash_password(settings.FAN_PASSWORD)
        db.add(
            User(
                email=fan_email,
                name="Demo Fan",
                password_hash=fan_hash,
                role="fan",
            )
        )

    # Seed demo match idempotently
    res_match = await db.execute(select(Match).where(Match.id == "demo"))
    if res_match.scalar_one_or_none() is None:
        db.add(
            Match(
                id="demo",
                title="IND vs AUS — Live T20",
                team_a="IND",
                team_b="AUS",
                status="live",
                current_cycle=1,
                current_innings=1,
                last_seq=0,
            )
        )

    await db.commit()
